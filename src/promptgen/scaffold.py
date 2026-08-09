"""Creation of synchronized Beta 2 Prompt Package scaffolds."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .canonical import canonical_json_bytes, canonical_sha256, sha256_bytes
from .errors import PromptgenError
from .io import PackagePaths, atomic_write_many
from .policy import POLICY_SECTION_ID, policy_contract, rendered_policy_yaml
from .validation import EXCEPTION_ELIGIBLE_CHECK_IDS

SCHEMA_VERSION = "0.1.0-beta.2"
DEFAULT_PACKAGE_VERSION = "0.1.0"
PROMPT_ID_PATTERN = re.compile(
    r"^(?!(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$))[A-Za-z0-9]"
    r"(?:[A-Za-z0-9._-]*[A-Za-z0-9])?$",
    re.IGNORECASE,
)

REQUIRED_CHECK_IDS = [
    "VAL_ASSEMBLY_POINTERS",
    "VAL_CANONICAL_JSON",
    "VAL_CODE_POLICY",
    "VAL_COMPLETION",
    "VAL_EMBEDDED_SCHEMAS",
    "VAL_IDENTITY",
    "VAL_INPUT_DIGEST",
    "VAL_JSON_SCHEMA",
    "VAL_MARKDOWN_HASH",
    "VAL_MARKDOWN_SECTIONS",
    "VAL_PAIR",
    "VAL_TRACEABILITY",
]


def _humanize(prompt_id: str) -> str:
    words = re.sub(r"[._-]+", " ", prompt_id).strip()
    return words[:1].upper() + words[1:] if words else prompt_id


def validate_prompt_id(prompt_id: str) -> None:
    if len(prompt_id) > 128 or not PROMPT_ID_PATTERN.fullmatch(prompt_id):
        raise PromptgenError(
            "prompt ID must be 1-128 filesystem-safe characters, start and end "
            "with an alphanumeric character, and not be a reserved Windows name"
        )


def _base_markdown(title: str, objective: str) -> tuple[list[str], str]:
    section_ids = [
        "SEC_ROLE",
        "SEC_OBJECTIVE",
        "SEC_CONTEXT",
        "SEC_INPUTS",
        "SEC_OUTPUT",
        "SEC_CONSTRAINTS",
        "SEC_REQUIRED_PROCESS",
        "SEC_AGENT_BUDGET",
    ]
    markdown = f"""# {title}

[ID: SEC_ROLE]
## Role

Define the most relevant model role for this package.

[ID: SEC_OBJECTIVE]
## Objective

{objective}

[ID: SEC_CONTEXT]
## Context

Add the approved environment, domain, and execution context.

[ID: SEC_INPUTS]
## Inputs

Define each input and its constraints.

[ID: SEC_OUTPUT]
## Output

Define the required output, format, and success criteria.

[ID: SEC_CONSTRAINTS]
## Constraints

List prohibited behavior, safety boundaries, and non-negotiable requirements.

[ID: SEC_REQUIRED_PROCESS]
## Required process

List observable checks, decision rules, and evidence requirements. Do not request private chain-of-thought.

[ID: SEC_AGENT_BUDGET]
## Agent budget and work assignment

Only the root orchestrator may create delegated contexts. At most eight delegated
contexts may be active simultaneously. The root does not count toward that
ceiling, so at most nine contexts may be active in total. Reserve and release
slots atomically, preserve queued work, and release a slot only after closure is
confirmed.
"""
    return section_ids, markdown


def create_scaffold(
    prompt_id: str,
    *,
    directory: Path,
    title: str | None,
    objective: str | None,
    package_version: str = DEFAULT_PACKAGE_VERSION,
    code_mode: str,
    applicability_reason: str,
    overwrite: bool = False,
) -> PackagePaths:
    """Create one synchronized Markdown/JSON scaffold."""

    validate_prompt_id(prompt_id)
    title_value = title.strip() if title and title.strip() else _humanize(prompt_id)
    supplied_objective = bool(objective and objective.strip())
    objective_value = (
        objective.strip()
        if supplied_objective
        else "TODO: Define this Prompt Package's one primary executable objective."
    )
    code_policy = policy_contract(
        code_mode,
        reason=applicability_reason,
    )

    section_ids, markdown = _base_markdown(title_value, objective_value)
    if code_mode != "not_applicable":
        if code_mode == "change_authorized":
            agents_md_instruction = (
                "In change_authorized mode, you MUST create or update AGENTS.md at "
                "the target repository root. Merge the required Agent Collaboration "
                "and Review section without duplicating equivalent policy or deleting "
                "or weakening unrelated or stricter instructions. Ask the user to "
                "adjudicate any genuine instruction conflict."
            )
        else:
            agents_md_instruction = (
                "In review_only mode, you MUST inspect the target repository root "
                "AGENTS.md and report missing, weakened, duplicated, or conflicting "
                "requirements. You MUST NOT create, edit, or delete AGENTS.md."
            )
        section_ids.append(POLICY_SECTION_ID)
        markdown += f"""

[ID: {POLICY_SECTION_ID}]
## Code quality policy

Apply the complete resolved code-quality policy below.
Any code produced or modified under this prompt must adhere to the complete
Clean Code Rules in this policy. In review_only mode, assess adherence and
report deviations without modifying the code.

{agents_md_instruction}

