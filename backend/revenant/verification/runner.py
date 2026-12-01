"""Executing a verification plan.

The runner drives the system under test (the transformation engine offline, the
runtime live). Whether a result matches the evidence is decided only by the
oracles package, which knows nothing of the engine or the adapter.

Immediately before every live request the dispatcher decides again, on its own,
whether that request may be sent: it reads the route's declared effect from the
run's pinned adapter document, applies the method floor to the actual methods,
and consults the permission snapshot. It trusts no classification in the plan.
"""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Callable
from typing import Any

from hypothesis import HealthCheck, given, seed, settings
from hypothesis import strategies as st

from revenant.adapter.compiler import find_route
from revenant.adapter.document import AdapterDocument
from revenant.transform.engine import (
    TransformError,
    request_scopes,
    transform_request,
    transform_response,
)
from revenant.verification.oracles import diff, invariants
from revenant.verification.oracles import schema as schema_oracle
from revenant.verification.permissions import Permissions, refusal, route_effect
from revenant.verification.planner import (
    WALK_PAGES,
    EndpointData,
    FixtureData,
    PlannedCheck,
    RunInput,
    has_credential,
)

# (method, path, query, body, with_credential) -> (status, parsed body)
Transport = Callable[[str, str, dict[str, Any], Any, bool], tuple[int, Any]]
ORDER = {"replay_request": 0, "replay_response": 0, "live_fixture": 1, "auth_negative": 1,
         "pagination_walk": 1, "property_echo": 2, "property_pagination": 2, "contract": 3}


class Blocked(Exception):
    """The dispatcher refused to send a request."""

    def __init__(self, reason: str, effect: str) -> None:
        super().__init__(reason)
        self.reason = reason
        self.effect = effect


class Dispatcher:
    """The only way a verification request reaches the runtime."""

    def __init__(self, document: AdapterDocument, permissions: Permissions,
                 transport: Transport | None) -> None:
        self.document = document
        self.permissions = permissions
        self.transport = transport
        self.sent: Counter[tuple[str, str]] = Counter()
        self.refused: list[dict[str, str]] = []

    def send(self, source: str, method: str, path: str, query: dict[str, Any] | None = None,
             body: Any = None, *, credential: bool = True) -> tuple[int, Any]:
        # Recomputed here from the pinned adapter version and the request itself.
        effect = route_effect(find_route(self.document, method, path))
        reason = refusal(source, effect, self.permissions)
        if source not in ("recorded", "generated"):
            # Only live traffic passes through here. Anything else is a mistake.
            reason = "blocked_unauthorised_request"
        if reason is None and self.transport is None:
            reason = "no_test_target"
        if reason is not None or self.transport is None:
            self.refused.append({"source": source, "effect": effect, "reason": reason or ""})
            raise Blocked(reason or "no_test_target", effect)
        self.sent[(source, effect)] += 1
        return self.transport(method, path, dict(query or {}), body, credential)


def _legacy_scopes(route: Any, request: dict[str, Any]) -> dict[str, Any]:
    return request_scopes(route, request["path"], request.get("query") or {}, {},
                          request.get("body"))


def _judge(expected: dict[str, Any], status: int, body: Any,
           variable: list[str]) -> tuple[str, dict[str, Any], int]:
    """Compare a legacy-shaped response with the recorded one. Oracle: the fixture."""
    comparison = diff.compare(expected.get("body"), body, variable)
    detail: dict[str, Any] = {"status": {"expected": expected["status"], "actual": status},
                              "differences": comparison.differences,
                              "fields_compared": comparison.compared}
    if status != expected["status"]:
        return "failed", detail, comparison.ignored
    if expected.get("body") is not None and comparison.compared == 0:
        # Normalisation cannot erase a test: nothing compared is not a pass.
        detail["reason"] = "declared normalisation leaves no field to compare"
        return "unresolved", detail, comparison.ignored
    return ("passed" if comparison.equal else "failed"), detail, comparison.ignored


