"""The pure parts of verification: the permission matrix, classification,
scoring and the oracles (requirements 8.2, 8.3, 8.6, 8.12, 8.15 to 8.23,
8.27 to 8.36)."""

from __future__ import annotations

import ast
import itertools
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant.reconstruction.effects import effective_effect
from revenant.verification import WEIGHTS
from revenant.verification.oracles import diff, invariants, schema
from revenant.verification.permissions import (
    Permissions,
    refusal,
    route_effect,
    sequence_effect,
)
from revenant.verification.scoring import (
    BehaviourInfo,
    Check,
    behaviour_state,
    compatibility,
    summarise,
)

ORACLES = Path(__file__).resolve().parents[2] / "revenant" / "verification" / "oracles"
PROFILE = settings(max_examples=200, deadline=None, derandomize=True)

# ============================================================================= permissions


def test_every_permission_is_off_by_default() -> None:
    default = Permissions()
    assert (default.target, default.allow_replay_traffic, default.allow_generated_traffic,
            default.allow_state_changing_traffic) == (False, False, False, False)
    assert Permissions.from_snapshot(None) == default
    declared = Permissions.from_snapshot({"base_url": "https://sandbox.example"})
    assert declared == Permissions(target=True)


@pytest.mark.parametrize(("replay", "generated", "state_changing"),
                         list(itertools.product([False, True], repeat=3)))
def test_the_permission_matrix_exhaustively(replay: bool, generated: bool,
                                            state_changing: bool) -> None:
    permissions = Permissions(True, replay, generated, state_changing)
    for source, effect in itertools.product(("recorded", "generated"),
                                            ("read_only", "state_changing", "unknown")):
        source_allowed = replay if source == "recorded" else generated
        allowed = source_allowed and (effect == "read_only" or state_changing)
        reason = refusal(source, effect, permissions)
        assert (reason is None) is allowed, (source, effect, permissions)
        if not source_allowed:
            assert reason == ("replay_traffic_not_authorised" if source == "recorded"
                              else "generated_traffic_not_authorised")
        elif not allowed:
            assert reason == "state_changing_traffic_not_authorised"
    # Offline replay sends nothing and needs nothing.
    for effect in ("read_only", "state_changing", "unknown"):
        assert refusal("offline", effect, permissions) is None


def test_state_changing_permission_alone_sends_nothing() -> None:
    only = Permissions(True, False, False, True)
    assert all(refusal(source, effect, only) is not None
               for source in ("recorded", "generated")
               for effect in ("read_only", "state_changing", "unknown"))


def test_no_target_and_unrecognised_inputs_send_nothing() -> None:
    everything = Permissions(False, True, True, True)
    assert refusal("recorded", "read_only", everything) == "no_test_target"
    assert refusal("generated", "read_only", everything) == "no_test_target"
    allowed = Permissions(True, True, True, True)
    for source, effect in (("live", "read_only"), ("recorded", "harmless"), ("", ""),
                           ("recorded", "READ_ONLY")):
        assert refusal(source, effect, allowed) == "blocked_unauthorised_request"


@PROFILE
@given(source=st.sampled_from(["recorded", "generated"]), target=st.booleans(),
       replay=st.booleans(), generated=st.booleans(), state_changing=st.booleans())
def test_unknown_is_treated_exactly_as_state_changing(
    source: str, target: bool, replay: bool, generated: bool, state_changing: bool
) -> None:
    permissions = Permissions(target, replay, generated, state_changing)
    assert refusal(source, "unknown", permissions) == refusal(
        source, "state_changing", permissions)
    # And nothing that is not read-only is ever sent without the modifier.
    if not state_changing:
        assert refusal(source, "unknown", permissions) is not None


METHODS = ["GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE", "PURGE"]


@pytest.mark.parametrize(("legacy", "replacement"), list(itertools.product(METHODS, METHODS)))
def test_classification_truth_table(legacy: str, replacement: str) -> None:
    safe = {"GET", "HEAD", "OPTIONS"}
    for declared in ("read_only", "state_changing", "unknown", None):
        result = effective_effect(legacy, replacement, declared)
        if legacy not in safe or replacement not in safe:
            assert result == "state_changing"        # the method is a floor
        elif declared == "state_changing":
            assert result == "state_changing"
        elif declared == "read_only":
            assert result == "read_only"
        else:
            assert result == "unknown"               # a safe method alone proves nothing