```yaml
{rendered_policy_yaml(code_policy["resolved"]).rstrip()}
```
"""
    markdown = markdown.replace("\r\n", "\n").rstrip() + "\n"
    markdown_bytes = markdown.encode("utf-8")

    digest_entries: list[dict[str, Any]] = [
        {
            "id": "AX_OBJECTIVE",
            "category": "AXIOM_GROUND_TRUTH",
            "status": "CONFIRMED" if supplied_objective else "UNKNOWN",
            "statement": objective_value,
            "source": (
                "promptgen init --objective"
                if supplied_objective
                else "promptgen init scaffold placeholder"
            ),
            "user_approved": supplied_objective,
        },
        {
            "id": "NC_AGENT_BUDGET",
            "category": "NEGATIVE_CONSTRAINT",
            "status": "CONFIRMED",
                "statement": (
                    "Only the root delegates; no more than eight delegated and nine total "
                    "contexts are active; slots are atomically reserved and released "
                    "after closure."
            ),
            "source": "Beta 2 approved specification",
            "user_approved": True,
        },
    ]
    if code_mode != "not_applicable":
        digest_entries.extend(
            [
                {
                    "id": "NC_CODE_QUALITY",
                    "category": "NEGATIVE_CONSTRAINT",
                    "status": "CONFIRMED",
                    "statement": (
                        f"Apply code-quality policy {code_policy['policy_id']} "
                        f"{code_policy['source']['version']} in {code_mode} mode."
                    ),
                    "source": code_policy["source"]["path"],
                    "user_approved": True,
                },
                {
                    "id": "NC_AGENT_COLLABORATION",
                    "category": "NEGATIVE_CONSTRAINT",
                    "status": "CONFIRMED",
                    "statement": (
                        "Apply the mode-aware target-root AGENTS.md collaboration "
                        "and bounded independent-review contract."
                    ),
                    "source": code_policy["source"]["path"],
                    "user_approved": True,
                },
            ]
        )

    requirements: dict[str, Any] = {
        "REQ_OBJECTIVE": {
            "digest_entry_ids": ["AX_OBJECTIVE"],
            "markdown_section_ids": ["SEC_OBJECTIVE"],
            "json_pointers": ["/objective"],
            "assembly_channels": ["instructions", "structured_context"],
            "validation_check_ids": ["VAL_COMPLETION", "VAL_TRACEABILITY"],
        },
        "REQ_AGENT_BUDGET": {
            "digest_entry_ids": ["NC_AGENT_BUDGET"],
            "markdown_section_ids": ["SEC_AGENT_BUDGET"],
            "json_pointers": ["/runtime/agent_budget"],
            "assembly_channels": ["instructions", "structured_context"],
            "validation_check_ids": ["VAL_TRACEABILITY"],
        },
    }
    if code_mode != "not_applicable":
        requirements["REQ_CODE_QUALITY"] = {
            "digest_entry_ids": ["NC_CODE_QUALITY"],
            "markdown_section_ids": [POLICY_SECTION_ID],
            "json_pointers": ["/code_policy"],
            "assembly_channels": ["instructions", "structured_context"],
            "validation_check_ids": ["VAL_CODE_POLICY", "VAL_TRACEABILITY"],
        }
        requirements["REQ_AGENT_COLLABORATION"] = {
            "digest_entry_ids": ["NC_AGENT_COLLABORATION"],
            "markdown_section_ids": [POLICY_SECTION_ID],
            "json_pointers": ["/code_policy/resolved/agent_collaboration"],
            "assembly_channels": ["instructions", "structured_context"],
            "validation_check_ids": ["VAL_CODE_POLICY", "VAL_TRACEABILITY"],
        }

    package: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "prompt_id": prompt_id,
        "package_version": package_version,
        "title": title_value,
        "objective": objective_value,
        "markdown": {
            "filename": f"{prompt_id}.md",
            "sha256": sha256_bytes(markdown_bytes),
            "section_ids": section_ids,
        },
        "input_digest": {
            "revision_id": canonical_sha256(digest_entries),
            "approved": supplied_objective,
            "entries": digest_entries,
        },
        "context": {
            "variables": {},
            "examples": [],
            "resources": {},
        },
        "runtime": {
            "execution_mode": "portable_logical",
            "provider": None,
            "model": None,
            "parameters": {},
            "tools": {},
            "input_schema": {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "type": "object",
                "additionalProperties": True,
            },
            "output_schema": {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "type": "object",
                "additionalProperties": True,
            },
            "agent_budget": {
                "max_active_delegated": 8,
                "root_counts_toward_limit": False,
                "max_active_total": 9,
                "root_only_delegation": True,
                "atomic_reservation": True,
                "release_after_confirmed_close": True,
                "persistent_work_queue": True,
                "max_attempts_per_item": 2,
                "max_no_progress_replacements": 1,
            },
        },
        "assembly": {
            "spec_version": SCHEMA_VERSION,
            "instruction_source": "markdown",
            "structured_context_sources": [
                "/objective",
                "/input_digest",
                "/context",
                "/runtime/agent_budget",
                "/code_policy",
                "/traceability/requirements",
            ],
            "input_schema_source": "/runtime/input_schema",
            "output_schema_source": "/runtime/output_schema",
            "tools_source": "/runtime/tools",
            "parameters_source": "/runtime/parameters",
            "resources_source": "/context/resources",
            "placeholder_pattern": "{{variable_id}}",
            "unresolved_placeholder_policy": "error",
        },
        "code_policy": code_policy,
        "traceability": {"requirements": requirements},
        "validation": {
            "required_check_ids": REQUIRED_CHECK_IDS,
            "exception_eligible_check_ids": list(EXCEPTION_ELIGIBLE_CHECK_IDS),
            "exception_policy": "narrow_revision_bound_user_approved",
        },
    }

    paths = PackagePaths(
        directory / f"{prompt_id}.md",
        directory / f"{prompt_id}.json",
    )
    json_bytes = canonical_json_bytes(package)
    atomic_write_many(
        [(paths.markdown, markdown_bytes), (paths.json, json_bytes)],
        overwrite=overwrite,
    )
    return paths
