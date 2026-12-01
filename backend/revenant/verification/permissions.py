"""Traffic permissions: the permission matrix as one pure function
(docs/architecture.md, section 5.4).

What may be sent depends on where a request comes from (its source) and on
what the operation does (its effect). All three permissions are off by default.
``allow_state_changing_traffic`` is a modifier: on its own it sends nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from revenant.reconstruction.effects import effective_effect

SOURCES = ("offline", "recorded", "generated")
EFFECTS = ("read_only", "state_changing", "unknown")


@dataclass(frozen=True)
class Permissions:
    """A snapshot. A run uses the values it had when it started."""

    target: bool = False                     # a test target is declared at all
    allow_replay_traffic: bool = False
    allow_generated_traffic: bool = False
    allow_state_changing_traffic: bool = False

    @classmethod
    def from_snapshot(cls, data: dict[str, Any] | None) -> Permissions:
        if not data:
            return cls()
        return cls(True, bool(data.get("allow_replay_traffic")),
                   bool(data.get("allow_generated_traffic")),
                   bool(data.get("allow_state_changing_traffic")))


def refusal(source: str, effect: str, permissions: Permissions) -> str | None:
    """Why a request may not be sent, or None if it may.

    ``unknown`` is treated exactly as ``state_changing``. Offline replay sends
    nothing and needs no permission.
    """
    if source == "offline":
        return None
    if source not in ("recorded", "generated") or effect not in EFFECTS:
        return "blocked_unauthorised_request"   # nothing unrecognised is ever sent
    if not permissions.target:
        return "no_test_target"
    if source == "recorded" and not permissions.allow_replay_traffic:
        return "replay_traffic_not_authorised"
    if source == "generated" and not permissions.allow_generated_traffic:
        return "generated_traffic_not_authorised"
    if effect != "read_only" and not permissions.allow_state_changing_traffic:
        return "state_changing_traffic_not_authorised"
    return None


def sequence_effect(effects: list[str]) -> str:
    """A scripted sequence takes the strictest effect of its steps, so one
    step that is not read-only blocks the whole sequence, reads included."""
    if "state_changing" in effects:
        return "state_changing"
    if "unknown" in effects or not effects:
        return "unknown"
    return "read_only"


def route_effect(route: Any | None) -> str:
    """The effective effect of a compiled route. No route: unknown."""
    if route is None:
        return "unknown"
    return effective_effect(route.match.method, route.upstream.method, route.effect)
