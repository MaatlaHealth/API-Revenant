"""What the runner and the planner do when the evidence does not settle a result:
nothing is passed by default (requirements 8.10, 8.13, 8.14)."""

from __future__ import annotations

from typing import Any

from revenant.verification.permissions import Permissions
from revenant.verification.planner import (
    EndpointData,
    FixtureData,
    PlannedCheck,
    RunInput,
    plan,
    response_key,
)
from revenant.verification.runner import Runner, _judge
from tests.unit.test_verification_dispatch import document

REF = "GET /v1/read/{id}"
SCHEMA = {"type": "object", "required": ["id"], "properties": {"id": {"type": "string"}}}


def fixture(name: str = "read one", path: str = "/v1/read/7",
            recording: dict[str, Any] | None = None) -> FixtureData:
    return FixtureData(
        id=f"f-{name}", name=name, endpoint_ref=REF,
        request={"method": "GET", "path": path, "query": {}, "headers": {}},
        response={"status": 200, "body": {"id": "7"}}, variable_fields=[],
        recording=recording, ref={"fixture_id": f"f-{name}"})


def run_input(fixtures: list[FixtureData], request_schema: Any = None) -> RunInput:
    endpoint = EndpointData(
        id="e1", ref=REF, method="GET", path="/v1/read/{id}", request_schema=None,
        response_schemas={"200": SCHEMA}, established_statuses={"200", "404"},
        replacement_request_schema=request_schema, requires_auth=False)
    behaviour = {"key": response_key(REF, 200), "id": "b1", "scope": "in_scope",
                 "unsupported_reason": None, "endpoint_ref": REF, "endpoint_id": "e1"}
    return RunInput(document=document(), behaviours=[behaviour], fixtures=fixtures,
                    endpoints={REF: endpoint}, invariants=[], overlap_fixture_ids=set(),
                    layers=["offline", "independent"],
                    permissions=Permissions(False, False, False, False))


def check(kind: str, item: FixtureData) -> PlannedCheck:
    return PlannedCheck("b", "b1", REF, "e1", "offline", "replay_offline", kind, "fixture",
                        kind, source="offline", data={"fixture": item.id})


def test_a_response_with_the_wrong_status_fails_even_when_the_body_matches() -> None:
    expected = {"status": 200, "body": {"id": "7"}}
    assert _judge(expected, 200, {"id": "7"}, [])[0] == "passed"
    outcome, detail, _ = _judge(expected, 201, {"id": "7"}, [])
    assert outcome == "failed"
    assert detail["status"] == {"expected": 200, "actual": 201}
    assert detail["differences"] == []


def test_a_comparison_that_normalisation_empties_is_unresolved_not_passed() -> None:
    expected = {"status": 200, "body": {"id": "7"}}
    outcome, detail, ignored = _judge(expected, 200, {"id": "something else"}, ["$.id"])
    assert outcome == "unresolved"
    assert detail["fields_compared"] == 0 and ignored == 1
    assert detail["reason"] == "declared normalisation leaves no field to compare"
    # A response that never had a body has nothing to compare and is judged on status.
    assert _judge({"status": 204, "body": None}, 204, None, [])[0] == "passed"


def test_a_status_the_evidence_does_not_establish_fails_the_contract_check() -> None:
    item = fixture()
    runner = Runner(run_input([item]), None)
    contract = PlannedCheck("b", "b1", REF, "e1", "independent", "contract", "contract",
                            "legacy_contract", "contract", data={"fixture": item.id})
    runner.outputs[item.id] = [(200, {"id": "7"})]
    assert runner.execute([contract])[0]["outcome"] == "passed"
    runner.outputs[item.id] = [(200, {"id": "7"}), (418, {"id": "7"})]
    result = runner.execute([contract])[0]
    assert result["outcome"] == "failed"
    assert result["detail"]["problems"] == [
        f"status 418 is not one the evidence establishes for {REF}"]
    assert result["detail"]["responses_checked"] == 2


def test_a_fixture_whose_operation_has_no_route_fails_both_replay_checks() -> None:
    recording = {"request": {"method": "GET", "path": "/nothing/here"},
                 "response": {"status": 200, "body": {"id": "7"}}}
    item = fixture(path="/v1/nothing/here", recording=recording)
    results = Runner(run_input([item]), None).execute(
        [check("replay_request", item), check("replay_response", item)])
    assert [result["outcome"] for result in results] == ["failed", "failed"]
    for result in results:
        assert result["detail"] == {
            "reason": "no route in the adapter for this legacy operation"}


def test_offline_checks_without_evidence_of_the_expected_result_are_unresolved() -> None:
    """With no paired recording nothing says what the replacement would answer, and
    with no replacement schema either nothing says what it should be sent."""
    def planned(inp: RunInput) -> dict[str, PlannedCheck]:
        return {item.kind: item for item in plan(inp)}

    alone = planned(run_input([fixture()]))
    assert alone["replay_response"].outcome == "unresolved"
    assert alone["replay_response"].reason == (
        "no replacement-side response evidence: the fixture has no paired recording")
    assert alone["replay_request"].outcome == "unresolved"
    # A replacement request schema is an oracle for the request, not for the response.
    with_schema = planned(run_input([fixture()], request_schema=SCHEMA))
    assert with_schema["replay_request"].outcome is None
    assert with_schema["replay_response"].outcome == "unresolved"
    recording = {"request": {"method": "GET", "path": "/read/7"},
                 "response": {"status": 200, "body": {"id": "7"}}}
    paired = planned(run_input([fixture(recording=recording)]))
    assert paired["replay_request"].outcome is None
    assert paired["replay_response"].outcome is None