class _Route:
    def __init__(self, legacy: str, replacement: str, effect: str) -> None:
        self.match = type("M", (), {"method": legacy})()
        self.upstream = type("U", (), {"method": replacement})()
        self.effect = effect


def test_route_and_sequence_classification() -> None:
    assert route_effect(None) == "unknown"                       # a fixture matching no route
    assert route_effect(_Route("GET", "GET", "read_only")) == "read_only"
    assert route_effect(_Route("GET", "GET", "unknown")) == "unknown"
    assert route_effect(_Route("GET", "GET", "state_changing")) == "state_changing"
    # A hand-built document that declares read-only on a POST is still state-changing.
    assert route_effect(_Route("POST", "POST", "read_only")) == "state_changing"
    assert route_effect(_Route("GET", "DELETE", "read_only")) == "state_changing"

    assert sequence_effect(["read_only", "read_only"]) == "read_only"
    assert sequence_effect(["read_only", "state_changing", "read_only"]) == "state_changing"
    assert sequence_effect(["read_only", "unknown"]) == "unknown"
    assert sequence_effect(["unknown", "state_changing"]) == "state_changing"
    assert sequence_effect([]) == "unknown"
    # One step that is not read-only blocks the whole sequence, reads included.
    replay_only = Permissions(True, True, False, False)
    assert refusal("recorded", sequence_effect(["read_only", "state_changing"]),
                   replay_only) == "state_changing_traffic_not_authorised"
    assert refusal("recorded", sequence_effect(["read_only", "read_only"]), replay_only) is None


# ============================================================================= scoring


def info(key: str, group: str = "GET /a", **extra: Any) -> BehaviourInfo:
    return BehaviourInfo(key, group, **extra)


def check(key: str, category: str, outcome: str, group: str = "GET /a",
          overlap: bool = False) -> Check:
    return Check(key, group, category, outcome, overlap, name=f"{category} {outcome}",
                 reason="generated_traffic_not_authorised" if outcome == "skipped" else "")


def worked_example() -> tuple[list[BehaviourInfo], list[Check]]:
    """docs/architecture.md section 6.9: N = 20, all checks in one endpoint group."""
    behaviours = [info(f"b{n}") for n in range(18)]
    behaviours += [info("b18", unsupported_reason="unsupported_by_product: non-JSON body"),
                   info("b19", scope="out_of_scope", scope_note="handled elsewhere")]
    fully = ["replay_offline"] * 2 + ["integration"] * 4 + ["contract"] * 5
    checks = [check(f"b{n}", category, "passed") for n, category in enumerate(fully)]
    # b11: partially verified (its replay check passed, its property check was skipped)
    checks += [check("b11", "replay_offline", "passed"), check("b11", "property", "skipped")]
    checks.append(check("b12", "replay_offline", "failed"))                # failed
    checks += [check("b13", "property", "skipped"), check("b14", "property", "skipped")]
    checks += [check("b15", "replay_offline", "unresolved"),
               check("b16", "replay_offline", "unresolved")]               # b17 has no check
    return behaviours, checks


def test_the_worked_example_reproduces_exactly() -> None:
    behaviours, checks = worked_example()
    summary = summarise(behaviours, checks, WEIGHTS)
    assert summary["check_totals"] == {"passed": 12, "failed": 1, "skipped": 3, "error": 0,
                                       "unresolved": 2}
    assert summary["by_category"]["replay_offline"]["passed"] == 3
    assert summary["by_category"]["integration"]["passed"] == 4
    assert summary["by_category"]["contract"]["passed"] == 5
    assert summary["behaviour_states"] == {
        "verified": {"total": 12, "fully": 11, "partially": 1}, "failed": 1,
        "not_executed": {"total": 2, "skipped": 2, "error": 0},
        "unresolved": 3, "not_assessed": 2, "total": 20}
    compat = summary["behavioural_compatibility"]
    assert round(compat["value"], 3) == 0.906
    assert (compat["behaviours_tested"], compat["behaviours_total"]) == (13, 20)
    assert compat["tested_share"] == 0.65 and compat["low_tested_share"] is False
    assert (compat["checks_executed"], compat["checks_planned_executable"],
            compat["checks_unresolved"]) == (13, 16, 2)
    assert summary["evidence_coverage"] == {"value": 0.75, "numerator": 15, "denominator": 20}
    assert summary["incomplete"] is False
    assert summary["partially_verified"] == [{
        "behaviour": "b11", "checks_executed": 1, "checks_planned_executable": 2,
        "not_run": [{"check": "property skipped", "outcome": "skipped",
                     "reason": "generated_traffic_not_authorised"}]}]
    assert len(summary["unresolved"]) == 3 and len(summary["not_assessed"]) == 2


