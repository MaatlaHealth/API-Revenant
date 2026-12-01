"""Field-level comparison of an actual value with a recorded one.

Only normalisation that was declared before the run is applied: the paths a
fixture lists as variable (generated ids, timestamps) are ignored and counted.
If nothing is left to compare, the caller must report ``unresolved``, not a pass.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

_INDEX = re.compile(r"\[\d+\]")
MAX_DIFFERENCES = 50


@dataclass
class Comparison:
    differences: list[dict[str, Any]] = field(default_factory=list)
    compared: int = 0     # leaf fields actually compared
    ignored: int = 0      # leaf fields excluded by declared normalisation

    @property
    def equal(self) -> bool:
        return not self.differences


def _general(path: str) -> str:
    return _INDEX.sub("[]", path)


def _ignored(path: str, ignore: set[str]) -> bool:
    """A declared path covers itself and everything beneath it. ``[]`` in a
    declared path covers every index; a numbered index covers only that one."""
    general = _general(path)
    for declared in ignore:
        candidate = general if "[]" in declared else path
        if candidate == declared or candidate.startswith((declared + ".", declared + "[")):
            return True
    return False


def _same(expected: Any, actual: Any) -> bool:
    if isinstance(expected, bool) or isinstance(actual, bool):
        return expected is actual
    if isinstance(expected, int | float) and isinstance(actual, int | float):
        return expected == actual
    return type(expected) is type(actual) and expected == actual


def _leaves(value: Any) -> int:
    if isinstance(value, dict):
        return sum(_leaves(item) for item in value.values())
    if isinstance(value, list):
        return sum(_leaves(item) for item in value)
    return 1


def compare(expected: Any, actual: Any, ignore: list[str] | None = None) -> Comparison:
    """Compare two JSON values. Missing and unexpected fields are differences."""
    result = Comparison()
    skip = set(ignore or [])

    def note(path: str, kind: str, want: Any = None, got: Any = None) -> None:
        if len(result.differences) < MAX_DIFFERENCES:
            result.differences.append({"path": path, "kind": kind, "expected": want,
                                       "actual": got})

    def walk(want: Any, got: Any, path: str) -> None:
        if _ignored(path, skip):
            result.ignored += max(_leaves(want), 1)
            return
        if isinstance(want, dict) and isinstance(got, dict):
            for key in sorted(set(want) | set(got)):
                child = f"{path}.{key}"
                if key not in got:
                    if _ignored(child, skip):
                        result.ignored += _leaves(want[key])
                    else:
                        result.compared += 1
                        note(child, "missing", want[key])
                elif key not in want:
                    if _ignored(child, skip):
                        result.ignored += _leaves(got[key])
                    else:
                        result.compared += 1
                        note(child, "unexpected", None, got[key])
                else:
                    walk(want[key], got[key], child)
        elif isinstance(want, list) and isinstance(got, list):
            if len(want) != len(got):
                result.compared += 1
                note(path, "length", len(want), len(got))
            for index, (left, right) in enumerate(zip(want, got, strict=False)):
                walk(left, right, f"{path}[{index}]")
        else:
            result.compared += 1
            if not _same(want, got):
                both_numbers = not isinstance(want, bool) and not isinstance(got, bool) and (
                    isinstance(want, int | float) and isinstance(got, int | float))
                kind = "value" if type(want) is type(got) or both_numbers else "type"
                note(path, kind, want, got)

    walk(expected, actual, "$")
    return result
