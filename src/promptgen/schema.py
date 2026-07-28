"""JSON Schema Draft 2020-12 validation for Prompt Package companions."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

from .errors import DependencyUnavailableError, PromptgenError
from .io import read_json

SCHEMA_RESOURCE_NAME = "prompt-package.schema.json"


def bundled_schema_path() -> Path:
    """Return the installed Beta schema path."""

    candidate = resources.files("promptgen.data").joinpath(SCHEMA_RESOURCE_NAME)
    path = Path(str(candidate))
    if not path.is_file():
        raise PromptgenError(
            "the bundled Prompt Package schema is missing; pass --schema explicitly"
        )
    return path


def load_schema(path: Path) -> dict[str, Any]:
    schema, _ = read_json(path)
    return schema


def validate_json_schema(instance: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    """Return stable, path-qualified Draft 2020-12 validation errors."""

    try:
        import jsonschema
    except ImportError as exc:  # pragma: no cover - exercised in minimal installs
        raise DependencyUnavailableError(
            "JSON Schema support is unavailable. Install the "
            "'jsonschema[format-nongpl]' dependency."
        ) from exc

    try:
        validator_cls = jsonschema.validators.validator_for(schema)
        validator_cls.check_schema(schema)
        validator = validator_cls(schema, format_checker=jsonschema.FormatChecker())
        sorted_errors = sorted(
            validator.iter_errors(instance),
            key=lambda error: (
                tuple(str(part) for part in error.absolute_path),
                tuple(str(part) for part in error.absolute_schema_path),
                error.message,
            ),
        )
    except jsonschema.SchemaError as exc:
        raise PromptgenError(f"invalid Prompt Package schema: {exc.message}") from exc
    except RecursionError as exc:
        raise PromptgenError(
            "JSON Schema validation exceeded the supported nesting limit"
        ) from exc

    errors: list[str] = []
    for error in sorted_errors:
        pointer = "/" + "/".join(_escape_pointer_token(str(part)) for part in error.absolute_path)
        if pointer == "/":
            pointer = "<root>"
        errors.append(f"{pointer}: {error.message}")
    return errors


def _escape_pointer_token(value: str) -> str:
    return value.replace("~", "~0").replace("/", "~1")
