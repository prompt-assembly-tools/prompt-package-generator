"""Revision-bound Prompt Package validation receipt generation."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
from typing import Any

from .assembly import build_assembly
from .canonical import canonical_json_bytes, canonical_sha256, sha256_bytes
from .errors import PromptgenError
from .io import read_json_value
from .schema import bundled_schema_path, load_schema, validate_json_schema
from .validation import (
    EXCEPTION_ELIGIBLE_CHECK_IDS,
    CheckResult,
    ValidationReport,
)

RECEIPT_VERSION = "0.1.0-beta.1"
_EXCEPTION_ELIGIBLE_CHECK_ID_SET = frozenset(EXCEPTION_ELIGIBLE_CHECK_IDS)


def _raise_if_not_exception_eligible(check_id: str) -> None:
    if check_id not in _EXCEPTION_ELIGIBLE_CHECK_ID_SET:
        raise PromptgenError(
            f"check {check_id} is not exception-eligible in Beta 1; eligible checks: "
            + ", ".join(EXCEPTION_ELIGIBLE_CHECK_IDS)
        )


def _definition_schema(name: str, schema_path: Path | None) -> dict[str, Any]:
    path = schema_path or bundled_schema_path()
    root = load_schema(path)
    definitions = root.get("$defs")
    if not isinstance(definitions, dict) or name not in definitions:
        raise PromptgenError(
            f"Prompt Package schema {path} does not define $defs/{name}"
        )
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$defs": definitions,
        "$ref": f"#/$defs/{name}",
    }


def _validate_exception_records(
    records: list[dict[str, Any]],
    *,
    schema_path: Path | None,
) -> list[dict[str, Any]]:
    schema = _definition_schema("validationException", schema_path)
    seen: set[str] = set()
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise PromptgenError(f"exception index {index} must be a JSON object")
        check_id = record.get("check_id")
        if isinstance(check_id, str):
            _raise_if_not_exception_eligible(check_id)
        errors = validate_json_schema(record, schema)
        if errors:
            shown = errors[:10]
            suffix = (
                f" | {len(errors) - len(shown)} more error(s)"
                if len(errors) > len(shown)
                else ""
            )
            raise PromptgenError(
                f"exception index {index} violates $defs/validationException: "
                + " | ".join(shown)
                + suffix
            )
        record_id = record["id"]
        if record_id in seen:
            raise PromptgenError(f"duplicate exception ID: {record_id}")
        seen.add(record_id)
        if record["approved_by_role"] != "user":
            raise PromptgenError(
                f"exception {record_id} must be explicitly approved by the user role"
            )
    return records


def _timestamp(created_at: str | None) -> str:
    if created_at:
        value = created_at
    elif os.environ.get("SOURCE_DATE_EPOCH"):
        try:
            instant = dt.datetime.fromtimestamp(
                int(os.environ["SOURCE_DATE_EPOCH"]),
                tz=dt.timezone.utc,
            )
        except (ValueError, OverflowError, OSError) as exc:
            raise PromptgenError("SOURCE_DATE_EPOCH must be a valid integer timestamp") from exc
        value = instant.isoformat().replace("+00:00", "Z")
    else:
        value = dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PromptgenError("--created-at must be an ISO 8601 date-time") from exc
    if parsed.tzinfo is None:
        raise PromptgenError("--created-at must include a UTC offset or Z")
    return value


def load_exceptions(
    path: Path | None,
    *,
    schema_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Load an optional external exception array."""

    if path is None:
        return []
    value, _ = read_json_value(path)
    if not isinstance(value, list):
        raise PromptgenError("exception file must contain a JSON array")
    return _validate_exception_records(value, schema_path=schema_path)


