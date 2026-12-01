"""Schema validation against an imported contract, with the ``jsonschema`` library."""

from __future__ import annotations

from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

MAX_PROBLEMS = 20


def _portable(schema: Any) -> Any:
    """OpenAPI 3.0 says ``nullable: true``; JSON Schema says ``type: [..., "null"]``."""
    if isinstance(schema, list):
        return [_portable(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    out = {key: _portable(value) for key, value in schema.items()
           if key not in ("nullable", "example", "examples", "xml", "discriminator")}
    if schema.get("nullable") is True and isinstance(out.get("type"), str):
        out["type"] = [out["type"], "null"]
    return out


def usable(schema: Any) -> bool:
    """Whether a contract schema says anything that can be checked."""
    return isinstance(schema, dict) and bool(schema) and "x-unresolved-ref" not in schema


def violations(instance: Any, schema: dict[str, Any]) -> list[str]:
    """Every way ``instance`` breaks ``schema``: location and rule, in a stable order."""
    try:
        validator = Draft202012Validator(_portable(schema))
        Draft202012Validator.check_schema(validator.schema)
    except SchemaError as exc:
        return [f"the contract schema itself is not valid: {exc.message[:200]}"]
    found = []
    for error in validator.iter_errors(instance):
        where = "$" + "".join(f"[{part}]" if isinstance(part, int) else f".{part}"
                              for part in error.absolute_path)
        found.append(f"{where}: {error.validator} — {error.message[:200]}")
    return sorted(found)[:MAX_PROBLEMS]