def test_the_worked_formula() -> None:
    """Offline 3 passed and 1 failed, integration 4 passed, contract 5 passed."""
    def many(category: str, outcome: str, count: int) -> list[Check]:
        return [check("x", category, outcome)] * count

    checks = (many("replay_offline", "passed", 3) + many("replay_offline", "failed", 1)
              + many("integration", "passed", 4) + many("contract", "passed", 5)
              + many("property", "skipped", 3) + many("contract", "unresolved", 2))
    value = compatibility(checks, WEIGHTS)
    assert value is not None and round(value, 3) == 0.906
    assert value == pytest.approx((0.30 * 0.75 + 0.30 + 0.20) / 0.80)


def test_state_rules() -> None:
    def state(*outcomes: str, **extra: Any) -> Any:
        checks = [check("b", "contract", outcome) for outcome in outcomes]
        return behaviour_state(info("b", **extra), checks)

    assert state("passed", "passed").state == "verified" and not state("passed").partial
    # A failure is never masked by passes.
    assert state("passed", "passed", "failed", "passed").state == "failed"
    partial = state("passed", "skipped", "error")
    assert (partial.state, partial.partial, len(partial.not_run)) == ("verified", True, 2)
    assert (partial.checks_executed, partial.checks_planned_executable) == (1, 3)
    skipped, errored = state("skipped", "skipped"), state("skipped", "error")
    assert (skipped.state, skipped.reason) == ("not_executed", "skipped")
    assert (errored.state, errored.reason) == ("not_executed", "error")
    assert state().state == "unresolved" and state("unresolved", "unresolved").state == "unresolved"
    # An unresolved check beside a skipped one: evidence exists for one of them.
    assert state("unresolved", "skipped").state == "not_executed"
    assert state("unresolved", "passed").state == "verified"
    unsupported = state("passed", unsupported_reason="unsupported_by_product: non-JSON body")
    assert (unsupported.state, unsupported.reason) == (
        "not_assessed", "unsupported_by_product: non-JSON body")
    out = state("passed", scope="out_of_scope", scope_note="not ours")
    assert (out.state, out.reason) == ("not_assessed", "out_of_scope: not ours")


def test_undefined_metrics_are_none_never_zero_or_one() -> None:
    empty = summarise([], [], WEIGHTS)
    assert empty["behavioural_compatibility"]["value"] is None
    assert empty["behavioural_compatibility"]["tested_share"] is None
    assert empty["evidence_coverage"]["value"] is None
    nothing_ran = summarise([info("a"), info("b")], [check("a", "property", "skipped"),
                                                    check("b", "contract", "unresolved")], WEIGHTS)
    assert nothing_ran["behavioural_compatibility"]["value"] is None
    assert nothing_ran["behavioural_compatibility"]["value_excluding_evidence_overlap"] is None
    assert nothing_ran["evidence_coverage"]["value"] == 0.5
    assert nothing_ran["behavioural_compatibility"]["low_tested_share"] is True


