"""Behaviour states and the two metrics (docs/architecture.md, section 6).

Pure functions over stored check outcomes. Behavioural compatibility says how
well the adapter matched where it was tested; evidence coverage says how much
of the legacy behaviour has evidence behind it at all. A metric whose
denominator is zero is ``None``, never 0 or 1.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

EXECUTED = ("passed", "failed")
EXECUTABLE = ("passed", "failed", "skipped", "error")
OUTCOMES = ("passed", "failed", "skipped", "error", "unresolved")


@dataclass(frozen=True)
class Check:
    behaviour_key: str
    group: str            # legacy endpoint ("METHOD path") or "project"
    category: str         # replay_offline | integration | contract | property
    outcome: str
    evidence_overlap: bool = False
    name: str = ""
    reason: str = ""


@dataclass(frozen=True)
class BehaviourInfo:
    key: str
    group: str
    scope: str = "in_scope"
    scope_note: str = ""
    unsupported_reason: str | None = None
    no_evidence_reason: str = "no evidence establishes what the legacy API did"
    evidence_needed: str = ""


@dataclass
class State:
    key: str
    group: str
    state: str            # verified | failed | not_executed | unresolved | not_assessed
    partial: bool = False
    reason: str = ""
    checks_planned_executable: int = 0
    checks_executed: int = 0
    checks_unresolved: int = 0
    not_run: list[dict[str, str]] = field(default_factory=list)
    evidence_needed: str = ""


def behaviour_state(info: BehaviourInfo, checks: list[Check]) -> State:
    """Exactly one of the five states for one behaviour."""
    outcomes = [check.outcome for check in checks]
    state = State(
        key=info.key, group=info.group, state="unresolved",
        checks_planned_executable=sum(1 for o in outcomes if o in EXECUTABLE),
        checks_executed=sum(1 for o in outcomes if o in EXECUTED),
        checks_unresolved=outcomes.count("unresolved"), evidence_needed=info.evidence_needed)
    state.not_run = [{"check": check.name, "outcome": check.outcome, "reason": check.reason}
                     for check in checks if check.outcome in ("skipped", "error")]
    if info.unsupported_reason:
        state.state, state.reason = "not_assessed", info.unsupported_reason
    elif info.scope == "out_of_scope":
        state.state, state.reason = "not_assessed", f"out_of_scope: {info.scope_note}".strip()
    elif "failed" in outcomes:
        # A failure is never masked by passes on the same behaviour.
        state.state = "failed"
    elif "passed" in outcomes:
        state.state, state.partial = "verified", bool(state.not_run)
    elif state.not_run:
        state.state = "not_executed"
        state.reason = "error" if "error" in outcomes else "skipped"
    else:
        state.state, state.reason = "unresolved", (
            checks[0].reason if checks and checks[0].reason else info.no_evidence_reason)
    return state


def _rate(checks: list[Check]) -> float | None:
    executed = [check for check in checks if check.outcome in EXECUTED]
    if not executed:
        return None
    return sum(1 for check in executed if check.outcome == "passed") / len(executed)


def group_compatibility(checks: list[Check], weights: dict[str, float]) -> float | None:
    """Weighted mean of the per-category pass rates that are defined."""
    total, weight = 0.0, 0.0
    for category, share in weights.items():
        rate = _rate([check for check in checks if check.category == category])
        if rate is not None:
            total += share * rate
            weight += share
    return total / weight if weight else None


def compatibility(checks: list[Check], weights: dict[str, float]) -> float | None:
    """Mean over groups, so no endpoint dominates. ``None`` if nothing executed."""
    groups: dict[str, list[Check]] = {}
    for check in checks:
        groups.setdefault(check.group, []).append(check)
    values = [value for value in (group_compatibility(items, weights)
                                  for items in groups.values()) if value is not None]
    return sum(values) / len(values) if values else None


def _totals(checks: list[Check]) -> dict[str, int]:
    return {outcome: sum(1 for check in checks if check.outcome == outcome)
            for outcome in OUTCOMES}


def summarise(behaviours: list[BehaviourInfo], checks: list[Check],
              weights: dict[str, float]) -> dict[str, Any]:
    """Everything a run summary reports, computed once from the stored results."""
    by_behaviour: dict[str, list[Check]] = {}
    for check in checks:
        by_behaviour.setdefault(check.behaviour_key, []).append(check)
    states = [behaviour_state(info, by_behaviour.get(info.key, [])) for info in behaviours]
    total = len(states)

    def count(name: str, **conditions: Any) -> int:
        return sum(1 for item in states if item.state == name and all(
            getattr(item, key) == value for key, value in conditions.items()))

    verified, failed = count("verified"), count("failed")
    not_executed = count("not_executed")
    unresolved, not_assessed = count("unresolved"), count("not_assessed")
    counts = {
        "verified": {"total": verified, "fully": count("verified", partial=False),
                     "partially": count("verified", partial=True)},
        "failed": failed,
        "not_executed": {"total": not_executed, "skipped": count("not_executed", reason="skipped"),
                         "error": count("not_executed", reason="error")},
        "unresolved": unresolved, "not_assessed": not_assessed,
        "total": total,
    }
    if verified + failed + not_executed + unresolved + not_assessed != total:
        raise AssertionError("behaviour states do not sum to the inventory size")
    totals = _totals(checks)
    executed = totals["passed"] + totals["failed"]
    planned = executed + totals["skipped"] + totals["error"]
    tested_share = (verified + failed) / total if total else None

    groups: dict[str, dict[str, Any]] = {}
    for item in states:
        groups.setdefault(item.group, {"states": [], "checks": []})["states"].append(item)
    for check in checks:
        groups.setdefault(check.group, {"states": [], "checks": []})["checks"].append(check)
    by_group = []
    for name in sorted(groups, key=lambda value: (value == "project", value)):
        members = groups[name]
        by_group.append({
            "group": "project" if name == "project" else "endpoint",
            "endpoint": None if name == "project" else name,
            "behavioural_compatibility": group_compatibility(members["checks"], weights),
            "behaviours": len(members["states"]),
            "behaviour_states": {state: sum(1 for item in members["states"]
                                            if item.state == state)
                                 for state in ("verified", "failed", "not_executed",
                                               "unresolved", "not_assessed")},
            "check_totals": _totals(members["checks"]),
        })
    return {
        "states": states,
        "behaviour_states": counts,
        "check_totals": totals,
        "by_category": {category: _totals([c for c in checks if c.category == category])
                        for category in weights},
        "by_group": by_group,
        "behavioural_compatibility": {
            "value": compatibility(checks, weights),
            "value_excluding_evidence_overlap": compatibility(
                [check for check in checks if not check.evidence_overlap], weights),
            "behaviours_tested": verified + failed, "behaviours_total": total,
            "tested_share": tested_share,
            "checks_executed": executed, "checks_planned_executable": planned,
            "checks_unresolved": totals["unresolved"],
            "low_tested_share": tested_share is not None and tested_share < 0.5,
        },
        "evidence_coverage": {
            "value": (verified + failed + not_executed) / total if total else None,
            "numerator": verified + failed + not_executed, "denominator": total,
        },
        "incomplete": totals["error"] > 0,
        "partially_verified": [
            {"behaviour": item.key, "checks_executed": item.checks_executed,
             "checks_planned_executable": item.checks_planned_executable,
             "not_run": item.not_run} for item in states if item.state == "verified"
            and item.partial],
        "unresolved": [{"behaviour": item.key, "reason": item.reason,
                        "evidence_needed": item.evidence_needed}
                       for item in states if item.state == "unresolved"],
        "not_assessed": [{"behaviour": item.key, "reason": item.reason}
                         for item in states if item.state == "not_assessed"],
    }
