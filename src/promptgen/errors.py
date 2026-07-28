"""User-facing exception types."""

from __future__ import annotations


class PromptgenError(Exception):
    """An expected operational error that should be shown without a traceback."""


class DependencyUnavailableError(PromptgenError):
    """A required standards implementation is not installed."""


class PackageValidationError(PromptgenError):
    """A package cannot be loaded far enough to produce a validation report."""