def test_groups_categories_overlap_and_incomplete() -> None:
    # A category with a thousand checks does not outweigh another beyond its weight.
    checks = [check("a", "contract", "passed")] * 1000 + [check("a", "replay_offline", "failed")]
    assert compatibility(checks, WEIGHTS) == pytest.approx(0.20 / 0.50)
    # Groups are averaged, so one endpoint with many checks does not dominate.
    two = ([check("a", "contract", "passed", "GET /a")] * 50
           + [check("b", "contract", "failed", "GET /b")])
    assert compatibility(two, WEIGHTS) == 0.5
    # Project-level checks form one group that counts like an endpoint.
    project = two + [check("p", "contract", "passed", "project")]
    assert compatibility(project, WEIGHTS) == pytest.approx(2 / 3)
    summary = summarise([info("a", "GET /a"), info("b", "GET /b"), info("p", "project"),
                         info("q", "project")], project, WEIGHTS)
    groups = {item["endpoint"] or "project": item for item in summary["by_group"]}
    assert groups["project"]["group"] == "project" and groups["project"]["behaviours"] == 2
    assert groups["project"]["behavioural_compatibility"] == 1.0
    assert summary["behaviour_states"]["total"] == 4
    # A project-level group with nothing executed is left out of the mean, not counted as zero.
    idle = two + [check("p", "contract", "skipped", "project")]
    assert compatibility(idle, WEIGHTS) == 0.5
    # The overlap-excluded figure uses only checks without overlap.
    mixed = [check("a", "replay_offline", "passed", overlap=True),
             check("a", "replay_offline", "failed", overlap=False)]
    result = summarise([info("a")], mixed, WEIGHTS)["behavioural_compatibility"]
    assert (result["value"], result["value_excluding_evidence_overlap"]) == (0.5, 0.0)
    assert summarise([info("a")], [check("a", "integration", "error")], WEIGHTS)[
        "incomplete"] is True


outcomes = st.sampled_from(["passed", "failed", "skipped", "error", "unresolved"])
categories = st.sampled_from(list(WEIGHTS))
runs = st.lists(st.tuples(
    st.sampled_from(["GET /a", "GET /b", "project"]),
    st.sampled_from(["in", "out", "unsupported"]),
    st.lists(st.tuples(categories, outcomes, st.booleans()), max_size=5)), max_size=12)


def build(run: list[Any]) -> tuple[list[BehaviourInfo], list[Check]]:
    behaviours, checks = [], []
    for index, (group, kind, items) in enumerate(run):
        key = f"b{index}"
        behaviours.append(BehaviourInfo(
            key, group, scope="out_of_scope" if kind == "out" else "in_scope", scope_note="n",
            unsupported_reason="unsupported_by_product: x" if kind == "unsupported" else None))
        checks += [Check(key, group, category, outcome, overlap)
                   for category, outcome, overlap in items]
    return behaviours, checks


@PROFILE
@given(run=runs)
def test_states_always_sum_to_the_inventory_and_metrics_stay_in_range(run: list[Any]) -> None:
    behaviours, checks = build(run)
    summary = summarise(behaviours, checks, WEIGHTS)
    counts = summary["behaviour_states"]
    assert (counts["verified"]["total"] + counts["failed"] + counts["not_executed"]["total"]
            + counts["unresolved"] + counts["not_assessed"]) == len(behaviours) == counts["total"]
    assert counts["verified"]["fully"] + counts["verified"]["partially"] == counts["verified"][
        "total"]
    assert counts["not_executed"]["skipped"] + counts["not_executed"]["error"] == counts[
        "not_executed"]["total"]
    compat, coverage = summary["behavioural_compatibility"], summary["evidence_coverage"]
    assert compat["behaviours_total"] == coverage["denominator"] == len(behaviours)
    totals = summary["check_totals"]
    assert compat["checks_executed"] == totals["passed"] + totals["failed"]
    assert compat["checks_planned_executable"] == compat["checks_executed"] + totals[
        "skipped"] + totals["error"]
    for value in (compat["value"], compat["value_excluding_evidence_overlap"],
                  compat["tested_share"], coverage["value"]):
        assert value is None or 0.0 <= value <= 1.0
    assert (compat["value"] is None) == (compat["checks_executed"] == 0)
    assert (coverage["value"] is None) == (not behaviours)
    assert summary["incomplete"] == (totals["error"] > 0)


@PROFILE
@given(run=runs, extra=st.integers(1, 5), kind=st.sampled_from(["unresolved", "out"]))
def test_unknown_behaviour_never_raises_a_metric(run: list[Any], extra: int, kind: str) -> None:
    behaviours, checks = build(run)
    before = summarise(behaviours, checks, WEIGHTS)
    added = [BehaviourInfo(f"new{n}", "GET /a", scope="out_of_scope" if kind == "out"
                           else "in_scope", scope_note="n") for n in range(extra)]
    after = summarise(behaviours + added, checks, WEIGHTS)
    assert after["behavioural_compatibility"]["value"] == before["behavioural_compatibility"][
        "value"]                                  # it cannot raise (or change) compatibility
    for name in ("evidence_coverage",):
        old, new = before[name]["value"], after[name]["value"]
        assert new is not None and (old is None or new <= old)
        if old:
            assert new < old                      # and strictly lowers coverage
    old_share = before["behavioural_compatibility"]["tested_share"]
    new_share = after["behavioural_compatibility"]["tested_share"]
    assert old_share is None or new_share <= old_share


