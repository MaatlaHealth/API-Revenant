"""Mutation check for verification: permissions, classification, the
dispatcher, the oracles, scoring and the run lifecycle.

Run from the ``backend`` directory:

    python tests/mutation/verification_mutation_check.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _runner import Mutations, run  # noqa: E402

# Fast tests first.
TESTS = ["tests/unit/test_verification_units.py", "tests/unit/test_verification_dispatch.py",
         "tests/unit/test_verification_runner.py",
         "tests/integration/test_verifier_catches_broken_adapters.py",
         "tests/integration/test_verification_api.py"]

PERMISSIONS = "revenant/verification/permissions.py"
SCORING = "revenant/verification/scoring.py"
DIFF = "revenant/verification/oracles/diff.py"
INVARIANTS = "revenant/verification/oracles/invariants.py"
SCHEMA = "revenant/verification/oracles/schema.py"
PLANNER = "revenant/verification/planner.py"
RUNNER = "revenant/verification/runner.py"
SERVICE = "revenant/verification/service.py"
API = "revenant/api/verification.py"
EFFECTS = "revenant/reconstruction/effects.py"
STATE_CHANGING_RULE = (
    '    if effect != "read_only" and not permissions.allow_state_changing_traffic:')

MUTATIONS: Mutations = {
    # ---- the permission matrix ------------------------------------------------------------
    "send recorded traffic without replay permission": (
        PERMISSIONS, '    if source == "recorded" and not permissions.allow_replay_traffic:',
        "    if False:",
    ),
    "send generated traffic without generated permission": (
        PERMISSIONS, '    if source == "generated" and not permissions.allow_generated_traffic:',
        "    if False:",
    ),
    "send state-changing traffic without the modifier": (
        PERMISSIONS, STATE_CHANGING_RULE,
        "    if False:",
    ),
    "treat unknown as read-only": (
        PERMISSIONS, STATE_CHANGING_RULE,
        '    if effect == "state_changing" and not permissions.allow_state_changing_traffic:',
    ),
    "send without a declared target": (
        PERMISSIONS, "    if not permissions.target:", "    if False:",
    ),
    "send traffic from an unrecognised source or effect": (
        PERMISSIONS, '    if source not in ("recorded", "generated") or effect not in EFFECTS:',
        "    if False:",
    ),
    "check a sequence step by step": (
        PERMISSIONS, '    if "state_changing" in effects:\n        return "state_changing"\n'
                     '    if "unknown" in effects or not effects:\n        return "unknown"\n'
                     '    return "read_only"',
        '    return effects[0] if effects else "unknown"',
    ),
    "classify a missing route as read-only": (
        PERMISSIONS, '    if route is None:\n        return "unknown"',
        '    if route is None:\n        return "read_only"',
    ),
    "classify by HTTP method alone": (
        EFFECTS, '    if declared == "state_changing":\n        return "state_changing"\n'
                 '    if declared == "read_only":\n        return "read_only"\n'
                 '    return "unknown"', '    return "read_only"',
    ),
    "remove the method floor": (
        EFFECTS, "    if legacy_method.upper() not in SAFE_METHODS or "
                 "replacement_method.upper() not in SAFE_METHODS:\n"
                 '        return "state_changing"\n', "",
    ),
    # ---- enforcement -------------------------------------------------------------------------
    "let the dispatcher trust the plan": (
        RUNNER, "        reason = refusal(source, effect, self.permissions)\n",
        "        reason = None\n",
    ),
    "let the dispatcher forward any source": (
        RUNNER, '        if source not in ("recorded", "generated"):\n'
                "            # Only live traffic passes through here. Anything else is a "
                'mistake.\n            reason = "blocked_unauthorised_request"\n', "",
    ),
    "do not skip unauthorised checks when planning": (
        PLANNER, "            if denied:\n                check.outcome, check.reason = "
                 '"skipped", denied', "            if False:\n                check.outcome, "
                                      'check.reason = "skipped", denied',
    ),
    "run checks of deselected layers": (
        PLANNER, "        elif layer not in inp.layers:", "        elif False:",
    ),
    "send traffic for behaviours that are out of scope": (
        PLANNER, '        if item is None or item["scope"] != "in_scope" or item.get('
                 '"unsupported_reason"):', "        if item is None:",
    ),
    "keep sending after a failed reset": (
        RUNNER, '        if (self.reset_failed and check.source in ("recorded", "generated")\n'
                '                and check.effect != "read_only"):',
        "        if False:",
    ),
    "use the current permissions instead of the snapshot": (
        SERVICE, "        inp, fingerprint = build_input(session, project, reconstruction, "
                 "adapter, run.config,\n                                       run.target)",
        "        inp, fingerprint = build_input(session, project, reconstruction, adapter, "
        "run.config,\n                                       target_snapshot(session.scalar("
        "select(VerificationTarget).where(VerificationTarget.project_id == project.id))))",
    ),
    "create a target with permissions enabled": (
        API, "    allow_state_changing_traffic: bool = False\n",
        "    allow_state_changing_traffic: bool = True\n",
    ),
    "do not audit permission changes": (
        SERVICE, 'action="verification.target.update"', 'action="verification.other"',
    ),
    "accept any test target URL": (
        API, "    except OutboundBlocked as exc:\n        raise UnsafeUrl(\"The test target URL "
             "is not allowed.\",", "    except LookupError as exc:\n        raise UnsafeUrl("
                                   "\"The test target URL is not allowed.\",",
    ),
    # ---- oracles -----------------------------------------------------------------------------
    "count an empty comparison as a pass": (
        RUNNER, '    if expected.get("body") is not None and comparison.compared == 0:',
        "    if False:",
    ),
    "ignore the status when judging a response": (
        RUNNER, '    if status != expected["status"]:\n        return "failed", detail, '
                "comparison.ignored", '    if False:\n        return "failed", detail, '
                                      "comparison.ignored",
    ),
    "ignore every field with the same leaf name as a variable field": (
        DIFF, '        candidate = general if "[]" in declared else path\n'
              "        if candidate == declared or candidate.startswith((declared + \".\", "
              'declared + "[")):',
        '        if path.rsplit(".", 1)[-1] == declared.rsplit(".", 1)[-1]:',
    ),
    "do not report missing fields": (
        DIFF, '                        note(child, "missing", want[key])',
        "                        pass",
    ),
    "do not report unexpected fields": (
        DIFF, '                        note(child, "unexpected", None, got[key])',
        "                        pass",
    ),
    "treat true and 1 as equal": (
        DIFF, "    if isinstance(expected, bool) or isinstance(actual, bool):\n"
              "        return expected is actual\n", "",
    ),
    "do not compare array lengths": (
        DIFF, "            if len(want) != len(got):", "            if False:",
    ),
    "accept any echo": (
        INVARIANTS, "    return [] if same else [", "    return [] if True else [",
    ),
    "apply an echo invariant to every status": (
        INVARIANTS, '    if status not in definition.get("statuses", []):\n        return None',
        "    pass",
    ),
    "do not detect a record on two pages": (
        INVARIANTS, "            if marker in seen:", "            if False:",
    ),
    "do not enforce the page size": (
        INVARIANTS, "        if limit is not None and len(items) > limit:", "        if False:",
    ),
    "accept a contract violation": (
        RUNNER, '        return ("failed" if problems else "passed"), {\n'
                '            "problems": sorted(set(problems)), "responses_checked": '
                "len(produced)}, 0",
        '        return "passed", {\n            "problems": sorted(set(problems)), '
        '"responses_checked": len(produced)}, 0',
    ),
    "accept a status the evidence does not establish": (
        RUNNER, "            if str(status) not in endpoint.established_statuses:",
        "            if False:",
    ),
    "pass a fixture whose endpoint has no route": (
        RUNNER, '        if route is None:\n            return "failed", {"reason": "no route in '
                'the adapter for this legacy operation"}, 0\n        upstream = '
                "transform_request(",
        "        if route is None:\n            return \"passed\", {}, 0\n        upstream = "
        "transform_request(",
    ),
    "pass an offline response check with no recording": (
        PLANNER, '            refs=refs, unresolved="" if fixture.recording is not None else\n'
                 '            "no replacement-side response evidence: the fixture has no paired '
                 'recording")', '            refs=refs, unresolved="")',
    ),
    "use inferred invariants without approval": (
        SERVICE, 'Invariant.reconstruction_id == reconstruction.id, Invariant.status == '
                 '"active")', "Invariant.reconstruction_id == reconstruction.id)",
    ),
    "do not flag evidence overlap": (
        SERVICE, "                overlap.add(by_recording.get(ref[\"fixture_id\"], "
                 'ref["fixture_id"]))', "                pass",
    ),
    # ---- scoring -----------------------------------------------------------------------------
    "let passes mask a failure": (
        SCORING, '    elif "failed" in outcomes:\n        # A failure is never masked by passes '
                 'on the same behaviour.\n        state.state = "failed"\n    elif "passed" in '
                 "outcomes:",
        '    elif "passed" in outcomes:\n        state.state, state.partial = "verified", '
        'bool(state.not_run)\n    elif "failed" in outcomes:\n        state.state = "failed"\n'
        '    elif "never" in outcomes:',
    ),
    "hide partial verification": (
        SCORING, '        state.state, state.partial = "verified", bool(state.not_run)',
        '        state.state, state.partial = "verified", False',
    ),
    "count out-of-scope behaviours as verified": (
        SCORING, '    elif info.scope == "out_of_scope":', "    elif False:",
    ),
    "report zero instead of undefined": (
        SCORING, "    return total / weight if weight else None",
        "    return total / weight if weight else 0.0",
    ),
    "report compatibility as 1 when nothing ran": (
        SCORING, "    return sum(values) / len(values) if values else None",
        "    return sum(values) / len(values) if values else 1.0",
    ),
    "count unresolved checks as passed": (
        SCORING, '    return sum(1 for check in executed if check.outcome == "passed") / '
                 "len(executed)",
        "    return (sum(1 for check in executed if check.outcome == \"passed\") + sum(1 for "
        "check in checks if check.outcome == \"unresolved\")) / (len(executed) + sum(1 for check "
        "in checks if check.outcome == \"unresolved\"))",
    ),
    "pool all checks instead of averaging groups": (
        SCORING, "    groups: dict[str, list[Check]] = {}\n    for check in checks:\n"
                 "        groups.setdefault(check.group, []).append(check)\n    values = [",
        "    groups: dict[str, list[Check]] = {\"all\": list(checks)}\n    values = [",
    ),
    "leave unresolved behaviours out of the coverage denominator": (
        SCORING, '            "value": (verified + failed + not_executed) / total if total else '
                 "None,", '            "value": (verified + failed + not_executed) / max(1, '
                          "verified + failed + not_executed) if total else None,",
    ),
    "count not-executed behaviours as tested": (
        SCORING, "    tested_share = (verified + failed) / total if total else None",
        "    tested_share = (verified + failed + not_executed) / total if total else None",
    ),
    "do not flag a run with errors as incomplete": (
        SCORING, '        "incomplete": totals["error"] > 0,', '        "incomplete": False,',
    ),
    "include overlapping checks in the overlap-excluded figure": (
        SCORING, "                [check for check in checks if not check.evidence_overlap], "
                 "weights),", "                list(checks), weights),",
    ),
    # ---- lifecycle ---------------------------------------------------------------------------
    "verify against a stale reconstruction": (
        SERVICE, "        if reconstruction.evidence_fingerprint != "
                 "project.evidence_fingerprint:", "        if False:",
    ),
    "leave an interrupted run marked as running": (
        SERVICE, '            row.status, row.error, row.finished_at = "errored", "interrupted", '
                 "utcnow()", "            pass",
    ),
    "store that evidence changed in the run": (
        SERVICE, "                    run.evidence_fingerprint != project.evidence_fingerprint,\n"
                 "            },", "                    False,\n            },",
    ),
    "allow a completed run to be modified": (
        API, "    raise Immutable(\"A verification run cannot be modified, recomputed or "
             "deleted. Start a new \"\n                    \"run instead.\")", "    return None",
    ),
    "serve a run to another project": (
        SERVICE, '        if row is None or row.project_id != project_id:\n            raise '
                 'NotFound("Verification run not found.")',
        '        if row is None:\n            raise NotFound("Verification run not found.")',
    ),
    "omit the unknown operations from the report": (
        SERVICE, '            "unknown_operations": unknown_operations(inp), "target_reset": '
                 "reset}", '            "unknown_operations": [], "target_reset": reset}',
    ),
}

if __name__ == "__main__":
    sys.exit(run(MUTATIONS, TESTS))