def _receipt_checks(
    report: ValidationReport,
    exceptions: list[dict[str, Any]],
    package_revision_id: str,
) -> tuple[list[dict[str, Any]], str]:
    required_ids = report.package.get("validation", {}).get("required_check_ids", [])
    if not isinstance(required_ids, list) or not required_ids:
        raise PromptgenError("/validation/required_check_ids must be a non-empty array")
    by_id = report.by_id()
    missing_implemented = sorted(set(by_id) - set(required_ids))
    if missing_implemented:
        raise PromptgenError(
            "required validation plan omits implemented check(s): "
            + ", ".join(missing_implemented)
        )
    exceptions_by_check: dict[str, dict[str, Any]] = {}
    for record in exceptions:
        check_id = record["check_id"]
        if check_id in exceptions_by_check:
            raise PromptgenError(f"more than one exception targets check {check_id}")
        if check_id not in required_ids:
            raise PromptgenError(f"exception targets a non-required check: {check_id}")
        _raise_if_not_exception_eligible(check_id)
        if record["package_revision_id"] != package_revision_id:
            raise PromptgenError(
                f"exception {record['id']} is bound to a different package revision"
            )
        exceptions_by_check[check_id] = record

    checks: list[dict[str, Any]] = []
    for check_id in required_ids:
        source = by_id.get(check_id)
        if source is None:
            source = CheckResult(
                check_id,
                "failed",
                "the CLI has no implementation for this required validation check",
            )
        status = source.status
        item: dict[str, Any] = {
            "id": check_id,
            "status": status,
            "evidence": [source.evidence],
        }
        exception = exceptions_by_check.get(check_id)
        if exception is not None:
            if status != "failed":
                raise PromptgenError(
                    f"exception {exception['id']} targets check {check_id}, which did not fail"
                )
            item["status"] = "excepted"
            item["exception_id"] = exception["id"]
        checks.append(item)

    statuses = {item["status"] for item in checks}
    if "failed" in statuses:
        aggregate = "failed"
    elif "excepted" in statuses:
        aggregate = "passed_with_exceptions"
    else:
        aggregate = "passed"
    return checks, aggregate


def build_receipt(
    report: ValidationReport,
    *,
    variable_assignments: list[str] | None = None,
    exceptions: list[dict[str, Any]] | None = None,
    created_at: str | None = None,
    schema_path: Path | None = None,
) -> dict[str, Any]:
    """Create the external Beta 1 validation receipt.

    Assembly can fail when a package check failed. In that case the receipt
    retains a deterministic sentinel assembly object so failed validation can
    still be evidenced without pretending a usable request was assembled.
    """

    exception_records = _validate_exception_records(
        exceptions or [],
        schema_path=schema_path,
    )
    markdown_sha256 = sha256_bytes(report.markdown_bytes)
    json_sha256 = canonical_sha256(report.package)
    package_revision_id = sha256_bytes(
        f"{markdown_sha256}\n{json_sha256}".encode("utf-8")
    )
    checks, aggregate = _receipt_checks(
        report,
        exception_records,
        package_revision_id,
    )
    excepted_check_ids = {
        item["id"] for item in checks if item["status"] == "excepted"
    }
    try:
        assembly = build_assembly(
            report,
            variable_assignments=variable_assignments,
            excepted_check_ids=excepted_check_ids,
        )
        assembly_bytes = canonical_json_bytes(assembly)
    except PromptgenError as exc:
        if aggregate != "failed":
            raise PromptgenError(
                f"cannot issue a {aggregate} receipt because the exact package "
                f"cannot be loaded, canonicalized, and assembled: {exc}"
            ) from exc
        assembly = {
            "format": "promptgen-unassembled/0.1.0-beta.1",
            "prompt_id": report.package.get("prompt_id"),
            "error": str(exc),
        }
        assembly_bytes = canonical_json_bytes(assembly)

    receipt = {
        "receipt_version": RECEIPT_VERSION,
        "created_at": _timestamp(created_at),
        "prompt_id": report.package.get("prompt_id"),
        "markdown_sha256": markdown_sha256,
        "json_sha256": json_sha256,
        "input_digest_revision_id": report.package.get("input_digest", {}).get("revision_id"),
        "package_revision_id": package_revision_id,
        "assembly_sha256": sha256_bytes(assembly_bytes),
        "checks": checks,
        "exceptions": exception_records,
        "aggregate_status": aggregate,
    }
    receipt_errors = validate_json_schema(
        receipt,
        _definition_schema("validationReceipt", schema_path),
    )
    if receipt_errors:
        raise PromptgenError(
            "generated receipt violates $defs/validationReceipt: "
            + " | ".join(receipt_errors[:20])
        )
    return receipt


def canonical_receipt_bytes(receipt: dict[str, Any]) -> bytes:
    return canonical_json_bytes(receipt)
