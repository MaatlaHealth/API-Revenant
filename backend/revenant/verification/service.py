"""Verification runs: starting, executing, storing and reading them.

Rules enforced here:
* a run is refused on a stale reconstruction;
* everything a run depends on is snapshotted when it starts: evidence version,
  inventory and scopes, configuration, the target and its permissions, the
  formula version and weights;
* results, behaviour states and scores are written once, when the run ends. No
  function in this module updates a completed or errored run;
* the evidence used as oracles is hashed before and after the run: verification
  must not alter it, and there is no way to record adapter output as expected.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from revenant import audit
from revenant.adapter.compiler import StaleReconstruction
from revenant.adapter.validator import Context, validate
from revenant.config import Settings
from revenant.db.base import utcnow
from revenant.db.models import (
    AdapterVersion,
    Behaviour,
    Endpoint,
    Fixture,
    Gap,
    Invariant,
    Mapping,
    Project,
    Reconstruction,
    TestResult,
    VerificationBehaviourState,
    VerificationRun,
    VerificationTarget,
)
from revenant.db.session import Database
from revenant.errors import ApiError, Conflict, NotFound
from revenant.evidence.openapi import PAGINATION_ROLES
from revenant.evidence.service import current_files
from revenant.verification import FORMULA_VERSION, STATEMENT, WEIGHTS, scoring
from revenant.verification.live import LiveUnavailable, RuntimeAccess, connect
from revenant.verification.permissions import Permissions, route_effect
from revenant.verification.planner import (
    LAYERS,
    EndpointData,
    FixtureData,
    PlannedCheck,
    RunInput,
    plan,
)
from revenant.verification.runner import Runner

log = structlog.get_logger("revenant.verification")
PERMISSIONS = ("allow_replay_traffic", "allow_generated_traffic", "allow_state_changing_traffic")


class Immutable(ApiError):
    status_code = 409
    code = "immutable"


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def target_snapshot(target: VerificationTarget | None) -> dict[str, Any] | None:
    if target is None:
        return None
    return {"base_url": target.base_url, "label": target.label,
            **{name: getattr(target, name) for name in PERMISSIONS},
            "sandbox_headers": dict(target.sandbox_headers or {}),
            "reset_path": target.reset_path}


def build_input(session: Session, project: Project, reconstruction: Reconstruction,
                adapter: AdapterVersion, config: dict[str, Any],
                target: dict[str, Any] | None) -> tuple[RunInput, str]:
    """Everything a run reads, as plain data, and the fingerprint of its oracles."""
    document, problems = validate(adapter.document, Context(
        allow_unauthenticated=project.settings.get("allow_unauthenticated_runtime") is True))
    if document is None or problems:
        raise Conflict("The adapter version failed validation and cannot be verified.")
    scopes: dict[str, list[str]] = config.get("scopes", {})
    needed = {gap.behaviour_key: gap.missing for gap in session.scalars(
        select(Gap).where(Gap.reconstruction_id == reconstruction.id))}
    behaviours: list[dict[str, Any]] = []
    for row in session.scalars(select(Behaviour).where(
            Behaviour.reconstruction_id == reconstruction.id).order_by(Behaviour.key)):
        scope, note = scopes.get(row.key, [row.scope, row.scope_note])
        behaviours.append({
            "id": row.id, "key": row.key, "kind": row.kind, "endpoint_id": row.endpoint_id,
            "endpoint_ref": row.endpoint_ref, "scope": scope, "scope_note": note,
            "unsupported_reason": row.unsupported_reason, "evidence_refs": row.evidence_refs,
            "has_evidence": bool(row.evidence_refs),
            "evidence_needed": needed.get(row.key, "")})

    current = {item.id for item in current_files(session, project.id)}
    rows = [item for item in session.scalars(select(Fixture).where(
        Fixture.project_id == project.id).order_by(Fixture.name)) if item.evidence_file_id
        in current]
    recordings = {item.pair_with: item for item in rows if item.side == "replacement"
                  and item.pair_with}
    endpoints_by_id = {row.id: row for row in session.scalars(select(Endpoint).where(
        Endpoint.project_id == project.id))}
    fixtures: list[FixtureData] = []
    for recorded in rows:
        holder = endpoints_by_id.get(recorded.endpoint_id or "")
        if recorded.side != "legacy" or holder is None:
            continue
        paired = recordings.get(recorded.id)
        fixtures.append(FixtureData(
            id=recorded.id, name=recorded.name,
            endpoint_ref=f"{holder.method} {holder.path_template}",
            request=recorded.request, response=recorded.expected_response,
            variable_fields=list(recorded.normalisation.get("variable_fields", [])),
            recording={"id": paired.id, "name": paired.name, "request": paired.request,
                       "response": paired.expected_response} if paired else None,
            ref={"type": "fixture", "fixture_id": recorded.id, "name": recorded.name,
                 "evidence_file_id": recorded.evidence_file_id}))

    pairs = {pair["legacy"]["endpoint_id"]: pair["replacement"]["endpoint_id"]
             for pair in reconstruction.report.get("pairs", [])}
    established: dict[str, set[str]] = {}
    for item in behaviours:
        if item["kind"] == "response" and item["endpoint_ref"]:
            established.setdefault(item["endpoint_ref"], set()).add(
                item["key"].rsplit(" → ", 1)[1])
    with_auth = {item["endpoint_ref"] for item in behaviours if item["kind"] == "auth"}
    endpoints: dict[str, EndpointData] = {}
    for ref in sorted({item["endpoint_ref"] for item in behaviours if item["endpoint_ref"]}):
        owner = next((row for row in endpoints_by_id.values() if row.side == "legacy"
                      and f"{row.method} {row.path_template}" == ref), None)
        if owner is None:
            continue
        replacement = endpoints_by_id.get(pairs.get(owner.id, ""))
        data = EndpointData(
            id=owner.id, ref=ref, method=owner.method, path=owner.path_template,
            request_schema=owner.request_schema, response_schemas=owner.response_schemas,
            established_statuses=established.get(ref, set()),
            replacement_request_schema=replacement.request_schema if replacement else None,
            requires_auth=ref in with_auth)
        for parameter in owner.parameters:
            role = PAGINATION_ROLES.get(str(parameter.get("name", "")).lower())
            if parameter.get("in") == "query" and role == "page":
                data.page_param = parameter["name"]
            elif parameter.get("in") == "query" and role == "limit":
                data.limit_param = parameter["name"]
                data.max_limit = parameter.get("maximum")
        endpoints[ref] = data

    # An inferred invariant is used only once a person has approved it.
    invariants = [
        {"id": row.id, "key": row.key, "endpoint_ref": row.endpoint_ref, "kind": row.kind,
         "definition": row.definition, "evidence_refs": row.evidence_refs}
        for row in session.scalars(select(Invariant).where(
            Invariant.reconstruction_id == reconstruction.id, Invariant.status == "active")
            .order_by(Invariant.key))]

    # A fixture that is evidence for a compiled mapping tends to pass its own replay.
    overlap: set[str] = set()
    by_recording = {paired.id: legacy_id for legacy_id, paired in recordings.items()}
    for mapping in session.scalars(select(Mapping).where(
            Mapping.id.in_(list(adapter.mapping_ids)))):
        for ref in mapping.evidence_refs:
            if ref.get("type") == "fixture":
                overlap.add(by_recording.get(ref["fixture_id"], ref["fixture_id"]))

    oracle_fingerprint = _hash({
        "fixtures": sorted((item.id, item.content_sha256) for item in rows),
        "contracts": {ref: [item.request_schema, item.response_schemas,
                            item.replacement_request_schema]
                      for ref, item in endpoints.items()},
        "invariants": [(item["key"], item["definition"]) for item in invariants],
    })
    return RunInput(
        document=document, behaviours=behaviours, fixtures=fixtures, endpoints=endpoints,
        invariants=invariants, overlap_fixture_ids=overlap, layers=list(config["layers"]),
        permissions=Permissions.from_snapshot(target),
        max_examples=int(config["max_examples"]), seed=int(config["seed"])), oracle_fingerprint


def unknown_operations(inp: RunInput) -> list[dict[str, Any]]:
    """Operations whose effect nobody has established, so they can be declared."""
    routed = {(route.match.method, route.match.path): route for route in inp.document.routes}
    found = []
    for ref in sorted(inp.endpoints):
        endpoint = inp.endpoints[ref]
        route = routed.get((endpoint.method, endpoint.path))
        if route_effect(route) == "unknown":
            found.append({"legacy": ref, "replacement": f"{route.upstream.method} "
                          f"{route.upstream.path}" if route else None,
                          "reason": "no approved effect declaration" if route
                          else "no route in the adapter"})
    return found


class VerificationService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    # ------------------------------------------------------------------ target

    def target(self, project_id: str) -> VerificationTarget | None:
        return self.session.scalar(select(VerificationTarget).where(
            VerificationTarget.project_id == project_id))

    def set_target(self, project: Project, values: dict[str, Any], actor: str
                   ) -> VerificationTarget:
        row = self.target(project.id)
        before = {name: getattr(row, name) if row else False for name in PERMISSIONS}
        if row is None:
            # Every permission starts disabled; each must be granted explicitly.
            row = VerificationTarget(project_id=project.id, base_url=values["base_url"])
            self.session.add(row)
        for name, value in values.items():
            setattr(row, name, value)
        self.session.flush()
        changed = {name: getattr(row, name) for name in PERMISSIONS
                   if getattr(row, name) != before[name]}
        audit.record(self.session, actor=actor, action="verification.target.update",
                     target_type="verification_target", target_id=row.id,
                     project_id=project.id,
                     meta={"label": row.label, "permissions_changed": changed,
                           "permissions": {name: getattr(row, name) for name in PERMISSIONS}})
        return row

    # ------------------------------------------------------------------ starting

    def _current(self, project: Project, version: int | None
                 ) -> tuple[Reconstruction, AdapterVersion]:
        reconstruction = self.session.scalar(
            select(Reconstruction).where(Reconstruction.project_id == project.id)
            .order_by(Reconstruction.sequence.desc()).limit(1))
        if reconstruction is None:
            raise Conflict("Run a reconstruction and compile an adapter before verifying.")
        if reconstruction.evidence_fingerprint != project.evidence_fingerprint:
            raise StaleReconstruction(
                "Evidence has changed since the last reconstruction. Reconstruct again before "
                "verifying; the existing inventory does not describe the current evidence.")
        query = select(AdapterVersion).where(AdapterVersion.project_id == project.id)
        query = query.where(AdapterVersion.version == version) if version is not None else (
            query.order_by(AdapterVersion.version.desc()).limit(1))
        adapter = self.session.scalar(query)
        if adapter is None:
            raise Conflict("No such adapter version." if version is not None
                           else "Compile an adapter before verifying.")
        if adapter.reconstruction_id != reconstruction.id:
            raise Conflict("This adapter version was compiled from an earlier reconstruction. "
                           "Compile again from the current one.")
        return reconstruction, adapter

    def _snapshot(self, reconstruction: Reconstruction, layers: list[str], max_examples: int,
                  seed: int) -> tuple[dict[str, Any], str, int]:
        scopes = {row.key: [row.scope, row.scope_note] for row in self.session.scalars(
            select(Behaviour).where(Behaviour.reconstruction_id == reconstruction.id))}
        fingerprint = _hash(sorted((key, value[0]) for key, value in scopes.items()))
        return ({"layers": [name for name in LAYERS if name in layers],
                 "max_examples": max_examples, "seed": seed, "scopes": scopes},
                fingerprint, len(scopes))

    def start(self, project: Project, *, adapter_version: int | None, layers: list[str],
              max_examples: int, seed: int, actor: str) -> VerificationRun:
        reconstruction, adapter = self._current(project, adapter_version)
        if self.session.scalar(select(func.count()).select_from(VerificationRun).where(
                VerificationRun.project_id == project.id,
                VerificationRun.status.in_(("queued", "running")))):
            raise Conflict("A verification run is already in progress for this project.")
        config, inventory_fingerprint, size = self._snapshot(
            reconstruction, layers, max_examples, seed)
        target = target_snapshot(self.target(project.id))
        _, oracle_fingerprint = build_input(self.session, project, reconstruction, adapter,
                                            config, target)
        last = self.session.scalar(select(func.max(VerificationRun.sequence)).where(
            VerificationRun.project_id == project.id)) or 0
        run = VerificationRun(
            project_id=project.id, sequence=last + 1, adapter_version_id=adapter.id,
            reconstruction_id=reconstruction.id, status="queued", layers=config["layers"],
            config=config, target=target, evidence_version=reconstruction.evidence_version,
            evidence_fingerprint=reconstruction.evidence_fingerprint, inventory_size=size,
            inventory_fingerprint=inventory_fingerprint, oracle_fingerprint=oracle_fingerprint,
            formula_version=FORMULA_VERSION, weights=dict(WEIGHTS), created_by=actor)
        self.session.add(run)
        self.session.flush()
        audit.record(self.session, actor=actor, action="verification.run.start",
                     target_type="verification_run", target_id=run.id, project_id=project.id,
                     meta={"sequence": run.sequence, "adapter_version": adapter.version,
                           "layers": config["layers"],
                           "permissions": {name: bool((target or {}).get(name))
                                           for name in PERMISSIONS}})
        return run

    def preview(self, project: Project) -> dict[str, Any]:
        """The plan as it would be now, so an operator sees what would be sent first."""
        reconstruction, adapter = self._current(project, None)
        config, _, _ = self._snapshot(reconstruction, list(LAYERS), 20, 0)
        target = target_snapshot(self.target(project.id))
        inp, _ = build_input(self.session, project, reconstruction, adapter, config, target)
        checks = plan(inp)
        return {"adapter_version": adapter.version, "reconstruction_id": reconstruction.id,
                "permissions": {name: bool((target or {}).get(name)) for name in PERMISSIONS},
                "target_declared": target is not None,
                "items": [check.describe() for check in checks], "total": len(checks),
                "would_run": sum(1 for check in checks if check.outcome is None),
                "unknown_operations": unknown_operations(inp)}

    # ------------------------------------------------------------------ reading

    def runs(self, project_id: str) -> list[VerificationRun]:
        return list(self.session.scalars(select(VerificationRun).where(
            VerificationRun.project_id == project_id).order_by(VerificationRun.sequence.desc())))

    def run(self, project_id: str, run_id: str) -> VerificationRun:
        row = self.session.get(VerificationRun, run_id)
        if row is None or row.project_id != project_id:
            raise NotFound("Verification run not found.")
        return row

    def results(self, run_id: str, **filters: Any) -> list[TestResult]:
        query = select(TestResult).where(TestResult.run_id == run_id)
        for name, value in filters.items():
            if value is not None:
                query = query.where(getattr(TestResult, name) == value)
        return list(self.session.scalars(query.order_by(TestResult.position)))

    def states(self, run_id: str) -> dict[str, VerificationBehaviourState]:
        return {row.behaviour_id: row for row in self.session.scalars(
            select(VerificationBehaviourState).where(
                VerificationBehaviourState.run_id == run_id))}

    def latest_for(self, reconstruction_id: str) -> VerificationRun | None:
        return self.session.scalar(select(VerificationRun).where(
            VerificationRun.reconstruction_id == reconstruction_id,
            VerificationRun.status == "completed")
            .order_by(VerificationRun.sequence.desc()).limit(1))

    def summary(self, project: Project, run: VerificationRun) -> dict[str, Any]:
        adapter = self.session.get(AdapterVersion, run.adapter_version_id)
        stored = run.summary or {}
        target = run.target
        return {
            "id": run.id, "sequence": run.sequence, "status": run.status,
            "incomplete": run.incomplete, "error": run.error,
            "adapter_version": adapter.version if adapter else None, "layers": run.layers,
            "created_at": run.created_at, "started_at": run.started_at,
            "finished_at": run.finished_at,
            "provenance": {
                "reconstruction_id": run.reconstruction_id,
                "evidence_version": run.evidence_version,
                "evidence_fingerprint": run.evidence_fingerprint,
                "inventory_size": run.inventory_size,
                "inventory_fingerprint": run.inventory_fingerprint,
                # Computed when read. Nothing stored in the run is changed by it.
                "evidence_changed_since_run":
                    run.evidence_fingerprint != project.evidence_fingerprint,
            },
            "target": None if target is None else {
                "label": target["label"], **{name: target[name] for name in PERMISSIONS}},
            "state_changing_traffic": run.state_changing_traffic,
            "formula_version": run.formula_version, "weights": run.weights,
            "statement": STATEMENT,
            **{key: stored.get(key) for key in (
                "behavioural_compatibility", "evidence_coverage", "behaviour_states",
                "check_totals", "by_category", "by_group", "partially_verified", "unresolved",
                "not_assessed")},
        }


def mark_interrupted(database: Database) -> int:
    """A run that was in progress when the process stopped is errored, never left running."""
    with database.session() as session:
        rows = list(session.scalars(select(VerificationRun).where(
            VerificationRun.status.in_(("queued", "running")))))
        for row in rows:
            row.status, row.error, row.finished_at = "errored", "interrupted", utcnow()
        return len(rows)


def _disclosure(inp: RunInput, checks: list[PlannedCheck], results: list[dict[str, Any]],
                sent: dict[tuple[str, str], int], reset: dict[str, Any]) -> dict[str, Any]:
    enabled = inp.permissions.allow_state_changing_traffic
    requests = {source: {effect: sent.get((source, effect), 0)
                         for effect in ("read_only", "state_changing", "unknown")}
                for source in ("recorded", "generated")}
    blocked = {"state_changing": 0, "unknown": 0}
    for check, result in zip(checks, results, strict=True):
        if result["detail"].get("reason") == "state_changing_traffic_not_authorised" and (
                check.effect in blocked):
            blocked[check.effect] += 1
    if not enabled and any(requests[source][effect] for source in requests
                           for effect in ("state_changing", "unknown")):
        raise AssertionError("state-changing traffic was sent without permission")
    return {"enabled": enabled, "requests_sent": requests, "checks_blocked": blocked,
            "unknown_operations": unknown_operations(inp), "target_reset": reset}


def execute(database: Database, settings: Settings, run_id: str,
            access: RuntimeAccess | None) -> None:
    """Run one verification to the end. Called once, off the event loop."""
    try:
        _execute(database, settings, run_id, access)
    except Exception as exc:  # noqa: BLE001 - the run must end in a stored state
        log.error("verification_run_failed", run_id=run_id, error_type=type(exc).__name__)
        with database.session() as session:
            run = session.get(VerificationRun, run_id)
            if run is not None and run.status in ("queued", "running"):
                run.status, run.finished_at = "errored", utcnow()
                run.error = f"{type(exc).__name__}: {str(exc)[:300]}"


def _execute(database: Database, settings: Settings, run_id: str,
             access: RuntimeAccess | None) -> None:
    transport = None
    reset: Any = None
    live_error: str | None = None
    with database.session() as session:
        run = session.get(VerificationRun, run_id)
        if run is None or run.status != "queued":
            return
        run.status, run.started_at = "running", utcnow()
        project = session.get(Project, run.project_id)
        reconstruction = session.get(Reconstruction, run.reconstruction_id)
        adapter = session.get(AdapterVersion, run.adapter_version_id)
        if project is None or reconstruction is None or adapter is None:
            raise RuntimeError("the run refers to something that no longer exists")
        # Permissions and scopes come from the snapshot, not from their current values.
        inp, fingerprint = build_input(session, project, reconstruction, adapter, run.config,
                                       run.target)
        if fingerprint != run.oracle_fingerprint:
            raise RuntimeError("evidence changed between the start of the run and its execution")
        if run.target is not None and {"live", "independent"} & set(run.layers):
            if access is None:
                live_error = "runtime_not_available"
            else:
                try:
                    transport, reset = connect(access, session, project, adapter, inp.document,
                                               run.target)
                except LiveUnavailable as exc:
                    live_error = str(exc)
        project_id = project.id
    checks = plan(inp)
    outcome = {"declared": bool(run.target and run.target.get("reset_path")),
               "performed": False, "outcome": None}
    reset_failed = False
    will_send = any(check.outcome is None and check.source in ("recorded", "generated")
                    for check in checks)
    if (outcome["declared"] and reset is not None and will_send
            and inp.permissions.allow_state_changing_traffic):
        result = reset()
        outcome.update(performed=True, outcome=result)
        reset_failed = result != "ok"
    runner = Runner(inp, transport, reset_failed, live_error)
    results = runner.execute(checks)

    scored = scoring.summarise(
        [scoring.BehaviourInfo(
            key=item["key"], group=item["endpoint_ref"] or "project", scope=item["scope"],
            scope_note=item["scope_note"], unsupported_reason=item["unsupported_reason"],
            no_evidence_reason="documented, but no evidence shows what the legacy API did"
            if not item["has_evidence"] else "no check could be derived from the evidence",
            evidence_needed=item["evidence_needed"]) for item in inp.behaviours],
        [scoring.Check(check.behaviour_key, check.group, check.category, result["outcome"],
                       check.evidence_overlap, check.name,
                       str(result["detail"].get("reason", "")))
         for check, result in zip(checks, results, strict=True)],
        WEIGHTS)
    traffic = _disclosure(inp, checks, results, dict(runner.dispatcher.sent), outcome)
    behaviour_ids = {item["key"]: item for item in inp.behaviours}

    with database.session() as session:
        run = session.get(VerificationRun, run_id)
        project = session.get(Project, project_id)
        if run is None or project is None or run.status != "running":
            return
        reconstruction = session.get(Reconstruction, run.reconstruction_id)
        adapter = session.get(AdapterVersion, run.adapter_version_id)
        if reconstruction is None or adapter is None:
            raise RuntimeError("the run refers to something that no longer exists")
        _, after = build_input(session, project, reconstruction, adapter, run.config, run.target)
        if after != run.oracle_fingerprint:
            raise RuntimeError("the evidence used as oracles changed during the run")
        for check, result in zip(checks, results, strict=True):
            session.add(TestResult(
                run_id=run.id, position=result["position"], behaviour_id=check.behaviour_id,
                behaviour_key=check.behaviour_key, endpoint_id=check.endpoint_id,
                group_key=check.group, layer=check.layer, category=check.category,
                traffic_source=check.source, effect=check.effect, name=check.name[:700],
                outcome=result["outcome"], oracle=check.oracle,
                evidence_overlap=check.evidence_overlap,
                ignored_fields=result["ignored_fields"], detail=result["detail"],
                evidence_refs=check.evidence_refs, duration_ms=result["duration_ms"]))
        for state in scored.pop("states"):
            item = behaviour_ids[state.key]
            session.add(VerificationBehaviourState(
                run_id=run.id, behaviour_id=item["id"], behaviour_key=state.key,
                group_key=state.group, scope=item["scope"], state=state.state,
                partial=state.partial, reason=state.reason,
                checks_planned_executable=state.checks_planned_executable,
                checks_executed=state.checks_executed,
                checks_unresolved=state.checks_unresolved))
        run.summary = scored
        run.state_changing_traffic = traffic
        run.behavioural_compatibility = scored["behavioural_compatibility"]["value"]
        run.evidence_coverage = scored["evidence_coverage"]["value"]
        run.incomplete = scored["incomplete"]
        run.status, run.finished_at = "completed", utcnow()
        if project.status == "adapter_ready":
            project.status = "verified"
