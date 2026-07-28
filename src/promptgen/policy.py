"""Code-quality policy loading, embedding, and consistency checks."""

from __future__ import annotations

from importlib import resources
from pathlib import Path
from typing import Any

from .canonical import canonical_sha256
from .errors import DependencyUnavailableError, PromptgenError
from .io import read_utf8

POLICY_RELATIVE_PATH = "policies/code-quality-policy.yaml"
POLICY_RESOURCE_NAME = "code-quality-policy.yaml"
POLICY_SECTION_ID = "SEC_CODE_QUALITY"


def _yaml_module() -> Any:
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - exercised in minimal installs
        raise DependencyUnavailableError(
            "YAML policy support is unavailable. Install the 'PyYAML' dependency."
        ) from exc
    return yaml


def bundled_policy_path() -> Path:
    """Return the concrete bundled policy resource path."""

    candidate = resources.files("promptgen.data").joinpath(POLICY_RESOURCE_NAME)
    path = Path(str(candidate))
    if not path.is_file():
        raise PromptgenError("the bundled authoritative code-quality policy is missing")
    return path


def load_policy(path: Path) -> dict[str, Any]:
    """Parse one YAML policy as a mapping."""

    text, _ = read_utf8(path)
    yaml = _yaml_module()
    try:
        value = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise PromptgenError(f"{path} is not valid YAML: {exc}") from exc
    if not isinstance(value, dict):
        raise PromptgenError(f"{path} must contain a YAML mapping at its root")
    return value


def policy_identity(resolved: dict[str, Any]) -> tuple[str, str, str]:
    """Read ``resolved.policy.id/version/source`` with clear diagnostics."""

    policy = resolved.get("policy")
    if not isinstance(policy, dict):
        raise PromptgenError("code-quality policy must define an object at /policy")
    policy_id = policy.get("id")
    version = policy.get("version")
    source = policy.get("source")
    for pointer, value in (
        ("/policy/id", policy_id),
        ("/policy/version", version),
        ("/policy/source", source),
    ):
        if not isinstance(value, str) or not value.strip():
            raise PromptgenError(f"code-quality policy must define a non-empty {pointer}")
    return policy_id, version, source


def policy_contract(
    mode: str,
    *,
    reason: str,
) -> dict[str, Any]:
    """Build the package's canonical ``code_policy`` object."""

    if mode not in {"not_applicable", "review_only", "change_authorized"}:
        raise PromptgenError(f"unsupported code-policy mode: {mode!r}")
    if not isinstance(reason, str) or not reason.strip():
        raise PromptgenError("a concrete code-policy applicability reason is required")
    reason = reason.strip()
    if mode == "not_applicable":
        return {
            "mode": "not_applicable",
            "applicability_reason": reason,
            "policy_id": None,
            "source": None,
            "markdown_section_id": None,
            "resolved": None,
        }

    resolved = load_policy(bundled_policy_path())
    policy_id, version, source = policy_identity(resolved)
    if source != POLICY_RELATIVE_PATH:
        raise PromptgenError(
            f"policy /policy/source must be {POLICY_RELATIVE_PATH!r}, got {source!r}"
        )
    return {
        "mode": mode,
        "applicability_reason": reason,
        "policy_id": policy_id,
        "source": {
            "path": source,
            "version": version,
            "sha256": canonical_sha256(resolved),
        },
        "markdown_section_id": POLICY_SECTION_ID,
        "resolved": resolved,
    }


def rendered_policy_yaml(resolved: dict[str, Any]) -> str:
    """Render an embedded policy deterministically for a Markdown code fence."""

    yaml = _yaml_module()
    return yaml.safe_dump(
        resolved,
        allow_unicode=True,
        default_flow_style=False,
        sort_keys=True,
        width=1000,
    ).replace("\r\n", "\n")
