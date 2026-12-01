"""Verification target, plan, runs and results
(docs/api-contracts.md, "Verification")."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Annotated, Any, Literal

import anyio.from_thread
from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from revenant.api.deps import AdminActor, CurrentProject, DbSession, get_settings, require_admin
from revenant.api.projects import _resolver
from revenant.config import Settings
from revenant.db.models import TestResult, VerificationTarget
from revenant.errors import NotFound, OutboundBlocked, UnsafeUrl
from revenant.security.outbound import check_destination
from revenant.verification.live import RuntimeAccess
from revenant.verification.service import PERMISSIONS, Immutable, VerificationService, execute

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["verification"],
                   dependencies=[Depends(require_admin)])
SettingsDep = Annotated[Settings, Depends(get_settings)]
Layer = Literal["offline", "independent", "live"]
HEADER = r"^[A-Za-z0-9\-]{1,64}$"


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResetRequest(_Body):
    path: str = Field(pattern=r"^/[^?#\s]*$", max_length=500)


class TargetBody(_Body):
    base_url: str = Field(min_length=1, max_length=2000)
    label: str = Field(default="", max_length=200)
    # All three are off unless the request turns them on.
    allow_replay_traffic: bool = False
    allow_generated_traffic: bool = False
    allow_state_changing_traffic: bool = False
    sandbox_headers: dict[str, str] = Field(default_factory=dict)
    reset_request: ResetRequest | None = None


class RunRequest(_Body):
    adapter_version: int | None = Field(default=None, ge=1)
    layers: list[Layer] = Field(default=["offline", "independent", "live"], min_length=1)
    hypothesis_max_examples: int = Field(default=20, ge=1, le=200)
    seed: int = Field(default=0, ge=0, le=2**31)


# ---- the run summary: nothing in it is optional ---------------------------------------------


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Provenance(_Out):
    reconstruction_id: str
    evidence_version: int
    evidence_fingerprint: str
    inventory_size: int
    inventory_fingerprint: str
    evidence_changed_since_run: bool


class Compatibility(_Out):
    value: float | None
    value_excluding_evidence_overlap: float | None
    behaviours_tested: int
    behaviours_total: int
    tested_share: float | None
    checks_executed: int
    checks_planned_executable: int
    checks_unresolved: int
    low_tested_share: bool


class Coverage(_Out):
    value: float | None
    numerator: int
    denominator: int


class RunSummary(_Out):
    """A summary cannot be returned with one metric, without a denominator, or
    without the state breakdown and the lists of what is unknown."""

    id: str
    sequence: int
    status: str
    incomplete: bool
    error: str | None
    adapter_version: int | None
    layers: list[str]
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    provenance: Provenance
    target: dict[str, Any] | None
    state_changing_traffic: dict[str, Any]
    formula_version: str
    weights: dict[str, float]
    statement: str
    behavioural_compatibility: Compatibility
    evidence_coverage: Coverage
    behaviour_states: dict[str, Any]
    check_totals: dict[str, int]
    by_category: dict[str, Any]
    by_group: list[dict[str, Any]]
    partially_verified: list[dict[str, Any]]
    unresolved: list[dict[str, Any]]
    not_assessed: list[dict[str, Any]]


def _target(row: VerificationTarget | None) -> dict[str, Any]:
    if row is None:
        return {"declared": False, **{name: False for name in PERMISSIONS}}
    return {"declared": True, "base_url": row.base_url, "label": row.label,
            **{name: getattr(row, name) for name in PERMISSIONS},
            "sandbox_headers": row.sandbox_headers,
            "reset_request": {"path": row.reset_path} if row.reset_path else None,
            "updated_at": row.updated_at}


def _result(row: TestResult) -> dict[str, Any]:
    return {"id": row.id, "position": row.position, "behaviour": row.behaviour_key,
            "behaviour_id": row.behaviour_id, "endpoint_id": row.endpoint_id,
            "group": row.group_key, "layer": row.layer, "category": row.category,
            "traffic_source": row.traffic_source, "effect": row.effect, "name": row.name,
            "outcome": row.outcome, "oracle": row.oracle,
            "evidence_overlap": row.evidence_overlap, "ignored_fields": row.ignored_fields,
            "detail": row.detail, "evidence_refs": row.evidence_refs,
            "duration_ms": row.duration_ms}


def _brief(service: VerificationService, project: Any, run: Any) -> dict[str, Any]:
    out = {"id": run.id, "sequence": run.sequence, "status": run.status,
           "incomplete": run.incomplete, "error": run.error, "layers": run.layers,
           "created_at": run.created_at, "finished_at": run.finished_at,
           "evidence_version": run.evidence_version, "inventory_size": run.inventory_size,
           "evidence_changed_since_run":
               run.evidence_fingerprint != project.evidence_fingerprint}
    if run.status == "completed" and run.summary:
        # Both metrics, each with its denominators, or neither.
        out["behavioural_compatibility"] = run.summary["behavioural_compatibility"]
        out["evidence_coverage"] = run.summary["evidence_coverage"]
        out["behaviour_states"] = run.summary["behaviour_states"]
    return out


# ---- target -------------------------------------------------------------------------------


@router.get("/verification-target")
def get_target(project: CurrentProject, session: DbSession,
               settings: SettingsDep) -> dict[str, Any]:
    return _target(VerificationService(session, settings).target(project.id))


@router.put("/verification-target")
def put_target(body: TargetBody, request: Request, project: CurrentProject, session: DbSession,
               settings: SettingsDep, actor: AdminActor) -> dict[str, Any]:
    for name in body.sandbox_headers:
        if not name.replace("-", "").isalnum() or name.lower() in (
                "authorization", "cookie", "proxy-authorization", "host", "content-length"):
            raise UnsafeUrl("A sandbox header is not acceptable.",
                            details=[{"field": "sandbox_headers", "issue": "invalid name"}],
                            code="validation_failed")
    try:
        anyio.from_thread.run(check_destination, body.base_url, settings, _resolver(request))
    except OutboundBlocked as exc:
        raise UnsafeUrl("The test target URL is not allowed.",
                        details=[{"field": "base_url", "issue": str(exc)}]) from exc
    except OSError:
        pass  # does not resolve from here; the guard runs again on every connection
    row = VerificationService(session, settings).set_target(project, {
        "base_url": body.base_url.rstrip("/"), "label": body.label,
        **{name: getattr(body, name) for name in PERMISSIONS},
        "sandbox_headers": body.sandbox_headers,
        "reset_path": body.reset_request.path if body.reset_request else None}, actor)
    return _target(row)


# ---- plan and runs ------------------------------------------------------------------------


@router.get("/verification-plan")
def get_plan(project: CurrentProject, session: DbSession, settings: SettingsDep,
             ) -> dict[str, Any]:
    return VerificationService(session, settings).preview(project)


@router.post("/verification-runs", status_code=202)
async def start_run(request: Request, project_id: str, settings: SettingsDep,
                    actor: AdminActor, body: RunRequest | None = None) -> dict[str, Any]:
    """Snapshot everything the run depends on, then execute it in the background."""
    options = body or RunRequest()
    app = request.app
    database = app.state.database

    def create() -> dict[str, Any]:
        with database.session() as session:
            from revenant.db.models import Project
            project = session.get(Project, project_id)
            if project is None:
                raise NotFound("Project not found.")
            service = VerificationService(session, settings)
            run = service.start(project, adapter_version=options.adapter_version,
                                layers=list(options.layers),
                                max_examples=options.hypothesis_max_examples,
                                seed=options.seed, actor=actor)
            session.flush()
            return _brief(service, project, run)

    started = await asyncio.to_thread(create)
    access = RuntimeAccess(loop=asyncio.get_running_loop(), lease=app.state.lease,
                           client=app.state.proxy.client, settings=settings,
                           keys=app.state.runtime.keys)
    task = asyncio.get_running_loop().create_task(
        asyncio.to_thread(execute, database, settings, started["id"], access))
    # Keep a reference so the task is not collected before it finishes.
    app.state.verification_tasks.add(task)
    task.add_done_callback(app.state.verification_tasks.discard)
    return started


@router.get("/verification-runs")
def list_runs(project: CurrentProject, session: DbSession, settings: SettingsDep,
              limit: Annotated[int, Query(ge=1, le=200)] = 50,
              offset: Annotated[int, Query(ge=0)] = 0) -> dict[str, Any]:
    service = VerificationService(session, settings)
    rows = service.runs(project.id)
    return {"items": [_brief(service, project, row) for row in rows[offset:offset + limit]],
            "total": len(rows)}


@router.get("/verification-runs/{run_id}", response_model=None)
def get_run(run_id: str, project: CurrentProject, session: DbSession,
            settings: SettingsDep) -> Any:
    service = VerificationService(session, settings)
    run = service.run(project.id, run_id)
    if run.status != "completed":
        # Not finished, or errored: there are no metrics to report yet.
        return _brief(service, project, run)
    return RunSummary.model_validate(service.summary(project, run))


@router.get("/verification-runs/{run_id}/results")
def list_results(
    run_id: str, project: CurrentProject, session: DbSession, settings: SettingsDep,
    outcome: Annotated[Literal["passed", "failed", "unresolved", "skipped", "error"] | None,
                       Query()] = None,
    layer: Annotated[Layer | None, Query()] = None,
    category: Annotated[Literal["replay_offline", "contract", "property", "integration"] | None,
                        Query()] = None,
    traffic_source: Annotated[Literal["offline", "recorded", "generated"] | None, Query()] = None,
    effect: Annotated[Literal["read_only", "state_changing", "unknown"] | None, Query()] = None,
    endpoint_id: Annotated[str | None, Query(max_length=36)] = None,
    evidence_overlap: Annotated[bool | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    service = VerificationService(session, settings)
    run = service.run(project.id, run_id)
    rows = service.results(run.id, outcome=outcome, layer=layer, category=category,
                           traffic_source=traffic_source, effect=effect,
                           endpoint_id=endpoint_id, evidence_overlap=evidence_overlap)
    return {"items": [_result(row) for row in rows[offset:offset + limit]], "total": len(rows)}


@router.api_route("/verification-runs/{run_id}", methods=["PUT", "PATCH", "DELETE"],
                  include_in_schema=False)
def modify_run(run_id: str, project: CurrentProject, session: DbSession,
               settings: SettingsDep) -> None:
    """There is no way to modify, recompute or delete a run."""
    VerificationService(session, settings).run(project.id, run_id)
    raise Immutable("A verification run cannot be modified, recomputed or deleted. Start a new "
                    "run instead.")
