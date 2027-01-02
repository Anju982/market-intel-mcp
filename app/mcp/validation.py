"""Check tool arguments against the inputSchema each tool publishes.

Covers only the JSON Schema keywords MCP_TOOLS uses. Models often send booleans
and numbers as strings, so unambiguous ones are converted; everything else that
does not fit is rejected with a message the caller can act on.
"""

import re
from typing import Any


def _check(name: str, value: Any, spec: dict[str, Any]) -> Any:
    kind = spec["type"]

    if kind == "string":
        if not isinstance(value, str):
            raise ValueError(f"'{name}' must be a string.")
        if "enum" not in spec:
            return value
        # Match regardless of case and return the schema's own spelling.
        match = next((option for option in spec["enum"] if option.lower() == value.strip().lower()), None)
        if match is None:
            raise ValueError(f"'{name}' must be one of: {', '.join(spec['enum'])}.")
        return match

    if kind == "boolean":
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.strip().lower() in ("true", "false"):
            return value.strip().lower() == "true"
        raise ValueError(f"'{name}' must be true or false.")

    if kind == "integer":
        if isinstance(value, str) and re.fullmatch(r"\s*-?\d+\s*", value):
            value = int(value)
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"'{name}' must be a whole number.")
        low, high = spec.get("minimum"), spec.get("maximum")
        if (low is not None and value < low) or (high is not None and value > high):
            raise ValueError(f"'{name}' must be between {low} and {high}.")
        return value

    if kind == "array":
        if not isinstance(value, list):
            raise ValueError(f"'{name}' must be a list.")
        low, high = spec.get("minItems"), spec.get("maxItems")
        if (low is not None and len(value) < low) or (high is not None and len(value) > high):
            raise ValueError(f"'{name}' must have between {low} and {high} items.")
        return [_check(name, item, spec["items"]) for item in value]

    raise ValueError(f"'{name}' has an unsupported schema type: {kind}.")


def validate_arguments(schema: dict[str, Any], arguments: Any) -> dict[str, Any]:
    """Return the declared arguments, converted to their schema types.

    Undeclared and null arguments are dropped, so handlers apply their defaults.
    """
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be an object.")

    cleaned = {
        name: _check(name, arguments[name], spec)
        for name, spec in schema.get("properties", {}).items()
        if arguments.get(name) is not None
    }
    for name in schema.get("required", []):
        if name not in cleaned:
            raise ValueError(f"Missing required '{name}' parameter.")
    return cleaned
