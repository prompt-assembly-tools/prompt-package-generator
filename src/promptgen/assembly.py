"""Deterministic provider-neutral channel assembly."""

from __future__ import annotations

import json
import math
import re
from copy import deepcopy
from pathlib import Path
from typing import Any

from .canonical import canonical_json_bytes
from .errors import PromptgenError
from .io import PackagePaths
from .validation import (
    EXCEPTION_ELIGIBLE_CHECK_IDS,
    ValidationReport,
    resolve_json_pointer,
    validate_package,
)

PLACEHOLDER = re.compile(r"\{\{([A-Za-z][A-Za-z0-9._-]*)\}\}")
VARIABLE_TYPES = {
    "string",
    "integer",
    "number",
    "boolean",
    "object",
    "array",
    "json",
}


def _reject_json_constant(token: str) -> None:
    raise ValueError(f"non-finite JSON constant {token!r} is prohibited")


def _reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"duplicate JSON object key {key!r} is prohibited")
        value[key] = item
    return value


def _strict_json_value(name: str, raw: str) -> Any:
    try:
        value = json.loads(
            raw,
            object_pairs_hook=_reject_duplicate_json_keys,
            parse_constant=_reject_json_constant,
        )
    except (json.JSONDecodeError, ValueError) as exc:
        raise PromptgenError(
            f"variable {name!r} requires strict finite JSON: {exc}"
        ) from exc
    _validate_json_value(name, value)
    return value


def _validate_json_value(name: str, value: Any) -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise PromptgenError(f"variable {name!r} contains a non-finite number")
        return
    if isinstance(value, list):
        for item in value:
            _validate_json_value(name, item)
        return
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            raise PromptgenError(f"variable {name!r} contains a non-string object key")
        for item in value.values():
            _validate_json_value(name, item)
        return
    raise PromptgenError(
        f"variable {name!r} contains a value that JSON cannot represent"
    )


def _validate_typed_value(name: str, value: Any, kind: str, *, source: str) -> None:
    _validate_json_value(name, value)
    valid = {
        "string": isinstance(value, str),
        "integer": isinstance(value, int) and not isinstance(value, bool),
        "number": isinstance(value, (int, float)) and not isinstance(value, bool),
        "boolean": isinstance(value, bool),
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
        "json": True,
    }.get(kind)
    if valid is None:
        raise PromptgenError(f"variable {name!r} has unsupported type {kind!r}")
    if not valid:
        raise PromptgenError(
            f"variable {name!r} {source} does not match declared type {kind!r}"
        )
    try:
        canonical_json_bytes(value)
    except PromptgenError as exc:
        raise PromptgenError(
            f"variable {name!r} {source} cannot be represented as canonical JSON"
        ) from exc


def validate_variable_definitions(definitions: dict[str, Any]) -> None:
    """Validate declared types and defaults before rendering any placeholder."""

    for name, definition in definitions.items():
        if not isinstance(definition, dict):
            raise PromptgenError(f"variable definition {name!r} must be an object")
        kind = definition.get("type")
        if kind not in VARIABLE_TYPES:
            raise PromptgenError(f"variable {name!r} has unsupported type {kind!r}")
        if "default" in definition:
            _validate_typed_value(
                name,
                definition["default"],
                kind,
                source="default",
            )


def _coerce_variable(name: str, raw: str, definition: dict[str, Any]) -> Any:
    kind = definition.get("type")
    if kind == "string":
        return raw
    if kind not in VARIABLE_TYPES:
        raise PromptgenError(f"variable {name!r} has unsupported type {kind!r}")
    value = _strict_json_value(name, raw)
    _validate_typed_value(name, value, kind, source="assignment")
    return value


def parse_variable_assignments(
    assignments: list[str],
    definitions: dict[str, Any],
) -> dict[str, Any]:
    """Parse repeatable ``NAME=VALUE`` arguments using declared variable types."""

    validate_variable_definitions(definitions)
    values: dict[str, Any] = {}
    for assignment in assignments:
        if "=" not in assignment:
            raise PromptgenError(f"variable assignment must use NAME=VALUE: {assignment!r}")
        name, raw = assignment.split("=", 1)
        if name in values:
            raise PromptgenError(f"variable {name!r} was supplied more than once")
        definition = definitions.get(name)
        if not isinstance(definition, dict):
            raise PromptgenError(f"unknown variable: {name!r}")
        values[name] = _coerce_variable(name, raw, definition)
    return values


def _markdown_value(value: Any, kind: str) -> str:
    if kind == "string":
        return value
    return canonical_json_bytes(value).decode("utf-8")


