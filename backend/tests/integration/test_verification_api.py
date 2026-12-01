"""Verification runs on the demonstration, against the real simulator
(requirement 8). What the test target received is read from the simulator
itself, not from the plan or the report."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from sqlalchemy import select, text

from revenant.db.models import Invariant, Project, VerificationRun
from revenant.db.session import Database
from revenant.main import create_app
from revenant.verification.planner import LAYERS
from revenant.verification.service import VerificationService, execute
from tests.integration.test_evidence_api import base
from tests.integration.test_reconstruction_api import EXTRA_FIXTURE, by_key
from tests.integration.test_runtime_e2e import ADMIN, Stack, prepare, runtime_settings
from tests.live import LEGACY_KEY, NOVAPAY_TOKEN, load_simulator, serve

SANDBOX = {"X-NovaPay-Sandbox": "verification"}
READ_ONLY = ("GET /v1/charges", "GET /v1/charges/{id}")


def declare_and_compile(stack: Stack) -> None:
    """Declare the two genuinely read-only operations and compile again."""
    operations = {f"{o['legacy']['method']} {o['legacy']['path']}": o["id"]
                  for o in stack.api("GET", "/operations")["items"]}
    for name in READ_ONLY:
        stack.api("PUT", f"/operations/{operations[name]}/effect",
                  json={"effect": "read_only", "note": "Reads only; checked on the simulator."})
    # The inferred echo invariants are used only once approved.
    for invariant in stack.api("GET", "/invariants", params={"limit": 200})["items"]:
        if invariant["status"] == "proposed":
            stack.api("POST", f"/invariants/{invariant['id']}/approve")
    assert stack.api("POST", "/adapters", expect=201)["version"] == 2


@pytest.fixture
def stack(migrated_url: str, project_id: str) -> Iterator[Stack]:
    simulator = load_simulator()
    with serve(simulator.app) as upstream:
        settings = runtime_settings(migrated_url, upstream)
        app = create_app(settings, supervised=False)
        with serve(app.state.dispatcher) as backend, httpx.Client(
                base_url=backend, headers=ADMIN, timeout=120) as admin:
            prepare(admin, project_id, upstream, start=False)
            found = Stack(settings, simulator, upstream, backend, project_id, admin)
            found.app = app  # type: ignore[attr-defined]
            declare_and_compile(found)
            yield found


def set_target(stack: Stack, *, replay: bool = False, generated: bool = False,
               state_changing: bool = False, reset: str | None = "/__sandbox/verification/reset",
               expect: int = 200, **extra: Any) -> dict:
    body = {"base_url": stack.upstream, "label": "NovaPay simulator (demo)",
            "allow_replay_traffic": replay, "allow_generated_traffic": generated,
            "allow_state_changing_traffic": state_changing, "sandbox_headers": SANDBOX,
            **({"reset_request": {"path": reset}} if reset else {}), **extra}
    return stack.api("PUT", "/verification-target", expect=expect, json=body)


def run(stack: Stack, expect: str = "completed", **body: Any) -> dict:
    started = stack.api("POST", "/verification-runs", expect=202,
                        json={"hypothesis_max_examples": 5, **body})
    assert started["status"] == "queued"
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        current = stack.api("GET", f"/verification-runs/{started['id']}")
        if current["status"] in ("completed", "errored"):
            assert current["status"] == expect, current
            return current
        time.sleep(0.1)
    raise AssertionError("the verification run did not finish")


def results(stack: Stack, run_id: str, **params: Any) -> list[dict]:
    body = stack.api("GET", f"/verification-runs/{run_id}/results",
                     params={"limit": 500, **params})
    assert body["total"] == len(body["items"])
    return body["items"]


def received(stack: Stack, sandbox: str = "verification") -> dict:
    """What the test target actually received, read from the target."""
    return httpx.get(f"{stack.upstream}/__sandbox/{sandbox}/state").json()


def outcomes(items: list[dict]) -> dict[str, int]:
    found: dict[str, int] = {}
    for item in items:
        found[item["outcome"]] = found.get(item["outcome"], 0) + 1
    return found


# ============================================================================= target


def test_every_permission_is_disabled_until_granted_and_changes_are_audited(
    stack: Stack
) -> None:
    assert stack.api("GET", "/verification-target") == {
        "declared": False, "allow_replay_traffic": False, "allow_generated_traffic": False,
        "allow_state_changing_traffic": False}
    created = stack.api("PUT", "/verification-target", json={"base_url": stack.upstream})
    assert (created["allow_replay_traffic"], created["allow_generated_traffic"],
            created["allow_state_changing_traffic"]) == (False, False, False)
    set_target(stack, replay=True)
    set_target(stack, replay=True, state_changing=True)
    records = [item for item in stack.api("GET", "/activity")["items"]
               if item["action"] == "verification.target.update"]
    assert [item["metadata"]["permissions_changed"] for item in records] == [
        {"allow_state_changing_traffic": True}, {"allow_replay_traffic": True}, {}]
    assert records[0]["metadata"]["permissions"] == {
        "allow_replay_traffic": True, "allow_generated_traffic": False,
        "allow_state_changing_traffic": True}


def test_the_target_url_and_sandbox_headers_are_checked(stack: Stack) -> None:
    for url in ("http://169.254.169.254/latest", "file:///etc/passwd", "http://10.0.0.5:22/"):
        response = stack.admin.put(f"{base(stack.project_id)}/verification-target",
                                   json={"base_url": url})
        assert response.status_code == 400, url
    for name in ("Authorization", "Cookie", "Host", "bad header", "X_Under"):
        response = stack.admin.put(f"{base(stack.project_id)}/verification-target", json={
            "base_url": stack.upstream, "sandbox_headers": {name: "x"}})
        assert response.status_code == 400, name
    bad_reset = stack.admin.put(f"{base(stack.project_id)}/verification-target", json={
        "base_url": stack.upstream, "reset_request": {"path": "http://elsewhere/reset"}})
    assert bad_reset.status_code == 400
    assert stack.api("GET", "/verification-target")["declared"] is False


# ============================================================================= offline


def test_a_run_with_no_target_sends_nothing_and_reports_both_metrics(stack: Stack) -> None:
    before = {name: received(stack, name)["requests"] for name in ("default", "verification")}
    summary = run(stack)
    assert {name: received(stack, name)["requests"]
            for name in ("default", "verification")} == before

    items = results(stack, summary["id"])
    offline = [item for item in items if item["category"] == "replay_offline"]
    assert len(offline) == 20 and outcomes(offline) == {"passed": 20}
    assert all(item["traffic_source"] == "offline" and item["effect"] is None
               for item in offline)
    live = [item for item in items if item["traffic_source"] in ("recorded", "generated")]
    assert live and {item["detail"]["reason"] for item in live} == {"no_test_target"}
    assert outcomes(live) == {"skipped": len(live)}
    contract = [item for item in items if item["category"] == "contract"]
    assert outcomes(contract) == {"passed": 10}
    assert all(item["oracle"] == "legacy_contract" for item in contract)

    # ---- both metrics, every denominator, the five states, the lists ----------------
    compat, coverage = summary["behavioural_compatibility"], summary["evidence_coverage"]
    states = summary["behaviour_states"]
    assert compat["value"] == 1.0 and compat["behaviours_total"] == 27
    assert compat["checks_executed"] == 30
    assert compat["checks_planned_executable"] == 30 + len(live)
    assert compat["checks_unresolved"] == summary["check_totals"]["unresolved"]
    assert states["total"] == coverage["denominator"] == summary["provenance"][
        "inventory_size"] == 27
    assert (states["verified"]["total"] + states["failed"] + states["not_executed"]["total"]
            + states["unresolved"] + states["not_assessed"]) == 27
    # Verified here means: offline replay passed; the live checks did not run.
    assert states["verified"] == {"total": 8, "fully": 0, "partially": 8}
    assert states["failed"] == 0 and states["not_assessed"] == 1
    assert compat["behaviours_tested"] == 8
    assert compat["tested_share"] == pytest.approx(8 / 27)
    assert compat["low_tested_share"] is True
    assert coverage["numerator"] == 8 + states["not_executed"]["total"]
    assert summary["statement"] == "Tested behavioural compatibility. Not a guarantee of " \
                                   "equivalence."
    assert summary["formula_version"] == "3" and summary["weights"]["replay_offline"] == 0.30
    assert summary["incomplete"] is False and summary["target"] is None

    unresolved = {item["behaviour"]: item for item in summary["unresolved"]}
    assert "POST /v1/charges → 429" in unresolved
    assert unresolved["POST /v1/charges → 429"]["evidence_needed"] == "A recorded 429 response."
    assert "GET /v1/charges/{id}/events → 200" in unresolved
    assert "pagination termination: GET /v1/charges" in unresolved
    assert [item["reason"].split(":")[0] for item in summary["not_assessed"]] == [
        "unsupported_by_product"]
    partial = {item["behaviour"]: item for item in summary["partially_verified"]}
    create = partial["POST /v1/charges → 201"]
    assert create["checks_executed"] < create["checks_planned_executable"]
    assert {entry["reason"] for entry in create["not_run"]} == {"no_test_target"}

    # ---- disclosure is always present ----------------------------------------------------
    traffic = summary["state_changing_traffic"]
    assert traffic["enabled"] is False
    assert traffic["requests_sent"] == {
        "recorded": {"read_only": 0, "state_changing": 0, "unknown": 0},
        "generated": {"read_only": 0, "state_changing": 0, "unknown": 0}}
    assert [item["legacy"] for item in traffic["unknown_operations"]] == [
        "GET /v1/charges/{id}/events"]
    assert traffic["target_reset"] == {"declared": False, "performed": False, "outcome": None}

    # The inventory shows each behaviour's state in this run.
    listed = by_key(stack.api("GET", "/behaviours")["items"])
    assert listed["POST /v1/charges → 201"]["state"] == "verified"
    assert listed["POST /v1/charges → 201"]["partially_verified"] is True
    assert listed["POST /v1/charges → 429"]["state"] == "unresolved"
    project = stack.admin.get(base(stack.project_id)).json()
    steps = {step["key"]: step for step in project["workflow"]}
    assert steps["verification"]["complete"] is True


def test_replays_of_evidence_behind_a_mapping_are_flagged(stack: Stack) -> None:
    summary = run(stack, layers=["offline"])
    replays = results(stack, summary["id"], category="replay_offline")
    # Every demonstration fixture is evidence for a mapping it exercises.
    assert all(item["evidence_overlap"] is True for item in replays)
    compat = summary["behavioural_compatibility"]
    assert compat["value"] == 1.0 and compat["value_excluding_evidence_overlap"] is None
    held_out = results(stack, summary["id"], evidence_overlap=False)
    assert held_out and all(item["category"] != "replay_offline" for item in held_out)


def test_layers_can_be_deselected_and_the_plan_agrees_with_the_run(stack: Stack) -> None:
    set_target(stack, replay=True)
    plan = stack.api("GET", "/verification-plan")
    assert plan["permissions"] == {"allow_replay_traffic": True,
                                   "allow_generated_traffic": False,
                                   "allow_state_changing_traffic": False}
    summary = run(stack)
    stored = results(stack, summary["id"])
    assert len(stored) == plan["total"]
    for planned, actual in zip(plan["items"], stored, strict=True):
        assert (planned["name"], planned["traffic_source"], planned["effect"]) == (
            actual["name"], actual["traffic_source"], actual["effect"])
        if not planned["would_run"]:
            assert actual["outcome"] == planned["outcome_if_not_run"]
            assert actual["detail"]["reason"] == planned["reason"]
        else:
            assert actual["outcome"] in ("passed", "failed")
    only = run(stack, layers=["offline"])
    skipped = results(stack, only["id"], outcome="skipped")
    assert {item["detail"]["reason"] for item in skipped} == {"layer_not_requested"}
    assert {item["layer"] for item in skipped} == {"independent", "live"}


# ============================================================================= permissions

MATRIX = [(replay, generated, state_changing)
          for replay in (False, True) for generated in (False, True)
          for state_changing in (False, True)]


@pytest.mark.parametrize(("replay", "generated", "state_changing"), MATRIX)
def test_the_target_receives_exactly_what_the_matrix_allows(
    stack: Stack, replay: bool, generated: bool, state_changing: bool
) -> None:
    set_target(stack, replay=replay, generated=generated, state_changing=state_changing)
    untouched = received(stack, "default")
    summary = run(stack)
    target = received(stack)
    effects = target["side_effects"]
    wrote = effects["payments_created"] + effects["refunds_created"] + effects[
        "receipts_issued"]

    if not replay and not generated:
        # Including state-changing permission on its own: it sends nothing.
        assert target["requests"] == 0 and wrote == 0
    if not state_changing:
        # Nothing that is not declared read-only ever reaches the target.
        assert wrote == 0
    if (replay or generated) and state_changing:
        assert effects["payments_created"] > 0
    if replay:
        assert target["requests"] > 0
    if replay and state_changing:
        # One recorded refund and one recorded receipt; generated traffic may add refunds.
        assert effects["receipts_issued"] == 1
        assert effects["refunds_created"] == 1 if not generated else (
            effects["refunds_created"] >= 1)

    # The report discloses the same thing the target saw.
    traffic = summary["state_changing_traffic"]
    sent = traffic["requests_sent"]
    assert traffic["enabled"] is state_changing
    if not replay:
        assert sent["recorded"] == {"read_only": 0, "state_changing": 0, "unknown": 0}
    if not generated:
        assert sent["generated"] == {"read_only": 0, "state_changing": 0, "unknown": 0}
    if not state_changing:
        for source in ("recorded", "generated"):
            assert sent[source]["state_changing"] == 0 and sent[source]["unknown"] == 0
    assert (sent["recorded"]["read_only"] > 0) is replay
    assert (sent["generated"]["read_only"] > 0) is generated
    assert (sent["recorded"]["state_changing"] > 0) is (replay and state_changing)
    assert (sent["generated"]["state_changing"] > 0) is (generated and state_changing)
    total_sent = sum(sum(counts.values()) for counts in sent.values())
    # Some requests are refused by the runtime itself (no credential), so the
    # target may see fewer than were sent into the runtime, never more.
    assert target["requests"] <= total_sent
    # Verification traffic stays in its own sandbox.
    assert received(stack, "default") == untouched

    skips = {(item["traffic_source"], item["detail"]["reason"])
             for item in results(stack, summary["id"], outcome="skipped")}
    assert (("recorded", "replay_traffic_not_authorised") in skips) is (not replay)
    assert (("generated", "generated_traffic_not_authorised") in skips) is (not generated)
    assert (("recorded", "state_changing_traffic_not_authorised") in skips) is (
        replay and not state_changing)
    blocked = traffic["checks_blocked"]
    assert (blocked["state_changing"] > 0) is ((replay or generated) and not state_changing)


def test_a_get_with_a_side_effect_is_blocked_without_state_changing_permission(
    stack: Stack
) -> None:
    set_target(stack, replay=True)
    summary = run(stack)
    assert received(stack)["side_effects"]["receipts_issued"] == 0
    receipt = [item for item in results(stack, summary["id"], traffic_source="recorded")
               if "receipt" in item["name"]]
    assert receipt and all(item["effect"] == "state_changing" for item in receipt)
    assert {item["outcome"] for item in receipt} == {"skipped"}
    assert {item["detail"]["reason"] for item in receipt} == {
        "state_changing_traffic_not_authorised"}
    # The undeclared events operation is unknown: blocked the same way, reported as unknown.
    events = [item for item in results(stack, summary["id"], traffic_source="recorded")
              if "events" in item["name"]]
    assert {item["effect"] for item in events} == {"unknown"}
    assert {item["outcome"] for item in events} == {"skipped"}
    assert summary["state_changing_traffic"]["checks_blocked"]["unknown"] == len(events)
    # Read-only operations ran, and matched the recorded legacy responses.
    live = results(stack, summary["id"], traffic_source="recorded", effect="read_only")
    assert outcomes(live)["passed"] >= 6


def test_a_full_run_finds_the_one_real_incompatibility(stack: Stack) -> None:
    """With every permission granted the adapter is exercised end to end. The
    runtime's own answer to a request without credentials is not the body
    GravePay used to send, and verification says so."""
    set_target(stack, replay=True, generated=True, state_changing=True)
    summary = run(stack)
    failed = {item["name"]: item for item in results(stack, summary["id"], outcome="failed")}
    # Two checks, by two independent oracles, of the same behaviour.
    assert sorted(failed) == ["contract: retrieve charge - no credentials",
                              "live replay: retrieve charge - no credentials"]
    assert {item["behaviour"] for item in failed.values()} == {"GET /v1/charges/{id} → 401"}
    detail = failed["live replay: retrieve charge - no credentials"]["detail"]
    assert detail["status"] == {"expected": 401, "actual": 401}
    assert {entry["path"] for entry in detail["differences"]} == {"$.error", "$.revenant_error"}
    contract = failed["contract: retrieve charge - no credentials"]
    assert contract["oracle"] == "legacy_contract"
    assert any("required" in problem for problem in contract["detail"]["problems"])
    states = summary["behaviour_states"]
    assert states["failed"] == 1 and states["verified"]["total"] == 14
    assert states["not_executed"]["total"] == 0
    assert summary["behavioural_compatibility"]["value"] < 1.0
    assert summary["incomplete"] is False
    traffic = summary["state_changing_traffic"]
    assert traffic["enabled"] is True
    assert traffic["target_reset"] == {"declared": True, "performed": True, "outcome": "ok"}
    properties = results(stack, summary["id"], category="property")
    assert outcomes(properties).get("passed", 0) >= 8
    assert not [item for item in properties if item["outcome"] in ("failed", "error")]
    assert all(item["detail"]["examples"] >= 1 for item in properties)
    # A generated refund larger than what is left is refused by NovaPay, so its
    # invariant may find no response it applies to. That is reported, not passed.
    for item in properties:
        if item["outcome"] == "skipped":
            assert item["detail"]["applicable"] == 0
            assert item["detail"]["reason"].startswith("no generated example")
    # Neither credential appears in anything the run stored.
    blob = json.dumps([summary, results(stack, summary["id"])])
    assert LEGACY_KEY not in blob and NOVAPAY_TOKEN not in blob


def test_a_failed_reset_blocks_everything_that_is_not_read_only(stack: Stack) -> None:
    set_target(stack, replay=True, state_changing=True, reset="/__sandbox/no/such/reset")
    summary = run(stack)
    reset = summary["state_changing_traffic"]["target_reset"]
    assert reset["declared"] is True and reset["performed"] is True
    assert reset["outcome"].startswith("failed")
    effects = received(stack)["side_effects"]
    assert effects["payments_created"] == effects["refunds_created"] == 0
    recorded = results(stack, summary["id"], traffic_source="recorded")
    for item in recorded:
        if item["effect"] == "read_only":
            assert item["outcome"] in ("passed", "failed")
        else:
            assert (item["outcome"], item["detail"]["reason"]) == ("skipped",
                                                                   "target_reset_failed")


def test_permissions_are_taken_from_the_snapshot_at_run_start(stack: Stack) -> None:
    set_target(stack, replay=True)
    started = stack.api("POST", "/verification-runs", expect=202, json={})
    # Granted after the run started: this run must not use it.
    set_target(stack, replay=True, generated=True, state_changing=True)
    deadline = time.monotonic() + 120
    while stack.api("GET", f"/verification-runs/{started['id']}")["status"] != "completed":
        assert time.monotonic() < deadline
        time.sleep(0.1)
    summary = stack.api("GET", f"/verification-runs/{started['id']}")
    assert summary["target"]["allow_state_changing_traffic"] is False
    assert summary["state_changing_traffic"]["enabled"] is False
    effects = received(stack)["side_effects"]
    assert effects["payments_created"] == 0 and effects["receipts_issued"] == 0


def test_a_queued_run_executes_with_the_permissions_it_was_started_with(
    stack: Stack, database: Database
) -> None:
    """Deterministic: the run is created, the permissions are widened, and only then
    is it executed. It has no runtime to send through, so an authorised live check
    would be an error; a check the snapshot does not authorise is skipped."""
    set_target(stack, replay=True)
    with database.session() as session:
        project = session.get(Project, stack.project_id)
        assert project is not None
        queued = VerificationService(session, stack.settings).start(
            project, adapter_version=None, layers=list(LAYERS), max_examples=5, seed=0,
            actor="admin")
        session.flush()
        run_id = queued.id
    set_target(stack, replay=True, generated=True, state_changing=True)
    execute(database, stack.settings, run_id, None)

    summary = stack.api("GET", f"/verification-runs/{run_id}")
    assert summary["status"] == "completed"
    assert summary["target"]["allow_generated_traffic"] is False
    generated = results(stack, run_id, traffic_source="generated")
    assert generated and {item["outcome"] for item in generated} <= {"skipped", "unresolved"}
    assert {item["detail"]["reason"] for item in generated if item["outcome"] == "skipped"} == {
        "generated_traffic_not_authorised"}
    for item in results(stack, run_id, traffic_source="recorded"):
        if item["effect"] != "read_only":
            assert item["outcome"] == "skipped", item
            assert item["detail"]["reason"] == "state_changing_traffic_not_authorised"
    assert received(stack)["requests"] == 0


def test_an_inferred_invariant_is_not_used_until_it_is_approved(
    stack: Stack, database: Database
) -> None:
    def echo_checks() -> list[dict]:
        items = stack.api("GET", "/verification-plan")["items"]
        return [item for item in items if item["name"].startswith("echo ")]

    assert echo_checks()  # approved by the fixture, so planned
    with database.session() as session:
        for row in session.scalars(select(Invariant).where(Invariant.kind == "echo")):
            row.status = "proposed"
    assert echo_checks() == []
    with database.session() as session:
        for row in session.scalars(select(Invariant).where(Invariant.kind == "echo")):
            row.status = "rejected"
    assert echo_checks() == []


# ============================================================================= lifecycle


def test_verification_is_refused_on_a_stale_reconstruction(stack: Stack) -> None:
    files = {"file": ("extra.json", EXTRA_FIXTURE, "application/json")}
    assert stack.admin.post(f"{base(stack.project_id)}/evidence", files=files,
                            data={"side": "legacy"}).status_code == 201
    refused = stack.admin.post(f"{base(stack.project_id)}/verification-runs", json={})
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "stale_reconstruction"
    assert stack.admin.get(f"{base(stack.project_id)}/verification-plan").status_code == 409
    assert stack.api("GET", "/verification-runs")["total"] == 0


def snapshot(database: Database, run_id: str) -> str:
    with database.session() as session:
        rows = [
            session.execute(text("SELECT * FROM verification_runs WHERE id = :id"),
                            {"id": run_id}).all(),
            session.execute(text("SELECT * FROM test_results WHERE run_id = :id "
                                 "ORDER BY position"), {"id": run_id}).all(),
            session.execute(text("SELECT * FROM verification_behaviour_states "
                                 "WHERE run_id = :id ORDER BY behaviour_key"),
                            {"id": run_id}).all(),
        ]
    return json.dumps([[list(map(str, row)) for row in table] for table in rows])


def test_a_completed_run_is_never_changed(stack: Stack, database: Database) -> None:
    summary = run(stack)
    before = snapshot(database, summary["id"])
    for method in ("PUT", "PATCH", "DELETE"):
        response = stack.admin.request(
            method, f"{base(stack.project_id)}/verification-runs/{summary['id']}", json={})
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "immutable"

    # Evidence changes, a new reconstruction, a scope change, a new adapter, a new run.
    files = {"file": ("extra.json", EXTRA_FIXTURE, "application/json")}
    stack.admin.post(f"{base(stack.project_id)}/evidence", files=files, data={"side": "legacy"})
    stack.api("POST", "/reconstructions", expect=201)
    behaviour = stack.api("GET", "/behaviours")["items"][0]
    stack.api("PATCH", f"/behaviours/{behaviour['id']}",
              json={"scope": "out_of_scope", "note": "Not ours."})
    assert snapshot(database, summary["id"]) == before

    again = stack.api("GET", f"/verification-runs/{summary['id']}")
    assert again["provenance"]["evidence_changed_since_run"] is True      # computed at read
    assert summary["provenance"]["evidence_changed_since_run"] is False
    for key in again:
        if key != "provenance":
            assert again[key] == summary[key], key
    listed = stack.api("GET", "/verification-runs")["items"][0]
    assert listed["evidence_changed_since_run"] is True
    assert listed["behavioural_compatibility"] == summary["behavioural_compatibility"]
    # Verification did not alter the evidence it judged against.
    with database.session() as session:
        assert session.execute(text("SELECT count(*) FROM fixtures")).scalar() == 21


def test_an_out_of_scope_behaviour_stays_in_the_inventory_as_not_assessed(
    stack: Stack
) -> None:
    first = run(stack, layers=["offline", "independent"])
    behaviours = by_key(stack.api("GET", "/behaviours")["items"])
    target = behaviours["POST /v1/charges → 201"]
    stack.api("PATCH", f"/behaviours/{target['id']}",
              json={"scope": "out_of_scope", "note": "Covered by another team."})
    second = run(stack, layers=["offline", "independent"])
    assert second["behaviour_states"]["total"] == first["behaviour_states"]["total"] == 27
    assert second["behaviour_states"]["not_assessed"] == first["behaviour_states"][
        "not_assessed"] + 1
    reasons = {item["behaviour"]: item["reason"] for item in second["not_assessed"]}
    assert reasons["POST /v1/charges → 201"] == "out_of_scope: Covered by another team."
    # It lowers coverage and the tested share; it cannot raise compatibility.
    assert second["evidence_coverage"]["value"] < first["evidence_coverage"]["value"]
    assert second["evidence_coverage"]["denominator"] == 27
    assert not [item for item in results(stack, second["id"])
                if item["behaviour"] == "POST /v1/charges → 201"]


def test_an_accepted_gap_is_still_unresolved(stack: Stack) -> None:
    gap = next(item for item in stack.api("GET", "/gaps", params={"limit": 200})["items"]
               if item["key"] == "status_code:POST /v1/charges:429:no_example")
    stack.api("PATCH", f"/gaps/{gap['id']}",
              json={"resolution": "accepted_risk", "note": "Rate limits are rare."})
    summary = run(stack, layers=["offline"])
    assert "POST /v1/charges → 429" in [item["behaviour"] for item in summary["unresolved"]]


def test_a_run_interrupted_by_a_restart_is_marked_errored(
    migrated_url: str, project_id: str, database: Database
) -> None:
    simulator = load_simulator()
    with serve(simulator.app) as upstream:
        settings = runtime_settings(migrated_url, upstream)
        with serve(create_app(settings, supervised=False).state.dispatcher) as backend, \
                httpx.Client(base_url=backend, headers=ADMIN, timeout=120) as admin:
            prepare(admin, project_id, upstream, start=False)
            done = admin.post(f"{base(project_id)}/verification-runs",
                              json={"layers": ["offline"]}).json()
            deadline = time.monotonic() + 60
            while admin.get(f"{base(project_id)}/verification-runs/{done['id']}").json()[
                    "status"] != "completed":
                assert time.monotonic() < deadline
                time.sleep(0.1)
        with database.session() as session:
            # As if the process had stopped in the middle of a second run.
            finished = session.get(VerificationRun, done["id"])
            assert finished is not None
            session.add(VerificationRun(
                id="interrupted-run", project_id=finished.project_id, sequence=2,
                adapter_version_id=finished.adapter_version_id,
                reconstruction_id=finished.reconstruction_id, status="running",
                layers=finished.layers, config=finished.config, target=finished.target,
                evidence_version=finished.evidence_version,
                evidence_fingerprint=finished.evidence_fingerprint,
                inventory_size=finished.inventory_size,
                inventory_fingerprint=finished.inventory_fingerprint,
                oracle_fingerprint=finished.oracle_fingerprint,
                formula_version=finished.formula_version, weights=finished.weights,
                created_by="admin"))
        with serve(create_app(settings, supervised=False).state.dispatcher) as backend:
            found = httpx.get(f"{backend}{base(project_id)}/verification-runs/interrupted-run",
                              headers=ADMIN).json()
            assert (found["status"], found["error"]) == ("errored", "interrupted")
            assert "behavioural_compatibility" not in found
            kept = httpx.get(f"{backend}{base(project_id)}/verification-runs/{done['id']}",
                             headers=ADMIN).json()
            assert kept["status"] == "completed"


def test_verification_routes_require_the_admin_token_and_stay_in_their_project(
    stack: Stack
) -> None:
    summary = run(stack, layers=["offline"])
    paths = [("GET", "/verification-target"), ("PUT", "/verification-target"),
             ("GET", "/verification-plan"), ("POST", "/verification-runs"),
             ("GET", "/verification-runs"), ("GET", f"/verification-runs/{summary['id']}"),
             ("GET", f"/verification-runs/{summary['id']}/results"),
             ("DELETE", f"/verification-runs/{summary['id']}")]
    for method, path in paths:
        for headers in ({}, {"X-API-Key": LEGACY_KEY}):
            response = httpx.request(method, f"{stack.backend}{base(stack.project_id)}{path}",
                                     headers=headers, json={})
            assert response.status_code == 401, path
    other = stack.admin.post("/api/v1/projects", json={
        "name": "Other", "legacy_name": "A", "replacement_name": "B"}).json()["id"]
    for path in (f"/verification-runs/{summary['id']}",
                 f"/verification-runs/{summary['id']}/results"):
        assert stack.admin.get(f"{base(other)}{path}").status_code == 404
    assert stack.admin.get(f"{base(other)}/verification-runs").json()["total"] == 0
