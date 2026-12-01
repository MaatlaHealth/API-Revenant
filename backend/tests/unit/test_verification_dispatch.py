"""The dispatcher decides again, on its own, immediately before every send
(requirements 8.34, 8.36, 8.37)."""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant.adapter.document import AdapterDocument
from revenant.verification.permissions import Permissions, refusal
from revenant.verification.planner import PlannedCheck, RunInput
from revenant.verification.runner import Blocked, Dispatcher, Runner

EFFECTS = {"/v1/read/{id}": ("GET", "GET", "read_only"),
           "/v1/unknown/{id}": ("GET", "GET", "unknown"),
           "/v1/sideeffect/{id}": ("GET", "GET", "state_changing"),
           "/v1/write": ("POST", "POST", "state_changing"),
           # Hand-built: declares read-only on an unsafe method. The validator would
           # reject it; the dispatcher must not rely on that.
           "/v1/lying": ("POST", "POST", "read_only"),
           "/v1/halflying/{id}": ("GET", "DELETE", "read_only")}


def document() -> AdapterDocument:
    routes = [{"id": f"r{index}", "mapping_id": "m", "effect": effect,
               "match": {"method": legacy, "path": path},
               "upstream": {"method": replacement, "path": path.replace("/v1", "")}}
              for index, (path, (legacy, replacement, effect)) in enumerate(EFFECTS.items())]
    return AdapterDocument.model_validate({
        "schema_version": "1.0", "project_slug": "p",
        "upstream": {"base_url": "https://sandbox.example"},
        "auth": {"inbound": {"type": "api_key_header", "header": "X-API-Key"},
                 "outbound": {"type": "bearer", "secret_ref": "t"}},
        "routes": routes})


class Recorder:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def __call__(self, method: str, path: str, query: dict[str, Any], body: Any,
                 credential: bool) -> tuple[int, Any]:
        self.calls.append((method, path))
        return 200, {}


REQUESTS = {"read_only": ("GET", "/v1/read/1"), "unknown": ("GET", "/v1/unknown/1"),
            "side_effect": ("GET", "/v1/sideeffect/1"), "write": ("POST", "/v1/write"),
            "lying": ("POST", "/v1/lying"), "half_lying": ("GET", "/v1/halflying/1"),
            "no_route": ("GET", "/v1/nothing/here")}
ACTUAL = {"read_only": "read_only", "unknown": "unknown", "side_effect": "state_changing",
          "write": "state_changing", "lying": "state_changing", "half_lying": "state_changing",
          "no_route": "unknown"}


@pytest.mark.parametrize("name", list(REQUESTS))
def test_the_dispatcher_classifies_from_the_document_and_the_request(name: str) -> None:
    transport = Recorder()
    replay_only = Dispatcher(document(), Permissions(True, True, False, False), transport)
    method, path = REQUESTS[name]
    if ACTUAL[name] == "read_only":
        assert replay_only.send("recorded", method, path) == (200, {})
        assert transport.calls == [(method, path)]
        assert replay_only.sent == {("recorded", "read_only"): 1}
    else:
        with pytest.raises(Blocked) as excinfo:
            replay_only.send("recorded", method, path)
        assert excinfo.value.reason == "state_changing_traffic_not_authorised"
        assert excinfo.value.effect == ACTUAL[name]
        assert transport.calls == [] and not replay_only.sent
    # With the modifier it is sent, and counted under its real effect.
    both = Dispatcher(document(), Permissions(True, True, False, True), Recorder())
    both.send("recorded", method, path)
    assert both.sent == {("recorded", ACTUAL[name]): 1}


