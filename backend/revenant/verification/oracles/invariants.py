"""Checking legacy-only invariants against a legacy request and legacy response.

Invariants are stated in legacy terms only, so they cannot hold merely because
the adapter did what a mapping said. Each function returns the problems it
found, or ``None`` when the invariant does not apply to this exchange.
"""

from __future__ import annotations

import re
from typing import Any

_TOKEN = re.compile(r"\.([A-Za-z0-9_\-]+)|\[(\d+)\]")
MISSING: Any = object()


def lookup(value: Any, pointer: str) -> Any:
    """The value at ``$.a.b[0]``, or ``MISSING``."""
    for name, index in _TOKEN.findall(pointer):
        if name:
            if not isinstance(value, dict) or name not in value:
                return MISSING
            value = value[name]
        else:
            if not isinstance(value, list) or int(index) >= len(value):
                return MISSING
            value = value[int(index)]
    return value


def request_value(request: dict[str, Any], path: str) -> Any:
    """``body:$.x``, ``query:$.page`` or ``path:$.id`` of a legacy request."""
    scope, _, pointer = path.partition(":")
    return lookup(request.get(scope), pointer) if scope in request else MISSING


def echo(definition: dict[str, Any], request: dict[str, Any], status: int,
         body: Any) -> list[str] | None:
    """Response field Y equals request field X."""
    if status not in definition.get("statuses", []):
        return None
    sent = request_value(request, definition["request"])
    if sent is MISSING:
        return None
    got = lookup(body, definition["response"])
    if got is MISSING:
        return [f"{definition['response']} is missing; it should echo {definition['request']}"]
    same = (sent == got and type(sent) is type(got)) or (
        definition["request"].startswith(("path:", "query:")) and str(sent) == str(got))
    return [] if same else [
        f"{definition['response']} does not echo {definition['request']}"]


def pagination(definition: dict[str, Any], pages: dict[int, tuple[int | None, Any]]
               ) -> list[str]:
    """``pages`` maps a page number to (requested limit, legacy response body)."""
    problems: list[str] = []
    seen: dict[str, int] = {}
    for number in sorted(pages):
        limit, body = pages[number]
        items = lookup(body, definition["items"])
        if not isinstance(items, list):
            problems.append(f"page {number}: {definition['items']} is not a list")
            continue
        if limit is not None and len(items) > limit:
            problems.append(f"page {number} holds {len(items)} records; the limit was {limit}")
        for item in items:
            marker = repr(item)
            if marker in seen:
                problems.append(f"a record appears on page {seen[marker]} and on page {number}")
            seen.setdefault(marker, number)
    return problems


def error(definition: dict[str, Any], status: int, body: Any) -> list[str]:
    """The recorded input class yields the recorded status and error code."""
    problems = []
    if status != definition["status"]:
        problems.append(f"status {status}; the legacy API answered {definition['status']}")
    for path, wanted in sorted(definition.get("expect", {}).items()):
        got = lookup(body, path)
        if got is MISSING:
            problems.append(f"{path} is missing")
        elif got != wanted:
            problems.append(f"{path} differs from the recorded value")
    return problems
