"""Canonical JSON and SHA-256 helpers.

Beta 1 uses the external :mod:`rfc8785` implementation rather than presenting
``json.dumps(sort_keys=True)`` as RFC 8785. Hash inputs are therefore portable
across supported Python versions and operating systems. Human-facing JSON may
be indented, but every identity and receipt digest is computed from
``rfc8785.dumps`` bytes.
"""

from __future__ import annotations

import hashlib
from typing import Any

from .errors import DependencyUnavailableError, PromptgenError


def canonical_json_bytes(value: Any) -> bytes:
    """Return RFC 8785 JSON Canonicalization Scheme bytes for *value*."""

    try:
        import rfc8785
    except ImportError as exc:  # pragma: no cover - exercised in minimal installs
        raise DependencyUnavailableError(
            "RFC 8785 support is unavailable. Install the 'rfc8785' dependency."
        ) from exc

    try:
        encoded = rfc8785.dumps(value)
    except RecursionError as exc:
        raise PromptgenError(
            "value cannot be canonicalized as RFC 8785 JSON: "
            "nesting exceeds the supported limit"
        ) from exc
    except (TypeError, ValueError) as exc:
        raise PromptgenError(f"value cannot be canonicalized as RFC 8785 JSON: {exc}") from exc
    return encoded if isinstance(encoded, bytes) else encoded.encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    """Return a lowercase, prefixed SHA-256 identity."""

    return f"sha256:{hashlib.sha256(value).hexdigest()}"


def canonical_sha256(value: Any) -> str:
    """Return the SHA-256 identity of an RFC 8785 JSON value."""

    return sha256_bytes(canonical_json_bytes(value))
