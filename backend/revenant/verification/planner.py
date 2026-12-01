"""The verification plan: every check, decided before anything is sent.

Checks are enumerated deterministically from the behaviour inventory, the
fixtures and the invariants. Each belongs to exactly one behaviour. Each is
classified by traffic source and operation effect and held against the run's
permission snapshot here, so an unauthorised check is never scheduled; it is
recorded as ``skipped`` with the reason and the effect.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from revenant.adapter.compiler import find_route
from revenant.adapter.document import AdapterDocument
from revenant.verification.oracles import schema as schema_oracle
from revenant.verification.permissions import Permissions, refusal, route_effect

LAYERS = ("offline", "independent", "live")
WALK_PAGES = 3


@dataclass
class FixtureData:
    id: str
    name: str
    endpoint_ref: str
    request: dict[str, Any]
    response: dict[str, Any]
    variable_fields: list[str]
    recording: dict[str, Any] | None   # the paired replacement recording, if any
    ref: dict[str, Any]


@dataclass
class EndpointData:
    id: str
    ref: str                              # "METHOD path" of the legacy endpoint
    method: str
    path: str
    request_schema: Any
    response_schemas: dict[str, Any]
    established_statuses: set[str]
    replacement_request_schema: Any       # of the paired replacement endpoint, if any
    requires_auth: bool
    page_param: str | None = None
    limit_param: str | None = None
    max_limit: int | None = None


@dataclass
class RunInput:
    document: AdapterDocument
    behaviours: list[dict[str, Any]]
    fixtures: list[FixtureData]
    endpoints: dict[str, EndpointData]
    invariants: list[dict[str, Any]]
    overlap_fixture_ids: set[str]
    layers: list[str]
    permissions: Permissions
    max_examples: int = 20
    seed: int = 0


@dataclass
class PlannedCheck:
    behaviour_key: str
    behaviour_id: str
    group: str
    endpoint_id: str | None
    layer: str
    category: str
    name: str
    oracle: str
    kind: str
    source: str | None = None             # offline | recorded | generated | None
    effect: str | None = None
    data: dict[str, Any] = field(default_factory=dict)
    evidence_overlap: bool = False
    evidence_refs: list[Any] = field(default_factory=list)
    # Set by the planner when the outcome is already known.
    outcome: str | None = None
    reason: str = ""

    def describe(self) -> dict[str, Any]:
        return {"behaviour": self.behaviour_key, "group": self.group, "layer": self.layer,
                "category": self.category, "name": self.name, "oracle": self.oracle,
                "traffic_source": self.source, "effect": self.effect,
                "would_run": self.outcome is None,
                "outcome_if_not_run": self.outcome, "reason": self.reason or None}


def response_key(endpoint_ref: str, status: Any) -> str:
    return f"{endpoint_ref} → {status}"


def has_credential(document: AdapterDocument, request: dict[str, Any]) -> bool:
    """Whether a recorded request carried the legacy credential (redacted at import)."""
    inbound = document.auth.inbound
    if inbound.type == "api_key_header" and inbound.header:
        return inbound.header.lower() in {str(k).lower() for k in request.get("headers") or {}}
    if inbound.type == "api_key_query" and inbound.param:
        return inbound.param in (request.get("query") or {})
    if inbound.type in ("bearer", "basic"):
        return "authorization" in {str(k).lower() for k in request.get("headers") or {}}
    return False


def plan(inp: RunInput) -> list[PlannedCheck]:
    """Every check of a run, in a deterministic order."""
    behaviours = {item["key"]: item for item in inp.behaviours}
    checks: list[PlannedCheck] = []

    def assessable(key: str) -> dict[str, Any] | None:
        item = behaviours.get(key)
        if item is None or item["scope"] != "in_scope" or item.get("unsupported_reason"):
            return None  # out of scope or not analysable: no traffic, no checks
        return item

    def add(behaviour: dict[str, Any], *, layer: str, category: str, name: str, oracle: str,
            kind: str, source: str | None, effect: str | None, data: dict[str, Any],
            unresolved: str = "", overlap: bool = False, refs: list[Any] | None = None) -> None:
        check = PlannedCheck(
            behaviour_key=behaviour["key"], behaviour_id=behaviour["id"],
            group=behaviour.get("endpoint_ref") or "project",
            endpoint_id=behaviour.get("endpoint_id"), layer=layer, category=category, name=name,
            oracle=oracle, kind=kind, source=source, effect=effect, data=data,
            evidence_overlap=overlap, evidence_refs=refs or [])
        if unresolved:
            # No evidence establishes the expected result. Never counted as passed.
            check.outcome, check.reason = "unresolved", unresolved
        elif layer not in inp.layers:
            check.outcome, check.reason = "skipped", "layer_not_requested"
        elif source in ("recorded", "generated"):
            denied = refusal(source, effect or "unknown", inp.permissions)
            if denied:
                check.outcome, check.reason = "skipped", denied
        checks.append(check)

    def effect_of(method: str, path: str) -> str:
        return route_effect(find_route(inp.document, method, path))

    # ---- one group of checks per recorded legacy exchange ----------------------------
    for fixture in sorted(inp.fixtures, key=lambda item: (item.endpoint_ref, item.name)):
        status = fixture.response["status"]
        behaviour = assessable(response_key(fixture.endpoint_ref, status))
        endpoint = inp.endpoints.get(fixture.endpoint_ref)
        if behaviour is None or endpoint is None:
            continue
        method, path = fixture.request["method"], fixture.request["path"]
        overlap = fixture.id in inp.overlap_fixture_ids
        refs = [fixture.ref]
        has_request_oracle = fixture.recording is not None or schema_oracle.usable(
            endpoint.replacement_request_schema)
        add(behaviour, layer="offline", category="replay_offline", source="offline",
            name=f"replay request: {fixture.name}", oracle="replacement_request_schema",
            kind="replay_request", effect=None, data={"fixture": fixture.id}, overlap=overlap,
            refs=refs, unresolved="" if has_request_oracle else
            "no replacement request schema and no paired recording establish the expected "
            "upstream request")
        add(behaviour, layer="offline", category="replay_offline", source="offline",
            name=f"replay response: {fixture.name}", oracle="fixture_response",
            kind="replay_response", effect=None, data={"fixture": fixture.id}, overlap=overlap,
            refs=refs, unresolved="" if fixture.recording is not None else
            "no replacement-side response evidence: the fixture has no paired recording")
        add(behaviour, layer="live", category="integration", source="recorded",
            name=f"live replay: {fixture.name}", oracle="fixture_response", kind="live_fixture",
            effect=effect_of(method, path), data={"fixture": fixture.id}, overlap=overlap,
            refs=refs)
        add(behaviour, layer="independent", category="contract", source=None,
            name=f"contract: {fixture.name}", oracle="legacy_contract", kind="contract",
            effect=None, data={"fixture": fixture.id, "status": str(status)}, refs=refs,
            unresolved="" if schema_oracle.usable(endpoint.response_schemas.get(str(status)))
            else "the legacy contract has no schema for this status")

    # ---- per-endpoint behaviours ---------------------------------------------------------
    by_endpoint: dict[str, list[FixtureData]] = {}
    for fixture in inp.fixtures:
        by_endpoint.setdefault(fixture.endpoint_ref, []).append(fixture)
    for ref in sorted(inp.endpoints):
        endpoint = inp.endpoints[ref]
        samples = sorted(by_endpoint.get(ref, []), key=lambda item: item.name)
        sample_path = samples[0].request["path"] if samples else endpoint.path.replace(
            "{", "").replace("}", "")
        behaviour = assessable(f"auth: {ref}")
        if behaviour is not None and endpoint.requires_auth:
            add(behaviour, layer="live", category="integration", source="recorded",
                name=f"no credential is refused: {ref}", oracle="legacy_contract",
                kind="auth_negative", effect=effect_of(endpoint.method, sample_path),
                data={"method": endpoint.method, "path": sample_path},
                refs=behaviour.get("evidence_refs") or [])
        behaviour = assessable(f"pagination traversal: {ref}")
        invariant = next((item for item in inp.invariants
                          if item["kind"] == "pagination" and item["endpoint_ref"] == ref), None)
        if behaviour is not None and endpoint.page_param:
            missing = "" if invariant else (
                "no approved pagination invariant establishes how pages relate")
            walk = {"method": endpoint.method, "path": endpoint.path,
                    "page_param": endpoint.page_param, "limit_param": endpoint.limit_param,
                    "invariant": invariant["definition"] if invariant else None}
            effect = effect_of(endpoint.method, endpoint.path)
            add(behaviour, layer="live", category="integration", source="recorded",
                name=f"walk {WALK_PAGES} pages: {ref}", oracle="invariant",
                kind="pagination_walk", effect=effect, data=walk, unresolved=missing,
                refs=invariant["evidence_refs"] if invariant else [])
            add(behaviour, layer="independent", category="property", source="generated",
                name=f"generated pages and sizes: {ref}", oracle="invariant",
                kind="property_pagination", effect=effect,
                data={**walk, "max_limit": endpoint.max_limit}, unresolved=missing,
                refs=invariant["evidence_refs"] if invariant else [])

    # ---- echo invariants, under generated traffic ---------------------------------------
    for invariant in sorted(inp.invariants, key=lambda item: item["key"]):
        if invariant["kind"] != "echo":
            continue
        endpoint = inp.endpoints.get(invariant["endpoint_ref"])
        statuses = invariant["definition"].get("statuses", [])
        behaviour = next((found for status in statuses if (found := assessable(
            response_key(invariant["endpoint_ref"], status))) is not None), None)
        if endpoint is None or behaviour is None:
            continue
        samples = sorted(by_endpoint.get(endpoint.ref, []), key=lambda item: item.name)
        usable = [item.request for item in samples if 200 <= item.response["status"] < 300]
        add(behaviour, layer="independent", category="property", source="generated",
            name=f"echo {invariant['definition']['request']} → "
                 f"{invariant['definition']['response']}: {endpoint.ref}",
            oracle="invariant", kind="property_echo",
            effect=effect_of(endpoint.method, usable[0]["path"] if usable else endpoint.path),
            data={"invariant": invariant["definition"], "endpoint": endpoint.ref},
            refs=invariant.get("evidence_refs") or [],
            unresolved="" if usable else
            "no recorded successful request to generate variations from")
    return checks