def test_nothing_is_sent_without_a_transport_or_from_a_source_that_is_not_allowed() -> None:
    everything = Permissions(True, True, True, True)
    with pytest.raises(Blocked):
        Dispatcher(document(), everything, None).send("recorded", "GET", "/v1/read/1")
    transport = Recorder()
    generated_only = Dispatcher(document(), Permissions(True, False, True, True), transport)
    with pytest.raises(Blocked) as excinfo:
        generated_only.send("recorded", "GET", "/v1/read/1")
    assert excinfo.value.reason == "replay_traffic_not_authorised"
    generated_only.send("generated", "POST", "/v1/write")
    assert transport.calls == [("POST", "/v1/write")]
    for source in ("offline", "live", ""):
        with pytest.raises(Blocked):
            Dispatcher(document(), everything, Recorder()).send(source, "GET", "/v1/read/1")


def test_a_plan_that_is_wrong_is_overruled_by_the_dispatcher() -> None:
    """A state-changing check has been marked read-only and left to run. The
    dispatcher recomputes, refuses, and the result says the two disagreed."""
    transport = Recorder()
    inp = RunInput(document=document(), behaviours=[], fixtures=[], endpoints={},
                   invariants=[], overlap_fixture_ids=set(), layers=["live"],
                   permissions=Permissions(True, True, False, False))
    wrong = [
        PlannedCheck("b", "id", "POST /v1/write", None, "live", "integration", "tampered",
                     "legacy_contract", "auth_negative", source="recorded", effect="read_only",
                     data={"method": "POST", "path": "/v1/write"}),
        PlannedCheck("b", "id", "GET /v1/unknown/{id}", None, "live", "integration", "tampered 2",
                     "legacy_contract", "auth_negative", source="recorded", effect="read_only",
                     data={"method": "GET", "path": "/v1/unknown/9"}),
        PlannedCheck("b", "id", "GET /v1/read/{id}", None, "live", "integration", "honest",
                     "legacy_contract", "auth_negative", source="recorded", effect="read_only",
                     data={"method": "GET", "path": "/v1/read/9"}),
    ]
    results = Runner(inp, transport).execute(wrong)
    assert [item["outcome"] for item in results] == ["error", "error", "failed"]
    assert results[0]["detail"] == {
        "reason": "blocked_unauthorised_request",
        "dispatcher": "state_changing_traffic_not_authorised", "effect": "state_changing"}
    assert results[1]["detail"]["effect"] == "unknown"
    # Only the honest, read-only request reached the transport.
    assert transport.calls == [("GET", "/v1/read/9")]


def test_the_permission_snapshot_cannot_be_changed_during_a_run() -> None:
    permissions = Permissions(True, True, False, False)
    dispatcher = Dispatcher(document(), permissions, Recorder())
    with pytest.raises(AttributeError):
        permissions.allow_state_changing_traffic = True  # type: ignore[misc]
    with pytest.raises(Blocked):
        dispatcher.send("recorded", "POST", "/v1/write")


@settings(max_examples=300, deadline=None, derandomize=True)
@given(requests=st.lists(st.tuples(st.sampled_from(["recorded", "generated"]),
                                   st.sampled_from(list(REQUESTS))), max_size=12),
       target=st.booleans(), replay=st.booleans(), generated=st.booleans(),
       state_changing=st.booleans())
def test_the_target_never_receives_what_the_matrix_forbids(
    requests: list[tuple[str, str]], target: bool, replay: bool, generated: bool,
    state_changing: bool
) -> None:
    permissions = Permissions(target, replay, generated, state_changing)
    transport = Recorder()
    dispatcher = Dispatcher(document(), permissions, transport)
    expected: list[tuple[str, str]] = []
    for source, name in requests:
        method, path = REQUESTS[name]
        allowed = refusal(source, ACTUAL[name], permissions) is None
        try:
            dispatcher.send(source, method, path)
            assert allowed
            expected.append((method, path))
        except Blocked:
            assert not allowed
    assert transport.calls == expected
    for (source, effect), count in dispatcher.sent.items():
        assert count > 0
        assert (permissions.allow_replay_traffic if source == "recorded"
                else permissions.allow_generated_traffic)
        if effect != "read_only":
            # State-changing and unknown traffic only ever with the modifier.
            assert permissions.allow_state_changing_traffic
