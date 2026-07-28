"""Argument parsing and user-facing command behavior."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .assembly import assemble_package
from .canonical import canonical_json_bytes
from .errors import PromptgenError
from .io import (
    PackagePaths,
    atomic_write,
    publish_package_directory,
    resolve_package_paths,
)
from .receipt import build_receipt, canonical_receipt_bytes, load_exceptions
from .scaffold import create_scaffold
from .schema import bundled_schema_path
from .validation import validate_package


def _path(value: str | None) -> Path | None:
    return Path(value).expanduser() if value else None


def _add_package_options(
    parser: argparse.ArgumentParser,
    *,
    variables: bool = False,
    overrides: bool = True,
) -> None:
    parser.add_argument(
        "package",
        help="package basename, .md/.json component, or directory containing one pair",
    )
    if overrides:
        parser.add_argument(
            "--schema",
            type=Path,
            help="override the bundled Prompt Package schema",
        )
    if variables:
        parser.add_argument(
            "--var",
            action="append",
            default=[],
            metavar="NAME=VALUE",
            help="resolve a declared template variable (repeatable)",
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="promptgen",
        description=(
            "Scaffold, validate, deterministically assemble, receipt, and atomically "
            "publish two-file Prompt Packages. Beta 1 makes no model API calls."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="create a synchronized Prompt Package scaffold")
    init.add_argument("prompt_id", help="filesystem-safe Prompt Package identifier")
    init.add_argument(
        "-d",
        "--directory",
        type=Path,
        default=Path("."),
        help="destination directory (default: current directory)",
    )
    init.add_argument("--title", help="human-readable package title")
    init.add_argument("--objective", help="one primary executable objective")
    init.add_argument("--package-version", default="0.1.0")
    init.add_argument(
        "--code-mode",
        choices=("not_applicable", "review_only", "change_authorized"),
        required=True,
        help="explicitly classify code-policy applicability",
    )
    init.add_argument(
        "--applicability-reason",
        required=True,
        help="why the selected code-policy mode applies",
    )
    init.add_argument(
        "--force",
        action="store_true",
        help="replace an existing pair using staged writes and rollback protection",
    )

    validate = commands.add_parser("validate", help="validate schema and cross-file semantics")
    _add_package_options(validate)
    validate.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="emit a machine-readable validation report",
    )

    assemble = commands.add_parser(
        "assemble",
        help="emit the deterministic provider-neutral channel bundle",
    )
    _add_package_options(assemble, variables=True)
    assemble.add_argument("-o", "--output", type=Path, help="write atomically instead of stdout")

    receipt = commands.add_parser("receipt", help="create a revision-bound SHA-256 receipt")
    _add_package_options(receipt, variables=True)
    receipt.add_argument(
        "--exceptions",
        type=Path,
        help="external JSON array of narrow, user-approved exception records",
    )
    receipt.add_argument(
        "--created-at",
        help="ISO 8601 timestamp override (SOURCE_DATE_EPOCH is also supported)",
    )
    receipt.add_argument("-o", "--output", type=Path, help="write atomically instead of stdout")

    publish = commands.add_parser(
        "publish",
        help="validate and atomically publish the exact two-file package directory",
    )
    _add_package_options(publish, variables=True, overrides=False)
    publish.add_argument(
        "destination_root",
        type=Path,
        help="existing directory under which <prompt-id>/ will be published",
    )
    publish.add_argument(
        "--exceptions",
        type=Path,
        help="external JSON array of narrow, user-approved exception records",
    )
    return parser


def _write_or_print(content: bytes, output: Path | None) -> None:
    if output is None:
        sys.stdout.buffer.write(content)
        sys.stdout.buffer.write(b"\n")
        sys.stdout.buffer.flush()
    else:
        atomic_write(output, content)
        print(f"Wrote {output}")


def _normalized_path(path: Path) -> str:
    try:
        resolved = path.expanduser().resolve(strict=False)
    except OSError as exc:
        raise PromptgenError(f"cannot normalize output path {path}: {exc}") from exc
    return os.path.normcase(os.path.abspath(os.fspath(resolved)))


def _reject_component_output(output: Path | None, paths: PackagePaths) -> None:
    """Prevent generated output from replacing either package component."""

    if output is None:
        return
    output_key = _normalized_path(output)
    for component in (paths.markdown, paths.json):
        same_path = output_key == _normalized_path(component)
        if not same_path and output.exists() and component.exists():
            try:
                same_path = os.path.samefile(output, component)
            except OSError:
                same_path = False
        if same_path:
            raise PromptgenError(
                "output path must not overwrite a Prompt Package component: "
                f"{component}"
            )


def _command_init(args: argparse.Namespace) -> int:
    paths = create_scaffold(
        args.prompt_id,
        directory=args.directory,
        title=args.title,
        objective=args.objective,
        package_version=args.package_version,
        code_mode=args.code_mode,
        applicability_reason=args.applicability_reason,
        overwrite=args.force,
    )
    print(f"Created {paths.markdown}")
    print(f"Created {paths.json}")
    if args.objective is None:
        print("The scaffold contains an unresolved objective; complete it before final validation.")
    return 0


def _command_validate(args: argparse.Namespace) -> int:
    paths = resolve_package_paths(args.package)
    report = validate_package(
        paths,
        schema_path=_path(args.schema),
    )
    if args.json_output:
        _write_or_print(canonical_json_bytes(report.as_dict()), None)
    else:
        headline = "VALID" if report.ok else "INVALID"
        print(f"{headline}: {paths.basename}")
        for check in report.checks:
            marker = "PASS" if check.status == "passed" else "FAIL"
            print(f"[{marker}] {check.id}: {check.evidence}")
    return 0 if report.ok else 1


def _command_assemble(args: argparse.Namespace) -> int:
    paths = resolve_package_paths(args.package)
    _reject_component_output(args.output, paths)
    _, _, content = assemble_package(
        paths,
        schema_path=_path(args.schema),
        variable_assignments=args.var,
    )
    _write_or_print(content, args.output)
    return 0


def _command_receipt(args: argparse.Namespace) -> int:
    paths = resolve_package_paths(args.package)
    _reject_component_output(args.output, paths)
    report = validate_package(
        paths,
        schema_path=_path(args.schema),
    )
    receipt = build_receipt(
        report,
        variable_assignments=args.var,
        exceptions=load_exceptions(
            args.exceptions,
            schema_path=_path(args.schema),
        ),
        created_at=args.created_at,
        schema_path=_path(args.schema),
    )
    _write_or_print(canonical_receipt_bytes(receipt), args.output)
    return 0 if receipt["aggregate_status"] != "failed" else 1


def _command_publish(args: argparse.Namespace) -> int:
    paths = resolve_package_paths(args.package)
    authoritative_schema = bundled_schema_path()
    report = validate_package(
        paths,
        schema_path=authoritative_schema,
    )
    receipt = build_receipt(
        report,
        variable_assignments=args.var,
        exceptions=load_exceptions(
            args.exceptions,
            schema_path=authoritative_schema,
        ),
        schema_path=authoritative_schema,
    )
    status = receipt["aggregate_status"]
    if status not in {"passed", "passed_with_exceptions"}:
        failed = ", ".join(
            item["id"] for item in receipt["checks"] if item["status"] == "failed"
        )
        raise PromptgenError(
            "cannot publish an invalid Prompt Package; receipt status is failed; "
            "failed checks: "
            f"{failed}"
        )
    published = publish_package_directory(
        paths,
        args.destination_root,
        expected_markdown_bytes=report.markdown_bytes,
        expected_json_bytes=report.json_bytes,
    )
    print(f"Published {published.directory}")
    print(f"Revision {receipt['package_revision_id']}")
    print(f"Validation status: {status}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = {
        "init": _command_init,
        "validate": _command_validate,
        "assemble": _command_assemble,
        "receipt": _command_receipt,
        "publish": _command_publish,
    }[args.command]
    try:
        return command(args)
    except PromptgenError as exc:
        print(f"promptgen: error: {exc}", file=sys.stderr)
        return 2
    except RecursionError:
        print(
            "promptgen: error: input nesting exceeds the supported processing limit",
            file=sys.stderr,
        )
        return 2
    except KeyboardInterrupt:
        print("promptgen: interrupted", file=sys.stderr)
        return 130


def entrypoint() -> None:
    raise SystemExit(main())
