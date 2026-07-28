"""Prompt Package Generator Beta 1 command-line tools."""

from __future__ import annotations

__all__ = ["__distribution_version__", "__version__"]

__version__ = "0.1.0-beta.1"
__distribution_version__ = __version__.replace("-beta.", "b")
