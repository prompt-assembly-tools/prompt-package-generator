"""Cross-file, schema, traceability, policy, and completion validation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .canonical import canonical_json_bytes, canonical_sha256, sha256_bytes
from .errors import PromptgenError
from .io import PackagePaths, read_json, read_utf8
from .policy import (
    POLICY_RELATIVE_PATH,
    POLICY_SECTION_ID,
    bundled_policy_path,
    load_policy,
    policy_identity,
)
from .schema import bundled_schema_path, load_schema, validate_json_schema

SECTION_MARKER = re.compile(r"(?m)^\[ID:\s*([A-Za-z][A-Za-z0-9._-]*)\]\s*$")
POLICY_FENCE = re.compile(r"```ya?ml\s*\n(.*?)\n```", re.DOTALL | re.IGNORECASE)
ALLOWED_CHANNELS = {
    "instructions",
    "structured_context",
    "input_schema",
    "output_schema",
    "tools",
    "parameters",
    "resources",
}
MATERIAL_OPEN_STATUSES = {"UNKNOWN", "UNRESOLVED", "DECISION_REQUIRED"}
JSON_SCHEMA_2020_12 = "https://json-schema.org/draft/2020-12/schema"
EXCEPTION_ELIGIBLE_CHECK_IDS = (
    "VAL_COMPLETION",
    "VAL_INPUT_DIGEST",
    "VAL_TRACEABILITY",
)


class _CheckFailure(PromptgenError):
    pass


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise _CheckFailure(message)


@dataclass(frozen=True)
class CheckResult:
    id: str
    status: str
    evidence: str

    def as_dict(self) -> dict[str, str]:
        return {"id": self.id, "status": self.status, "evidence": self.evidence}


@dataclass
class ValidationReport:
    paths: PackagePaths
    package: dict[str, Any]
    markdown_text: str
    markdown_bytes: bytes
    json_bytes: bytes
    checks: list[CheckResult]

    @property
    def ok(self) -> bool:
        return all(check.status == "passed" for check in self.checks)

    @property
    def errors(self) -> list[CheckResult]:
        return [check for check in self.checks if check.status == "failed"]

    def by_id(self) -> dict[str, CheckResult]:
        return {check.id: check for check in self.checks}

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.ok,
            "prompt_id": self.package.get("prompt_id"),
            "components": {
                "markdown": self.paths.markdown.name,
                "json": self.paths.json.name,
            },
            "checks": [check.as_dict() for check in self.checks],
        }


def resolve_json_pointer(document: Any, pointer: str) -> Any:
    """Resolve an RFC 6901 JSON Pointer against *document*."""

    if pointer == "":
        return document
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        raise _CheckFailure(f"invalid JSON Pointer: {pointer!r}")
    current = document
    for encoded in pointer[1:].split("/"):
        token = encoded.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict):
            if token not in current:
                raise _CheckFailure(f"JSON Pointer does not resolve: {pointer}")
            current = current[token]
        elif isinstance(current, list):
            if token == "-" or not token.isdigit():
                raise _CheckFailure(f"invalid array token in JSON Pointer: {pointer}")
            index = int(token)
            if index >= len(current):
                raise _CheckFailure(f"JSON Pointer array index is out of range: {pointer}")
            current = current[index]
        else:
            raise _CheckFailure(f"JSON Pointer traverses a scalar value: {pointer}")
    return current


def markdown_section_ids(markdown: str) -> list[str]:
    ids = SECTION_MARKER.findall(markdown)
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    if duplicates:
        raise _CheckFailure("duplicate Markdown section IDs: " + ", ".join(duplicates))
    return ids


def _extract_embedded_policy(markdown: str, section_id: str) -> dict[str, Any]:
    markers = list(SECTION_MARKER.finditer(markdown))
    target_index = next(
        (index for index, match in enumerate(markers) if match.group(1) == section_id),
        None,
    )
    if target_index is None:
        raise _CheckFailure(f"Markdown is missing policy section {section_id}")
    start = markers[target_index].end()
    end = markers[target_index + 1].start() if target_index + 1 < len(markers) else len(markdown)
    section = markdown[start:end]
    fences = list(POLICY_FENCE.finditer(section))
    if len(fences) != 1:
        raise _CheckFailure(f"{section_id} must contain exactly one YAML code fence")
    fence = fences[0]
    if section[fence.end() :].strip():
        raise _CheckFailure(
            f"{section_id} must end with its YAML code fence and trailing whitespace only"
        )
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - dependency guard
        raise PromptgenError("PyYAML is required to verify the embedded policy") from exc
    try:
        value = yaml.safe_load(fence.group(1))
    except yaml.YAMLError as exc:
        raise _CheckFailure(f"embedded policy YAML is invalid: {exc}") from exc
    if not isinstance(value, dict):
        raise _CheckFailure("embedded policy YAML must resolve to an object")
    return value


def _schema_check(
    package: dict[str, Any],
    schema_path: Path | None,
) -> str:
    path = schema_path or bundled_schema_path()
    schema = load_schema(path)
    errors = validate_json_schema(package, schema)
    if errors:
        shown = errors[:20]
        suffix = f"; {len(errors) - len(shown)} more error(s)" if len(errors) > len(shown) else ""
        raise _CheckFailure("JSON Schema violations: " + " | ".join(shown) + suffix)
    return f"JSON validates against {path.name}"


def _canonical_json_check(package: dict[str, Any]) -> str:
    """Prove the complete JSON component is representable under RFC 8785."""

    canonical = canonical_json_bytes(package)
    return (
        "the complete JSON component is RFC 8785-canonicalizable as "
        f"{sha256_bytes(canonical)}"
    )


def _embedded_schemas_check(package: dict[str, Any]) -> str:
    """Validate every embedded schema explicitly as Draft 2020-12."""

    try:
        import jsonschema
    except ImportError as exc:  # pragma: no cover - dependency guard
        raise PromptgenError(
            "JSON Schema support is unavailable. Install the "
            "'jsonschema[format-nongpl]' dependency."
        ) from exc

    runtime = package.get("runtime")
    _require(isinstance(runtime, dict), "/runtime must be an object")
    candidates: list[tuple[str, Any]] = [
        ("/runtime/input_schema", runtime.get("input_schema")),
        ("/runtime/output_schema", runtime.get("output_schema")),
    ]
    tools = runtime.get("tools")
    _require(isinstance(tools, dict), "/runtime/tools must be an object")
    for tool_id in sorted(tools):
        tool = tools[tool_id]
        _require(
            isinstance(tool, dict),
            f"/runtime/tools/{tool_id} must be an object",
        )
        candidates.append(
            (f"/runtime/tools/{tool_id}/input_schema", tool.get("input_schema"))
        )

    for pointer, embedded_schema in candidates:
        _require(
            isinstance(embedded_schema, (dict, bool)),
            f"{pointer} must be a JSON Schema object or boolean",
        )
        if isinstance(embedded_schema, dict) and "$schema" in embedded_schema:
            _require(
                embedded_schema["$schema"] == JSON_SCHEMA_2020_12,
                f"{pointer}/$schema must be {JSON_SCHEMA_2020_12}",
            )
        try:
            jsonschema.Draft202012Validator.check_schema(embedded_schema)
        except jsonschema.SchemaError as exc:
            location = "/" + "/".join(str(part) for part in exc.absolute_path)
            if location == "/":
                location = "<root>"
            raise _CheckFailure(
                f"{pointer} is not a valid Draft 2020-12 schema at "
                f"{location}: {exc.message}"
            ) from exc

    tool_count = len(candidates) - 2
    return (
        "runtime input/output schemas and "
        f"{tool_count} tool input schema(s) are valid Draft 2020-12"
    )


def _identity_check(
    paths: PackagePaths,
    package: dict[str, Any],
) -> str:
    prompt_id = package.get("prompt_id")
    _require(isinstance(prompt_id, str) and bool(prompt_id), "/prompt_id must be non-empty")
    _require(paths.basename == prompt_id, "component basename must equal /prompt_id")
    markdown = package.get("markdown")
    _require(isinstance(markdown, dict), "/markdown must be an object")
    _require(
        markdown.get("filename") == paths.markdown.name == f"{prompt_id}.md",
        "/markdown/filename and physical Markdown filename must equal <prompt-id>.md",
    )
    objective = package.get("objective")
    _require(
        isinstance(objective, str) and bool(objective.strip()),
        "/objective must be one non-empty string",
    )
    runtime = package.get("runtime")
    _require(isinstance(runtime, dict), "/runtime must be an object")
    budget = runtime.get("agent_budget")
    _require(isinstance(budget, dict), "/runtime/agent_budget must be an object")
    expected_budget = {
        "max_active_delegated": 8,
        "root_counts_toward_limit": False,
        "max_active_total": 9,
        "root_only_delegation": True,
        "atomic_reservation": True,
        "release_after_confirmed_close": True,
        "persistent_work_queue": True,
    }
    mismatches = [
        key for key, expected in expected_budget.items() if budget.get(key) != expected
    ]
    _require(
        not mismatches,
        "Beta 2 agent-budget values are missing or changed: " + ", ".join(mismatches),
    )
    mode = runtime.get("execution_mode")
    if mode == "portable_logical":
        _require(
            runtime.get("provider") is None and runtime.get("model") is None,
            "portable_logical mode requires null provider and model",
        )
    elif mode == "provider_adapter":
        _require(
            isinstance(runtime.get("provider"), str)
            and bool(runtime["provider"].strip())
            and isinstance(runtime.get("model"), str)
            and bool(runtime["model"].strip()),
            "provider_adapter mode requires non-empty provider and model",
        )
    else:
        raise _CheckFailure("/runtime/execution_mode is invalid")
    return "filenames, objective, execution mode, and Beta 2 agent budget are consistent"


def _markdown_hash_check(package: dict[str, Any], markdown_bytes: bytes) -> str:
    declared = package.get("markdown", {}).get("sha256")
    actual = sha256_bytes(markdown_bytes)
    _require(declared == actual, f"Markdown digest mismatch: declared {declared!r}, actual {actual}")
    return f"Markdown bytes match {actual}"


def _markdown_sections_check(package: dict[str, Any], markdown: str) -> str:
    declared = package.get("markdown", {}).get("section_ids")
    _require(isinstance(declared, list), "/markdown/section_ids must be an array")
    parsed = markdown_section_ids(markdown)
    _require(declared == parsed, "declared Markdown section IDs must exactly equal marker order")
    return f"{len(parsed)} unique Markdown section marker(s) match the JSON index"


def _input_digest_check(package: dict[str, Any]) -> str:
    digest = package.get("input_digest")
    _require(isinstance(digest, dict), "/input_digest must be an object")
    entries = digest.get("entries")
    _require(isinstance(entries, list), "/input_digest/entries must be an array")
    actual = canonical_sha256(entries)
    _require(
        digest.get("revision_id") == actual,
        f"input digest revision mismatch: expected {actual}",
    )
    ids = [entry.get("id") for entry in entries if isinstance(entry, dict)]
    _require(len(ids) == len(entries), "every input digest entry must be an object with an ID")
    _require(len(ids) == len(set(ids)), "input digest entry IDs must be unique")
    return f"input digest revision {actual} covers {len(entries)} entry/entries"


def _assembly_pointer_check(package: dict[str, Any]) -> str:
    assembly = package.get("assembly")
    _require(isinstance(assembly, dict), "/assembly must be an object")
    _require(assembly.get("instruction_source") == "markdown", "instructions must come from Markdown")
    _require(
        assembly.get("placeholder_pattern") == "{{variable_id}}",
        "placeholder pattern must be {{variable_id}}",
    )
    _require(
        assembly.get("unresolved_placeholder_policy") == "error",
        "unresolved placeholder policy must be error",
    )
    pointer_fields = [
        "input_schema_source",
        "output_schema_source",
        "tools_source",
        "parameters_source",
        "resources_source",
    ]
    pointers: list[str] = []
    for field in pointer_fields:
        pointer = assembly.get(field)
        _require(isinstance(pointer, str), f"/assembly/{field} must be a JSON Pointer")
        resolve_json_pointer(package, pointer)
        pointers.append(pointer)
    structured = assembly.get("structured_context_sources")
    _require(
        isinstance(structured, list) and structured,
        "/assembly/structured_context_sources must be a non-empty array",
    )
    for pointer in structured:
        _require(isinstance(pointer, str), "structured context source must be a JSON Pointer")
        resolve_json_pointer(package, pointer)
        pointers.append(pointer)
    _require(len(pointers) == len(set(pointers)), "assembly source pointers must be unique")
    return f"{len(pointers)} assembly JSON Pointer(s) resolve"


def _code_policy_check(
    package: dict[str, Any],
    markdown: str,
) -> str:
    contract = package.get("code_policy")
    _require(isinstance(contract, dict), "/code_policy must be an object")
    mode = contract.get("mode")
    reason = contract.get("applicability_reason")
    _require(isinstance(reason, str) and bool(reason.strip()), "code-policy applicability reason is required")
    governed = ("policy_id", "source", "markdown_section_id", "resolved")
    section_ids = markdown_section_ids(markdown)
    if mode == "not_applicable":
        _require(
            all(contract.get(field) is None for field in governed),
            "not_applicable mode requires null policy_id, source, markdown_section_id, and resolved",
        )
        _require(
            POLICY_SECTION_ID not in section_ids,
            "not_applicable mode prohibits a Markdown code-quality policy section",
        )
        return "code-quality policy is explicitly not applicable"
    _require(
        mode in {"review_only", "change_authorized"},
        "/code_policy/mode is invalid",
    )
    _require(contract.get("markdown_section_id") == POLICY_SECTION_ID, "invalid code-policy section ID")
    _require(
        bool(section_ids) and section_ids[-1] == POLICY_SECTION_ID,
        f"{POLICY_SECTION_ID} must be the final Markdown section",
    )
    resolved = contract.get("resolved")
    source = contract.get("source")
    _require(isinstance(resolved, dict), "/code_policy/resolved must be an object")
    _require(isinstance(source, dict), "/code_policy/source must be an object")
    policy_id, version, declared_path = policy_identity(resolved)
    _require(contract.get("policy_id") == policy_id == "CQP-001", "policy ID does not match CQP-001")
    _require(source.get("version") == version, "policy source version differs from resolved.policy.version")
    _require(source.get("path") == declared_path == POLICY_RELATIVE_PATH, "policy source path mismatch")
    actual_digest = canonical_sha256(resolved)
    _require(source.get("sha256") == actual_digest, f"resolved policy digest must be {actual_digest}")
    source_policy = load_policy(bundled_policy_path())
    _require(
        source_policy == resolved,
        "resolved policy differs from the bundled authoritative policy",
    )
    embedded = _extract_embedded_policy(markdown, POLICY_SECTION_ID)
    _require(embedded == resolved, "Markdown policy content differs from /code_policy/resolved")
    return f"{mode} embeds and matches {policy_id} {version} ({actual_digest})"


def _traceability_check(package: dict[str, Any], markdown: str) -> str:
    entries = package.get("input_digest", {}).get("entries")
    _require(isinstance(entries, list), "input digest entries are unavailable")
    digest_ids = {
        entry.get("id")
        for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("id"), str)
    }
    requirements = package.get("traceability", {}).get("requirements")
    _require(isinstance(requirements, dict) and requirements, "traceability requirements are required")
    declared_sections = set(markdown_section_ids(markdown))
    required_checks = set(package.get("validation", {}).get("required_check_ids", []))
    covered_digest_ids: set[str] = set()
    for requirement_id, record in requirements.items():
        _require(isinstance(record, dict), f"traceability record {requirement_id} must be an object")
        digest_refs = record.get("digest_entry_ids")
        section_refs = record.get("markdown_section_ids")
        pointers = record.get("json_pointers")
        channels = record.get("assembly_channels")
        checks = record.get("validation_check_ids")
        for label, values in (
            ("digest_entry_ids", digest_refs),
            ("markdown_section_ids", section_refs),
            ("json_pointers", pointers),
            ("assembly_channels", channels),
            ("validation_check_ids", checks),
        ):
            _require(
                isinstance(values, list) and values,
                f"{requirement_id}.{label} must be a non-empty array",
            )
        _require(set(digest_refs) <= digest_ids, f"{requirement_id} has an unknown digest entry")
        _require(set(section_refs) <= declared_sections, f"{requirement_id} has an unknown Markdown section")
        _require(set(channels) <= ALLOWED_CHANNELS, f"{requirement_id} has an invalid assembly channel")
        _require(set(checks) <= required_checks, f"{requirement_id} has an unknown validation check")
        for pointer in pointers:
            resolve_json_pointer(package, pointer)
        covered_digest_ids.update(digest_refs)
    _require(
        covered_digest_ids == digest_ids,
        "traceability digest coverage mismatch; uncovered="
        + ",".join(sorted(digest_ids - covered_digest_ids))
        + "; unknown="
        + ",".join(sorted(covered_digest_ids - digest_ids)),
    )
    return f"{len(requirements)} requirement(s) fully trace {len(digest_ids)} digest entry/entries"


def _completion_check(package: dict[str, Any]) -> str:
    digest = package.get("input_digest")
    _require(isinstance(digest, dict), "input digest is unavailable")
    _require(digest.get("approved") is True, "input digest is not user-approved")
    entries = digest.get("entries")
    _require(isinstance(entries, list), "input digest entries are unavailable")
    open_ids = [
        str(entry.get("id"))
        for entry in entries
        if isinstance(entry, dict) and entry.get("status") in MATERIAL_OPEN_STATUSES
    ]
    _require(not open_ids, "materially unresolved digest entries: " + ", ".join(open_ids))
    unapproved_assumptions = [
        str(entry.get("id"))
        for entry in entries
        if isinstance(entry, dict)
        and entry.get("status") == "ASSUMPTION"
        and entry.get("user_approved") is not True
    ]
    _require(
        not unapproved_assumptions,
        "unapproved assumptions: " + ", ".join(unapproved_assumptions),
    )
    return "technical completion conditions are satisfied; expert decision and final user approval remain external"


def validate_package(
    paths: PackagePaths,
    *,
    schema_path: Path | None = None,
) -> ValidationReport:
    """Run all deterministic Beta 2 validation checks."""

    markdown_text, markdown_bytes = read_utf8(paths.markdown)
    package, json_bytes = read_json(paths.json)
    checks: list[CheckResult] = []

    def run(check_id: str, action: Callable[[], str]) -> None:
        try:
            evidence = action()
        except (_CheckFailure, PromptgenError) as exc:
            checks.append(CheckResult(check_id, "failed", str(exc)))
        else:
            checks.append(CheckResult(check_id, "passed", evidence))

    run("VAL_PAIR", lambda: "both required Prompt Package components are present and readable")
    run("VAL_JSON_SCHEMA", lambda: _schema_check(package, schema_path))
    run("VAL_CANONICAL_JSON", lambda: _canonical_json_check(package))
    run("VAL_EMBEDDED_SCHEMAS", lambda: _embedded_schemas_check(package))
    run("VAL_IDENTITY", lambda: _identity_check(paths, package))
    run("VAL_MARKDOWN_HASH", lambda: _markdown_hash_check(package, markdown_bytes))
    run("VAL_MARKDOWN_SECTIONS", lambda: _markdown_sections_check(package, markdown_text))
    run("VAL_INPUT_DIGEST", lambda: _input_digest_check(package))
    run("VAL_ASSEMBLY_POINTERS", lambda: _assembly_pointer_check(package))
    run(
        "VAL_CODE_POLICY",
        lambda: _code_policy_check(
            package,
            markdown_text,
        ),
    )
    run("VAL_TRACEABILITY", lambda: _traceability_check(package, markdown_text))
    run("VAL_COMPLETION", lambda: _completion_check(package))

    checks.sort(key=lambda check: check.id)
    return ValidationReport(
        paths=paths,
        package=package,
        markdown_text=markdown_text,
        markdown_bytes=markdown_bytes,
        json_bytes=json_bytes,
        checks=checks,
    )