@PROFILE
@given(run=runs)
def test_a_failed_check_never_raises_compatibility_or_lowers_coverage(run: list[Any]) -> None:
    behaviours, checks = build(run)
    if not behaviours:
        return
    before = summarise(behaviours, checks, WEIGHTS)
    target = behaviours[0]
    after = summarise(behaviours, [*checks, Check(target.key, target.group, "contract",
                                                  "failed")], WEIGHTS)
    old, new = (item["behavioural_compatibility"]["value"] for item in (before, after))
    assert new is not None and (old is None or new <= old + 1e-12)
    assert after["evidence_coverage"]["value"] >= before["evidence_coverage"]["value"]


def test_coverage_does_not_depend_on_whether_checks_passed() -> None:
    behaviours = [info("a"), info("b"), info("c")]
    failing = summarise(behaviours, [check("a", "contract", "failed")], WEIGHTS)
    passing = summarise(behaviours, [check("a", "contract", "passed")], WEIGHTS)
    assert failing["evidence_coverage"] == passing["evidence_coverage"]
    assert failing["behavioural_compatibility"]["value"] == 0.0
    assert passing["behavioural_compatibility"]["value"] == 1.0


# ============================================================================= oracles


def test_oracles_import_neither_the_engine_nor_the_adapter() -> None:
    """The judge is independent of what it judges (requirement 8.12)."""
    files = sorted(ORACLES.glob("*.py"))
    assert len(files) >= 4
    for path in files:
        tree = ast.parse(path.read_text("utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            for name in names:
                assert not name.startswith(("revenant.transform", "revenant.adapter")), (
                    f"{path.name} imports {name}")
                # Oracles depend on nothing else in the product either.
                assert not name.startswith("revenant.") or name.startswith(
                    "revenant.verification.oracles"), f"{path.name} imports {name}"
        source = path.read_text("utf-8")
        assert "AdapterDocument" not in source and "transform_re" not in source


CHARGE = {"type": "object", "required": ["id", "amount", "status"], "properties": {
    "id": {"type": "string"}, "amount": {"type": "integer"},
    "status": {"type": "string", "enum": ["succeeded", "failed", "pending"]},
    "note": {"type": "string", "nullable": True}}}


def test_schema_violations_name_the_place_and_the_rule() -> None:
    assert schema.violations({"id": "P-1", "amount": 5, "status": "pending"}, CHARGE) == []
    assert schema.violations({"id": "P-1", "amount": 5, "status": "pending", "note": None,
                              "extra": 1}, CHARGE) == []
    found = schema.violations({"id": 7, "amount": "5", "status": "COMPLETED"}, CHARGE)
    assert [item.split(":")[0] for item in found] == ["$.amount", "$.id", "$.status"]
    assert "type" in found[0] and "enum" in found[2]
    assert schema.violations({"amount": 5, "status": "pending"}, CHARGE)[0].startswith(
        "$: required")
    listed = {"type": "object", "properties": {"data": {"type": "array", "items": CHARGE}}}
    assert schema.violations({"data": [{"id": "a", "amount": 1, "status": "pending"},
                                       {"id": "b", "amount": 1.5, "status": "pending"}]},
                             listed)[0].startswith("$.data[1].amount: type")
    assert schema.usable(CHARGE) and not schema.usable({}) and not schema.usable(None)
    assert not schema.usable({"x-unresolved-ref": "other.yaml#/X"})
    assert "not valid" in schema.violations({}, {"type": "no-such-type"})[0]


def test_comparison_reports_every_kind_of_difference() -> None:
    recorded = {"id": "P-1", "amount": 500, "status": "succeeded", "tags": ["a", "b"],
                "nested": {"flag": True, "n": 1}}
    assert diff.compare(recorded, dict(recorded)).equal
    same = diff.compare(recorded, {**recorded, "amount": 500.0})
    assert same.equal and same.compared == 7
    actual = {"id": "P-1", "amount": "500", "status": "pending", "tags": ["a"],
              "nested": {"flag": 1}, "extra": None}
    result = diff.compare(recorded, actual)
    kinds = {item["path"]: item["kind"] for item in result.differences}
    assert kinds == {"$.amount": "type", "$.status": "value", "$.tags": "length",
                     "$.nested.flag": "type", "$.nested.n": "missing", "$.extra": "unexpected"}
    assert not result.equal


def test_only_declared_normalisation_is_applied_and_it_is_counted() -> None:
    recorded = {"id": "P-2001", "created": "2025-03-14T09:21:07Z", "amount": 500,
                "items": [{"id": "a", "n": 1}, {"id": "b", "n": 2}]}
    actual = {"id": "P-9", "created": "2030-01-01T00:00:00Z", "amount": 500,
              "items": [{"id": "x", "n": 1}, {"id": "y", "n": 2}]}
    assert not diff.compare(recorded, actual).equal
    normalised = diff.compare(recorded, actual, ["$.id", "$.created", "$.items[].id"])
    assert normalised.equal and (normalised.compared, normalised.ignored) == (3, 4)
    one = diff.compare(recorded, actual, ["$.id", "$.created", "$.items[0].id"])
    assert [item["path"] for item in one.differences] == ["$.items[1].id"]
    # Normalising everything leaves nothing to compare: the caller must not call that a pass.
    erased = diff.compare({"id": "a"}, {"id": "b"}, ["$.id"])
    assert erased.equal and erased.compared == 0 and erased.ignored == 1
    whole = diff.compare(recorded, {"other": 1}, ["$"])
    assert whole.compared == 0 and whole.ignored == 7
    # An undeclared path with the same leaf name is still compared.
    assert not diff.compare({"a": {"id": 1}}, {"a": {"id": 2}}, ["$.id"]).equal


def test_invariant_oracles() -> None:
    definition = {"request": "body:$.customer", "response": "$.customer", "statuses": [201]}
    request = {"body": {"customer": "C1", "amount": 5}, "query": {"page": "2"},
               "path": {"id": "P-7"}}
    assert invariants.echo(definition, request, 201, {"customer": "C1"}) == []
    assert invariants.echo(definition, request, 201, {"customer": "C2"}) == [
        "$.customer does not echo body:$.customer"]
    assert "missing" in (invariants.echo(definition, request, 201, {}) or [""])[0]
    assert invariants.echo(definition, request, 400, {"customer": "C2"}) is None   # not applicable
    assert invariants.echo(definition, {"body": {}}, 201, {"customer": "C2"}) is None
    path = {"request": "path:$.id", "response": "$.id", "statuses": [200]}
    assert invariants.echo(path, request, 200, {"id": "P-7"}) == []
    page = {"request": "query:$.page", "response": "$.page", "statuses": [200]}
    assert invariants.echo(page, request, 200, {"page": 2}) == []      # "2" echoes as 2
    assert invariants.echo(page, request, 200, {"page": 3}) != []
    typed = {"request": "body:$.amount", "response": "$.amount", "statuses": [201]}
    # A body value keeps its type: "5" does not echo 5.
    assert invariants.echo(typed, request, 201, {"amount": "5"}) != []

    paging = {"items": "$.data"}
    good = {1: (2, {"data": [{"id": 1}, {"id": 2}]}), 2: (2, {"data": [{"id": 3}]})}
    assert invariants.pagination(paging, good) == []
    assert invariants.pagination(paging, {1: (2, {"data": [{"id": 1}, {"id": 2}, {"id": 3}]})}) == [
        "page 1 holds 3 records; the limit was 2"]
    repeated = {1: (2, {"data": [{"id": 1}, {"id": 2}]}), 2: (2, {"data": [{"id": 2}]})}
    assert invariants.pagination(paging, repeated) == [
        "a record appears on page 1 and on page 2"]
    assert "not a list" in invariants.pagination(paging, {1: (2, {"data": None})})[0]

    rule = {"status": 400, "expect": {"$.error.code": "invalid_currency"}}
    recorded = {"error": {"code": "invalid_currency", "message": "x"}}
    assert invariants.error(rule, 400, recorded) == []
    assert len(invariants.error(rule, 422, {"error": {"code": "CURRENCY_NOT_SUPPORTED"}})) == 2
    assert invariants.error(rule, 400, {}) == ["$.error.code is missing"]
    assert invariants.lookup({"a": [{"b": 1}]}, "$.a[0].b") == 1
    assert invariants.lookup({"a": []}, "$.a[0].b") is invariants.MISSING