class Runner:
    def __init__(self, inp: RunInput, transport: Transport | None,
                 reset_failed: bool = False, live_unavailable: str | None = None) -> None:
        self.inp = inp
        self.dispatcher = Dispatcher(inp.document, inp.permissions, transport)
        self.reset_failed = reset_failed
        self.live_unavailable = live_unavailable
        self.fixtures = {item.id: item for item in inp.fixtures}
        # Legacy-shaped responses produced during the run, for the contract checks.
        self.outputs: dict[str, list[tuple[int, Any]]] = {}

    # ------------------------------------------------------------------ driving

    def execute(self, plan: list[PlannedCheck]) -> list[dict[str, Any]]:
        results: dict[int, dict[str, Any]] = {}
        order = sorted(range(len(plan)), key=lambda index: (ORDER[plan[index].kind], index))
        for index in order:
            check = plan[index]
            started = time.monotonic()
            outcome, detail, ignored = self._one(check)
            if check.effect is not None:
                detail.setdefault("effect", check.effect)
            results[index] = {
                "position": index, "outcome": outcome, "detail": detail,
                "ignored_fields": ignored,
                "duration_ms": int((time.monotonic() - started) * 1000)}
        return [results[index] for index in range(len(plan))]

    def _one(self, check: PlannedCheck) -> tuple[str, dict[str, Any], int]:
        if check.outcome is not None:
            return check.outcome, {"reason": check.reason}, 0
        if check.source in ("recorded", "generated") and self.live_unavailable:
            # Authorised, but the traffic could not be set up: a fault, not a verdict.
            return "error", {"reason": self.live_unavailable}, 0
        if (self.reset_failed and check.source in ("recorded", "generated")
                and check.effect != "read_only"):
            return "skipped", {"reason": "target_reset_failed"}, 0
        try:
            handler: Callable[[PlannedCheck], tuple[str, dict[str, Any], int]] = getattr(
                self, f"_{check.kind}")
            return handler(check)
        except Blocked as blocked:
            # The plan said this could be sent and the dispatcher disagreed.
            return "error", {"reason": "blocked_unauthorised_request",
                             "dispatcher": blocked.reason, "effect": blocked.effect}, 0
        except TransformError as exc:
            return "failed", {"reason": "transform_error", "code": exc.code,
                              "rule_index": exc.rule_index}, 0
        except Exception as exc:  # noqa: BLE001 - an infrastructure fault, not a verdict
            return "error", {"reason": "infrastructure_error", "type": type(exc).__name__}, 0

    # ------------------------------------------------------------------ layer A

    def _replay_request(self, check: PlannedCheck) -> tuple[str, dict[str, Any], int]:
        fixture = self.fixtures[check.data["fixture"]]
        endpoint = self.inp.endpoints[fixture.endpoint_ref]
        request = fixture.request
        route = find_route(self.inp.document, request["method"], request["path"])
        if route is None:
            return "failed", {"reason": "no route in the adapter for this legacy operation"}, 0
        upstream = transform_request(route, _legacy_scopes(route, request))
        detail: dict[str, Any] = {"upstream": {"method": upstream.method,
                                               "path": upstream.path}}
        problems: list[Any] = []
        if schema_oracle.usable(endpoint.replacement_request_schema) and (
                upstream.body is not None):
            found = schema_oracle.violations(upstream.body, endpoint.replacement_request_schema)
            detail["schema_violations"] = found
            problems += found
        ignored = 0
        if fixture.recording is not None:
            recorded = fixture.recording["request"]
            comparison = diff.compare(
                {"method": recorded["method"], "path": recorded["path"],
                 "query": recorded.get("query") or {}, "body": recorded.get("body")},
                {"method": upstream.method, "path": upstream.path, "query": upstream.query,
                 "body": upstream.body})
            detail["differences"] = comparison.differences
            problems += comparison.differences
            ignored = comparison.ignored
        return ("failed" if problems else "passed"), detail, ignored

    def _replay_response(self, check: PlannedCheck) -> tuple[str, dict[str, Any], int]:
        fixture = self.fixtures[check.data["fixture"]]
        recording = fixture.recording or {}
        route = find_route(self.inp.document, fixture.request["method"],
                           fixture.request["path"])
        if route is None:
            return "failed", {"reason": "no route in the adapter for this legacy operation"}, 0
        received = recording["response"]
        legacy = transform_response(route, self.inp.document.error_envelope.rules,
                                    received["status"], received.get("body"),
                                    _legacy_scopes(route, fixture.request))
        self.outputs.setdefault(fixture.id, []).append((legacy.status, legacy.body))
        outcome, detail, ignored = _judge(fixture.response, legacy.status, legacy.body,
                                          fixture.variable_fields)
        detail["unmapped_error"] = legacy.unmapped_error
        return outcome, detail, ignored

    # ------------------------------------------------------------------ layer C

    def _live_fixture(self, check: PlannedCheck) -> tuple[str, dict[str, Any], int]:
        fixture = self.fixtures[check.data["fixture"]]
        request = fixture.request
        status, body = self.dispatcher.send(
            "recorded", request["method"], request["path"], request.get("query"),
            request.get("body"), credential=has_credential(self.inp.document, request))
        self.outputs.setdefault(fixture.id, []).append((status, body))
        return _judge(fixture.response, status, body, fixture.variable_fields)

    def _auth_negative(self, check: PlannedCheck) -> tuple[str, dict[str, Any], int]:
        status, _body = self.dispatcher.send("recorded", check.data["method"],
                                             check.data["path"], credential=False)
        detail = {"status": {"expected": 401, "actual": status}}
        return ("passed" if status == 401 else "failed"), detail, 0

    def _pages(self, source: str, data: dict[str, Any], numbers: list[int],
               limit: int) -> tuple[dict[int, tuple[int | None, Any]], list[str]]:
        pages: dict[int, tuple[int | None, Any]] = {}
        problems: list[str] = []
        for number in numbers:
            query = {data["page_param"]: number}
            if data.get("limit_param"):
                query[data["limit_param"]] = limit
            status, body = self.dispatcher.send(source, data["method"], data["path"], query)
            if status != 200:
                problems.append(f"page {number} answered {status}")
            else:
                pages[number] = (limit, body)
        return pages, problems

    def _pagination_walk(self, check: PlannedCheck) -> tuple[str, dict[str, Any], int]:
        pages, problems = self._pages("recorded", check.data, list(range(1, WALK_PAGES + 1)), 2)
        problems += invariants.pagination(check.data["invariant"], pages)
        return ("failed" if problems else "passed"), {"problems": problems,
                                                      "pages": sorted(pages)}, 0

    # ------------------------------------------------------------------ layer B, generated

    def _property(self, strategy: Any, body: Callable[[Any], list[str] | None]
                  ) -> tuple[str, dict[str, Any], int]:
        """One invariant is one check, however many examples are generated."""
        seen = {"examples": 0, "applicable": 0}
        failing: list[Any] = []

        @seed(self.inp.seed)
        @settings(max_examples=self.inp.max_examples, deadline=None, database=None,
                  derandomize=False, report_multiple_bugs=False,
                  suppress_health_check=list(HealthCheck))
        @given(strategy)
        def run(example: Any) -> None:
            seen["examples"] += 1
            problems = body(example)
            if problems is None:
                return
            seen["applicable"] += 1
            if problems:
                failing[:] = [{"example": example, "problems": problems}]
                raise AssertionError("invariant violated")

        try:
            run()
        except AssertionError:
            # Hypothesis replays its minimal failing example last.
            return "failed", {**seen, "minimal_failing_example": failing[0]}, 0
        if not seen["applicable"]:
            return "skipped", {**seen, "reason": "no generated example produced a response "
                                                 "the invariant applies to"}, 0
        return "passed", dict(seen), 0

    def _property_echo(self, check: PlannedCheck) -> tuple[str, dict[str, Any], int]:
        endpoint: EndpointData = self.inp.endpoints[check.data["endpoint"]]
        definition = check.data["invariant"]
        recorded = [item.request for item in self.inp.fixtures
                    if item.endpoint_ref == endpoint.ref and 200 <= item.response["status"] < 300]
        scope, _, pointer = definition["request"].partition(":")
        name = pointer[2:]
        observed = [value for request in recorded
                    if (value := invariants.request_value(_as_request(endpoint, request),
                                                          definition["request"]))
                    is not invariants.MISSING]
        values: Any = st.sampled_from(observed) if observed else st.nothing()
        if scope == "body" and observed and all(
                isinstance(v, int) and not isinstance(v, bool) for v in observed):
            # Numbers are varied freely; other values are drawn from what was recorded.
            values = st.one_of(values, st.integers(1, 100_000))

        def exercise(example: tuple[dict[str, Any], Any]) -> list[str] | None:
            base, value = example
            request = _with_value(endpoint, base, scope, name, value)
            status, body = self.dispatcher.send(
                "generated", request["method"], request["path"], request.get("query"),
                request.get("body"))
            return invariants.echo(definition, _as_request(endpoint, request), status, body)

        return self._property(st.tuples(st.sampled_from(recorded), values), exercise)

    def _property_pagination(self, check: PlannedCheck) -> tuple[str, dict[str, Any], int]:
        top = min(check.data.get("max_limit") or 5, 5)

        def exercise(example: tuple[int, int]) -> list[str] | None:
            page, limit = example
            pages, problems = self._pages("generated", check.data, [page, page + 1], limit)
            return problems + invariants.pagination(check.data["invariant"], pages)

        return self._property(st.tuples(st.integers(1, 4), st.integers(1, top)), exercise)

    # ------------------------------------------------------------------ layer B, contract

    def _contract(self, check: PlannedCheck) -> tuple[str, dict[str, Any], int]:
        fixture: FixtureData = self.fixtures[check.data["fixture"]]
        endpoint = self.inp.endpoints[fixture.endpoint_ref]
        produced = self.outputs.get(fixture.id, [])
        if not produced:
            return "skipped", {"reason": "no_legacy_response_was_produced"}, 0
        problems: list[str] = []
        for status, body in produced:
            if str(status) not in endpoint.established_statuses:
                problems.append(f"status {status} is not one the evidence establishes for "
                                f"{endpoint.ref}")
            contract = endpoint.response_schemas.get(str(status))
            if isinstance(contract, dict) and schema_oracle.usable(contract):
                problems += schema_oracle.violations(body, contract)
        return ("failed" if problems else "passed"), {
            "problems": sorted(set(problems)), "responses_checked": len(produced)}, 0


def _as_request(endpoint: EndpointData, request: dict[str, Any]) -> dict[str, Any]:
    """A recorded request in the form the invariant oracle reads."""
    expected, actual = endpoint.path.strip("/").split("/"), request["path"].strip("/").split("/")
    params = {part[1:-1]: value for part, value in zip(expected, actual, strict=False)
              if part.startswith("{")}
    return {"body": request.get("body"), "query": request.get("query") or {}, "path": params}


def _with_value(endpoint: EndpointData, base: dict[str, Any], scope: str, name: str,
                value: Any) -> dict[str, Any]:
    """A copy of a recorded request with one top-level value replaced."""
    request = {"method": base["method"], "path": base["path"],
               "query": dict(base.get("query") or {}),
               "body": dict(base["body"]) if isinstance(base.get("body"), dict) else base.get(
                   "body")}
    if scope == "body" and isinstance(request["body"], dict) and "." not in name:
        request["body"][name] = value
    elif scope == "query":
        request["query"][name] = value
    elif scope == "path":
        parts = endpoint.path.strip("/").split("/")
        actual = base["path"].strip("/").split("/")
        request["path"] = "/" + "/".join(
            str(value) if part == "{" + name + "}" else current
            for part, current in zip(parts, actual, strict=False))
    return request
