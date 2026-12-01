"""Sending verification traffic through the runtime to the declared test target.

A run gets its own private copy of the runtime proxy: the same code that
serves legacy clients, loaded with the run's pinned adapter version and pointed
at the test target instead of the project's replacement URL. Requests enter it
exactly as host-entry requests do. The upstream leg is real HTTP through the
outbound guard, with the target's sandbox headers added. Nothing a legacy
client sends is affected, and verification traffic is not stored as runtime
events.
"""

from __future__ import annotations

import asyncio
import base64
import json
import secrets
from dataclasses import dataclass
from typing import Any, cast
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from revenant.adapter.document import AdapterDocument
from revenant.config import Settings
from revenant.db.base import utcnow
from revenant.db.models import AdapterVersion, Project
from revenant.errors import OutboundBlocked
from revenant.runtime.lease import Lease
from revenant.runtime.proxy import RuntimeProxy
from revenant.runtime.state import InboundKeys, Loaded, RuntimeState
from revenant.security.credentials import CredentialUnavailable, MasterKeys, OutboundCredentialStore
from revenant.security.outbound import check_url
from revenant.verification.runner import Transport


class LiveUnavailable(Exception):
    """Live traffic cannot be set up. The message names the reason, never a value."""


@dataclass
class RuntimeAccess:
    """What a run needs from the running application to send live traffic."""

    loop: asyncio.AbstractEventLoop
    lease: Lease
    client: httpx.AsyncClient
    settings: Settings
    keys: MasterKeys | None


class _NoTraces:
    """Verification traffic is not recorded as runtime events."""

    writer = "running"

    def offer(self, _event: dict[str, Any]) -> str:
        return "not_recorded"

    def describe(self) -> dict[str, Any]:
        return {"writer": "running"}


class _TargetClient:
    """The outbound client, adding the target's sandbox headers to every request.

    These headers exist only here. The runtime that serves legacy clients never
    sends them, and adapter rules cannot set them.
    """

    def __init__(self, client: httpx.AsyncClient, headers: dict[str, str]) -> None:
        self.client = client
        self.headers = headers

    async def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        kwargs["headers"] = {**(kwargs.get("headers") or {}), **self.headers}
        return await self.client.request(method, url, **kwargs)


async def _call(proxy: RuntimeProxy, project_id: str, method: str, path: str, query: str,
                headers: dict[str, str], body: bytes) -> tuple[int, bytes]:
    scope = {
        "type": "http", "http_version": "1.1", "method": method, "scheme": "http",
        "path": path, "raw_path": path.encode("utf-8"), "query_string": query.encode("ascii"),
        "headers": [(name.lower().encode("latin-1"), value.encode("latin-1"))
                    for name, value in headers.items()],
        "client": ("verification", 0), "server": ("verification", 80),
    }
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    await proxy.serve_host(scope, receive, send, project_id)
    return sent[0]["status"], b"".join(item.get("body", b"") for item in sent[1:])


def connect(access: RuntimeAccess, session: Session, project: Project, adapter: AdapterVersion,
            document: AdapterDocument, target: dict[str, Any]) -> tuple[Transport, Any]:
    """Build the transport and the reset call for one run. Raises ``LiveUnavailable``."""
    if access.keys is None:
        raise LiveUnavailable("no_master_key")
    base_url = str(target["base_url"]).rstrip("/")
    try:
        check_url(base_url, access.settings)
    except OutboundBlocked as exc:
        raise LiveUnavailable("unsafe_test_target") from exc
    credential = None
    outbound = document.auth.outbound
    if outbound.type != "none":
        try:
            credential = OutboundCredentialStore(session, access.keys).active(
                project.id, outbound.secret_ref or "")
        except CredentialUnavailable as exc:
            raise LiveUnavailable("credential_unavailable") from exc
    # The run presents its own key, known only to this run and held in memory.
    # Legacy-client keys are stored as hashes and cannot be presented by anyone.
    run_key = secrets.token_urlsafe(32)
    pointed = document.model_copy(deep=True)
    pointed.upstream.base_url = base_url
    state = RuntimeState(keys=access.keys)
    state.loaded[project.id] = Loaded(
        project_id=project.id, slug=project.slug, version=adapter.version,
        version_id=adapter.id, generation=0, document=pointed, credential=credential,
        loaded_at=utcnow())
    state.inbound[project.id] = InboundKeys(
        (("verification run", access.keys.verifier(run_key), access.keys.current.key_id),))
    sandbox = {str(name): str(value) for name, value in (target.get("sandbox_headers") or {}
                                                         ).items()}
    proxy = RuntimeProxy(state, access.lease, cast(Any, _NoTraces()),
                         cast(httpx.AsyncClient, _TargetClient(access.client, sandbox)),
                         access.settings)
    inbound = document.auth.inbound
    wait = access.settings.request_lifetime_seconds + 10

    def transport(method: str, path: str, query: dict[str, Any], body: Any,
                  with_credential: bool) -> tuple[int, Any]:
        headers = {"host": "verification.invalid", "accept": "application/json"}
        params = dict(query)
        if with_credential:
            if inbound.type == "api_key_header" and inbound.header:
                headers[inbound.header] = run_key
            elif inbound.type == "api_key_query" and inbound.param:
                params[inbound.param] = run_key
            elif inbound.type == "bearer":
                headers["authorization"] = f"Bearer {run_key}"
            elif inbound.type == "basic":
                headers["authorization"] = "Basic " + base64.b64encode(
                    run_key.encode()).decode()
        raw = b""
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            headers["content-type"] = "application/json"
        future = asyncio.run_coroutine_threadsafe(
            _call(proxy, project.id, method, path, urlencode(params), headers, raw), access.loop)
        status, content = future.result(timeout=wait)
        return status, (json.loads(content) if content.strip() else None)

    def reset() -> str:
        """Restore the target's known state. Returns ``ok`` or why it failed."""
        path = target.get("reset_path")
        if not path:
            return "not_declared"
        url = base_url + path
        try:
            check_url(url, access.settings)
            future = asyncio.run_coroutine_threadsafe(
                access.client.request("POST", url, headers=sandbox), access.loop)
            response = future.result(timeout=wait)
        except Exception as exc:  # noqa: BLE001 - reported by type; a message may hold a URL
            return f"failed: {type(exc).__name__}"
        return "ok" if response.status_code < 300 else f"failed: status {response.status_code}"

    return transport, reset
