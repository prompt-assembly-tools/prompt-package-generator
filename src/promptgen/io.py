"""Strict readers, package-path resolution, and safe atomic writers."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .errors import PackageValidationError, PromptgenError

UTF8_BOM = b"\xef\xbb\xbf"


@dataclass(frozen=True)
class PackagePaths:
    """The two files that form one Prompt Package."""

    markdown: Path
    json: Path

    @property
    def directory(self) -> Path:
        return self.json.parent

    @property
    def basename(self) -> str:
        return self.json.stem


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PackageValidationError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_non_finite(token: str) -> None:
    raise PackageValidationError(f"non-finite JSON number is prohibited: {token}")


def read_utf8(path: Path) -> tuple[str, bytes]:
    """Read strict UTF-8 without accepting a byte-order mark."""

    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise PackageValidationError(f"cannot read {path}: {exc}") from exc
    if raw.startswith(UTF8_BOM):
        raise PackageValidationError(f"{path} must be UTF-8 without a byte-order mark")
    try:
        return raw.decode("utf-8", errors="strict"), raw
    except UnicodeDecodeError as exc:
        raise PackageValidationError(f"{path} is not valid UTF-8: {exc}") from exc


def read_json_value(path: Path) -> tuple[Any, bytes]:
    """Read any strict JSON value, rejecting duplicate keys and non-finite values."""

    text, raw = read_utf8(path)
    try:
        value = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_non_finite,
        )
    except PackageValidationError:
        raise
    except RecursionError as exc:
        raise PackageValidationError(
            f"{path} exceeds the supported JSON nesting limit"
        ) from exc
    except json.JSONDecodeError as exc:
        raise PackageValidationError(
            f"{path} is not valid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"
        ) from exc
    return value, raw


def read_json(path: Path) -> tuple[dict[str, Any], bytes]:
    """Read a strict JSON object, rejecting duplicate keys and non-finite values."""

    value, raw = read_json_value(path)
    if not isinstance(value, dict):
        raise PackageValidationError(f"{path} must contain one JSON object at its root")
    return value, raw


def resolve_package_paths(target: str | os.PathLike[str]) -> PackagePaths:
    """Resolve a basename, component path, or single-package directory."""

    path = Path(target).expanduser()
    if path.is_dir():
        candidates: list[PackagePaths] = []
        for json_path in sorted(path.glob("*.json")):
            if json_path.name.lower() in {
                "prompt_package_schema.json",
                "prompt-package.schema.json",
                "test-registry.schema.json",
            }:
                continue
            markdown_path = json_path.with_suffix(".md")
            if markdown_path.is_file():
                candidates.append(PackagePaths(markdown_path, json_path))
        if not candidates:
            raise PackageValidationError(f"no <prompt-id>.md/.json pair found in {path}")
        if len(candidates) != 1:
            names = ", ".join(candidate.basename for candidate in candidates)
            raise PackageValidationError(
                f"directory contains multiple Prompt Packages ({names}); pass a basename"
            )
        return candidates[0]

    suffix = path.suffix.lower()
    if suffix in {".md", ".json"}:
        base = path.with_suffix("")
    else:
        base = path
    paths = PackagePaths(base.with_suffix(".md"), base.with_suffix(".json"))
    missing = [str(candidate) for candidate in (paths.markdown, paths.json) if not candidate.is_file()]
    if missing:
        raise PackageValidationError(f"missing Prompt Package component(s): {', '.join(missing)}")
    return paths


def _stage_file(destination: Path, content: bytes) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=destination.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return temporary


def atomic_write(path: Path, content: bytes, *, overwrite: bool = True) -> None:
    """Atomically replace one file after fully staging and syncing its content."""

    if path.exists() and not overwrite:
        raise PromptgenError(f"refusing to overwrite existing file: {path}")
    staged = _stage_file(path, content)
    try:
        os.replace(staged, path)
    except OSError as exc:
        raise PromptgenError(f"cannot atomically write {path}: {exc}") from exc
    finally:
        staged.unlink(missing_ok=True)


def atomic_write_many(
    items: Iterable[tuple[Path, bytes]],
    *,
    overwrite: bool = False,
) -> None:
    """Create or refresh a draft file set with best-effort rollback.

    Filesystems generally do not offer a cross-file atomic rename transaction.
    This helper is therefore suitable for editable draft creation only. It
    stages every component first, refuses accidental overwrites, and restores
    pre-existing bytes if a later ``os.replace`` fails. Final Prompt Package
    publication must use :func:`publish_package_directory`.
    """

    materialized = list(items)
    destinations = [path for path, _ in materialized]
    if len(set(destinations)) != len(destinations):
        raise PromptgenError("atomic write set contains a duplicate destination")
    existing = [path for path in destinations if path.exists()]
    if existing and not overwrite:
        raise PromptgenError(
            "refusing to overwrite existing file(s): " + ", ".join(str(path) for path in existing)
        )

    staged: dict[Path, Path] = {}
    backups: dict[Path, bytes] = {}
    committed: list[Path] = []
    try:
        for destination, content in materialized:
            if destination.exists():
                backups[destination] = destination.read_bytes()
            staged[destination] = _stage_file(destination, content)
        for destination, _ in materialized:
            os.replace(staged[destination], destination)
            committed.append(destination)
    except BaseException as exc:
        rollback_errors: list[str] = []
        for destination in reversed(committed):
            try:
                if destination in backups:
                    restore = _stage_file(destination, backups[destination])
                    os.replace(restore, destination)
                else:
                    destination.unlink(missing_ok=True)
            except OSError as rollback_exc:
                rollback_errors.append(f"{destination}: {rollback_exc}")
        detail = f"; rollback errors: {'; '.join(rollback_errors)}" if rollback_errors else ""
        raise PromptgenError(f"could not commit Prompt Package file set: {exc}{detail}") from exc
    finally:
        for temporary in staged.values():
            temporary.unlink(missing_ok=True)


def _write_staged_component(path: Path, content: bytes) -> None:
    """Create and durably flush one file inside a private staging directory."""

    with path.open("xb") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


def _sync_directory(path: Path) -> None:
    """Best-effort directory metadata sync on platforms that expose it."""

    directory_flag = getattr(os, "O_DIRECTORY", None)
    if directory_flag is None:
        return
    descriptor = os.open(path, os.O_RDONLY | directory_flag)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _discard_staged_directory(path: Path, expected_names: set[str]) -> None:
    """Remove only the private files this module created, then the directory."""

    if not os.path.lexists(path):
        return
    if path.is_symlink() or not path.is_dir():
        raise PromptgenError(f"refusing unsafe staging cleanup: {path}")
    entries = list(path.iterdir())
    unexpected = [entry for entry in entries if entry.name not in expected_names]
    if unexpected:
        raise PromptgenError(
            "refusing to remove staging directory containing unexpected entries: "
            + ", ".join(str(entry) for entry in unexpected)
        )
    for entry in entries:
        if entry.is_dir() and not entry.is_symlink():
            raise PromptgenError(f"refusing unsafe nested staging cleanup: {entry}")
        entry.unlink(missing_ok=True)
    path.rmdir()


def publish_package_directory(
    paths: PackagePaths,
    destination_root: Path,
    *,
    expected_markdown_bytes: bytes | None = None,
    expected_json_bytes: bytes | None = None,
) -> PackagePaths:
    """Publish a verified two-file pair through one same-volume directory rename.

    The final destination is ``DESTINATION_ROOT/<prompt-id>``. It must not
    already exist. Both components are staged and verified in a private sibling
    directory before a single ``os.replace`` exposes the complete directory.
    Failure before that rename leaves no final destination.
    """

    try:
        root = destination_root.expanduser().resolve(strict=True)
    except OSError as exc:
        raise PromptgenError(f"destination directory is unavailable: {destination_root}: {exc}") from exc
    if not root.is_dir():
        raise PromptgenError(f"publication destination is not a directory: {root}")

    final_directory = root / paths.basename
    if os.path.lexists(final_directory):
        raise PromptgenError(
            "refusing to replace an existing publication directory because an "
            f"all-or-none replacement is not portable: {final_directory}"
        )

    markdown_text, markdown_bytes = read_utf8(paths.markdown)
    del markdown_text
    _, json_bytes = read_json(paths.json)
    if expected_markdown_bytes is not None and markdown_bytes != expected_markdown_bytes:
        raise PromptgenError("Markdown changed after the candidate was validated; publish stopped")
    if expected_json_bytes is not None and json_bytes != expected_json_bytes:
        raise PromptgenError("JSON changed after the candidate was validated; publish stopped")
    expected = {
        paths.markdown.name: markdown_bytes,
        paths.json.name: json_bytes,
    }
    expected_names = set(expected)
    staged_directory = Path(
        tempfile.mkdtemp(prefix=f".{paths.basename}.publish-", dir=root)
    )
    published = False

    try:
        for name, content in expected.items():
            _write_staged_component(staged_directory / name, content)

        staged_inventory = {entry.name for entry in staged_directory.iterdir()}
        if staged_inventory != expected_names:
            raise PromptgenError(
                "staged publication inventory mismatch: "
                f"expected {sorted(expected_names)}, found {sorted(staged_inventory)}"
            )
        for name, content in expected.items():
            if (staged_directory / name).read_bytes() != content:
                raise PromptgenError(f"staged publication verification failed: {name}")
        _sync_directory(staged_directory)

        try:
            os.replace(staged_directory, final_directory)
        except OSError as exc:
            raise PromptgenError(
                "destination does not support the required same-volume atomic "
                f"directory publication: {root}: {exc}"
            ) from exc
        published = True

        final_inventory = {entry.name for entry in final_directory.iterdir()}
        if final_inventory != expected_names:
            raise PromptgenError(
                "published inventory verification failed: "
                f"expected {sorted(expected_names)}, found {sorted(final_inventory)}"
            )
        for name, content in expected.items():
            if (final_directory / name).read_bytes() != content:
                raise PromptgenError(f"published component verification failed: {name}")
        _sync_directory(root)
        return PackagePaths(
            markdown=final_directory / paths.markdown.name,
            json=final_directory / paths.json.name,
        )
    except BaseException as exc:
        rollback_error: OSError | None = None
        if published and os.path.lexists(final_directory):
            try:
                os.replace(final_directory, staged_directory)
                published = False
            except OSError as rollback_exc:
                rollback_error = rollback_exc
        cleanup_error: PromptgenError | None = None
        if not published:
            try:
                _discard_staged_directory(staged_directory, expected_names)
            except PromptgenError as discard_exc:
                cleanup_error = discard_exc

        if rollback_error or cleanup_error:
            details = []
            if rollback_error:
                details.append(f"rollback failed: {rollback_error}")
            if cleanup_error:
                details.append(f"cleanup failed: {cleanup_error}")
            raise PromptgenError(
                f"publication failed: {exc}; " + "; ".join(details)
            ) from exc
        if not isinstance(exc, Exception):
            raise
        if isinstance(exc, PromptgenError):
            raise
        raise PromptgenError(f"publication failed before completion: {exc}") from exc
    finally:
        if not published and os.path.lexists(staged_directory):
            _discard_staged_directory(staged_directory, expected_names)