def render_instructions(
    markdown: str,
    definitions: dict[str, Any],
    supplied: dict[str, Any],
) -> str:
    """Resolve every declared Markdown placeholder or fail closed."""

    unknown_supplied = sorted(set(supplied) - set(definitions))
    if unknown_supplied:
        raise PromptgenError("unknown supplied variable(s): " + ", ".join(unknown_supplied))

    def replacement(match: re.Match[str]) -> str:
        name = match.group(1)
        definition = definitions.get(name)
        if not isinstance(definition, dict):
            raise PromptgenError(f"Markdown references undeclared variable {name!r}")
        if name in supplied:
            value = supplied[name]
        elif "default" in definition:
            value = definition["default"]
            _validate_typed_value(
                name,
                value,
                definition.get("type"),
                source="default",
            )
        else:
            raise PromptgenError(f"unresolved Markdown placeholder: {name!r}")
        return _markdown_value(value, definition.get("type"))

    rendered = PLACEHOLDER.sub(replacement, markdown)
    remaining = PLACEHOLDER.findall(rendered)
    if remaining:
        raise PromptgenError("unresolved Markdown placeholder(s): " + ", ".join(sorted(set(remaining))))
    return rendered


def _build_assembly_unchecked(
    report: ValidationReport,
    *,
    variable_assignments: list[str] | None = None,
) -> dict[str, Any]:
    """Build channels after the caller has resolved validation disposition."""

    package = report.package
    assembly = package["assembly"]
    context = package["context"]
    definitions = context.get("variables", {})
    if not isinstance(definitions, dict):
        raise PromptgenError("/context/variables must be an object")
    supplied = parse_variable_assignments(variable_assignments or [], definitions)
    instructions = render_instructions(report.markdown_text, definitions, supplied)

    structured_context: dict[str, Any] = {}
    for pointer in assembly["structured_context_sources"]:
        structured_context[pointer] = deepcopy(resolve_json_pointer(package, pointer))

    return {
        "format": "promptgen-channel-bundle/0.1.0-beta.2",
        "assembly_spec_version": assembly["spec_version"],
        "prompt_id": package["prompt_id"],
        "package_version": package["package_version"],
        "channels": {
            "instructions": instructions,
            "structured_context": structured_context,
            "input_schema": deepcopy(
                resolve_json_pointer(package, assembly["input_schema_source"])
            ),
            "output_schema": deepcopy(
                resolve_json_pointer(package, assembly["output_schema_source"])
            ),
            "tools": deepcopy(resolve_json_pointer(package, assembly["tools_source"])),
            "parameters": deepcopy(
                resolve_json_pointer(package, assembly["parameters_source"])
            ),
            "resources": deepcopy(
                resolve_json_pointer(package, assembly["resources_source"])
            ),
        },
    }


def build_assembly(
    report: ValidationReport,
    *,
    variable_assignments: list[str] | None = None,
    excepted_check_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Build the fixed Beta 2 provider-neutral channel bundle.

    Receipt generation may identify failed checks that have exact-revision
    user-approved exceptions. Those check IDs can pass this validation gate,
    but the package must still be structurally loadable and fully assemblable.
    """

    excepted = excepted_check_ids or set()
    unsupported = sorted(excepted - set(EXCEPTION_ELIGIBLE_CHECK_IDS))
    if unsupported:
        raise PromptgenError(
            "cannot except non-eligible validation check(s): "
            + ", ".join(unsupported)
        )
    failed_ids = {check.id for check in report.errors}
    checks_that_did_not_fail = sorted(excepted - failed_ids)
    if checks_that_did_not_fail:
        raise PromptgenError(
            "cannot except validation check(s) that did not fail: "
            + ", ".join(checks_that_did_not_fail)
        )
    unaccepted = [check.id for check in report.errors if check.id not in excepted]
    if unaccepted:
        raise PromptgenError(
            "cannot assemble an invalid Prompt Package; failed checks: "
            + ", ".join(unaccepted)
        )
    try:
        return _build_assembly_unchecked(
            report,
            variable_assignments=variable_assignments,
        )
    except PromptgenError:
        raise
    except (AttributeError, IndexError, KeyError, TypeError) as exc:
        raise PromptgenError(
            f"Prompt Package cannot be structurally assembled: {exc}"
        ) from exc


def assemble_package(
    paths: PackagePaths,
    *,
    schema_path: Path | None = None,
    variable_assignments: list[str] | None = None,
) -> tuple[ValidationReport, dict[str, Any], bytes]:
    """Validate, assemble, and canonicalize one package."""

    report = validate_package(
        paths,
        schema_path=schema_path,
    )
    assembled = build_assembly(report, variable_assignments=variable_assignments)
    return report, assembled, canonical_json_bytes(assembled)
