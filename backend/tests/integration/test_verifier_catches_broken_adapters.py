"""The verifier is shown to fail (docs/architecture.md, section 5.3, rule 8).

Each test breaks the demonstration adapter in one way, through the same review
API a person would use, and requires verification to report failures in the
layer that should catch that kind of defect.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.integration.test_reconstruction_api import by_key
from tests.integration.test_runtime_e2e import Stack
from tests.integration.test_verification_api import (
    outcomes,
    results,
    run,
    set_target,
    stack,  # noqa: F401 - the fixture
)


def break_mapping(stack: Stack, key: str, change: Any) -> None:  # noqa: F811
    """Edit one approved mapping, approve the edit and compile a new adapter."""
    mappings = by_key(stack.api("GET", "/mappings", params={"limit": 200})["items"])
    transformation = change(mappings[key]["transformation"])
    edited = stack.api("PUT", f"/mappings/{mappings[key]['id']}",
                       json={"transformation": transformation, "note": "deliberately wrong"})
    stack.api("POST", f"/mappings/{edited['id']}/approve")
    stack.api("POST", "/adapters", expect=201)


def failed(stack: Stack, summary: dict, category: str) -> list[str]:  # noqa: F811
    return sorted(item["name"] for item in results(stack, summary["id"], outcome="failed",
                                                   category=category))


def rule(**changes: Any) -> Any:
    def apply(transformation: dict) -> dict:
        return {**transformation, "rule": {**transformation["rule"], **changes}}
    return apply


def test_a_wrong_request_field_mapping_is_caught_offline(stack: Stack) -> None:  # noqa: F811
    break_mapping(stack, "field:POST /v1/charges:request.body:$.customer_id",
                  rule(**{"from": "body:$.currency"}))
    summary = run(stack, layers=["offline", "independent"])
    assert failed(stack, summary, "replay_offline") == [
        "replay request: create charge - USD", "replay request: create charge - ZAR",
        "replay request: create charge - invalid currency"]
    item = next(r for r in results(stack, summary["id"], outcome="failed")
                if r["name"] == "replay request: create charge - ZAR")
    assert {d["path"] for d in item["detail"]["differences"]} == {"$.body.customer_id"}
    assert summary["behaviour_states"]["failed"] == 2
    assert summary["behavioural_compatibility"]["value"] < 1.0


def test_a_wrong_enum_value_is_caught_by_the_diff_not_by_the_contract(
    stack: Stack  # noqa: F811
) -> None:
    def wrong(transformation: dict) -> dict:
        mapping = {**transformation["rule"]["map"], "COMPLETED": "failed"}
        return {**transformation, "rule": {**transformation["rule"], "map": mapping}}

    break_mapping(stack, "field:GET /v1/charges/{id}:response.body:$.status", wrong)
    summary = run(stack, layers=["offline", "independent"])
    assert failed(stack, summary, "replay_offline") == ["replay response: retrieve charge"]
    # "failed" is a legal status value, so the contract alone would not notice.
    assert failed(stack, summary, "contract") == []


def test_a_silently_scaled_amount_is_caught(stack: Stack) -> None:  # noqa: F811
    break_mapping(stack, "field:GET /v1/charges/{id}:response.body:$.amount",
                  rule(op="convert", **{"as": "scale"}, params={"factor": "0.01"}))
    summary = run(stack, layers=["offline", "independent"])
    assert failed(stack, summary, "replay_offline") == ["replay response: retrieve charge"]
    item = results(stack, summary["id"], outcome="failed")[0]
    assert item["detail"]["differences"] == [
        {"path": "$.amount", "kind": "value", "expected": 500, "actual": 5}]


def test_a_wrong_type_in_a_required_field_is_caught_by_the_contract(
    stack: Stack  # noqa: F811
) -> None:
    break_mapping(stack, "field:GET /v1/charges/{id}:response.body:$.amount",
                  rule(op="convert", **{"as": "string"}))
    summary = run(stack, layers=["offline", "independent"])
    assert failed(stack, summary, "contract") == ["contract: retrieve charge"]
    assert failed(stack, summary, "replay_offline") == ["replay response: retrieve charge"]
    problems = results(stack, summary["id"], outcome="failed", category="contract")[0][
        "detail"]["problems"]
    assert problems[0].startswith("$.amount: type")


def test_an_error_mapped_to_the_wrong_legacy_code_is_caught(stack: Stack) -> None:  # noqa: F811
    def wrong(transformation: dict) -> dict:
        return {**transformation,
                "vars": {**transformation["vars"], "code": {"const": "bad_currency"}}}

    break_mapping(stack, "error:POST /v1/charges:422:CURRENCY_NOT_SUPPORTED", wrong)
    summary = run(stack, layers=["offline", "independent"])
    assert failed(stack, summary, "replay_offline") == [
        "replay response: create charge - invalid currency"]


def test_an_off_by_one_cursor_is_caught(stack: Stack) -> None:  # noqa: F811
    def wrong(transformation: dict) -> dict:
        return {**transformation, "legacy": {**transformation["legacy"], "first_page": 0},
                "cursor": {"encoding": "base64_json", "shape": {"page": "$offset"}}}

    break_mapping(stack, "pagination:GET /v1/charges", wrong)
    set_target(stack, replay=True)
    summary = run(stack)
    assert failed(stack, summary, "replay_offline") == [
        "replay request: list charges - page 1", "replay request: list charges - page 2"]
    # Live, against the simulator, the pages come back wrong as well.
    live = failed(stack, summary, "integration")
    assert "live replay: list charges - page 2" in live


def test_a_broken_replacement_credential_is_caught_only_by_live_traffic(
    stack: Stack  # noqa: F811
) -> None:
    """Why the live layer exists: nothing offline exercises authentication."""
    stack.api("PUT", "/credentials/outbound/replacement_credential",
              json={"value": "a-token-novapay-rejects"})
    set_target(stack, replay=True)
    summary = run(stack)
    assert outcomes(results(stack, summary["id"], category="replay_offline")) == {"passed": 20}
    live = results(stack, summary["id"], traffic_source="recorded", effect="read_only")
    upstream = [item for item in live if item["name"].startswith("live replay")
                and "no credentials" not in item["name"]]
    assert upstream and {item["outcome"] for item in upstream} == {"failed"}
    assert {item["detail"]["status"]["actual"] for item in upstream} == {502}
    assert summary["behaviour_states"]["failed"] >= 3


@pytest.mark.parametrize("layers", [["offline"], ["offline", "independent"]])
def test_an_unbroken_adapter_has_no_failures(stack: Stack, layers: list[str]) -> None:  # noqa: F811
    """The control: the tests above fail because of the defect, not by themselves."""
    summary = run(stack, layers=layers)
    assert not results(stack, summary["id"], outcome="failed")
    assert summary["behaviour_states"]["failed"] == 0
