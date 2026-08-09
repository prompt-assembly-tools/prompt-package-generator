from __future__ import annotations

import copy
import hashlib
import json
import re
import unittest
from pathlib import Path
from typing import Any

import rfc8785
import yaml
from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
POLICY_PATH = ROOT / "policies" / "code-quality-policy.yaml"
SCHEMA_PATH = ROOT / "schemas" / "test-registry.schema.json"
EXAMPLE_PATH = ROOT / "examples" / "test-registry.yaml"

EXPECTED_GROUPS = {
    "TCG-FUNCTIONAL": ("Functional", 9),
    "TCG-BEHAVIOUR-ROBUSTNESS": ("Behaviour and Robustness", 9),
    "TCG-DATA-PERSISTENCE": ("Data and Persistence", 5),
    "TCG-CONCURRENCY-DISTRIBUTED": (
        "Concurrency and Distributed Behaviour",
        5,
    ),
    "TCG-PERFORMANCE-OPERATIONS": ("Performance and Operations", 9),
    "TCG-SECURITY": ("Security", 12),
    "TCG-PRIVACY": ("Privacy", 10),
    "TCG-STATIC-REVIEW": ("Static and Review-Based Verification", 9),
}

EXPECTED_CATEGORY_NAMES = [
    "Unit",
    "Component",
    "Contract",
    "Integration",
    "System",
    "End-to-end",
    "Acceptance",
    "Regression",
    "Smoke",
    "Positive",
    "Negative",
    "Boundary",
    "Error-path",
    "State-transition",
    "Invariant",
    "Property-based",
    "Fuzz",
    "Mutation",
    "Persistence",
    "Migration",
    "Migration rollback",
    "Backup and restore",
    "Data corruption",
    "Concurrency",
    "Race condition",
    "Ordering and duplication",
    "Idempotency",
    "Partition and consistency",
    "Performance",
    "Load",
    "Stress",
    "Soak",
    "Resource limit",
    "Fault injection",
    "Recovery",
    "Deployment",
    "Compatibility",
    "Authentication",
    "Session management",
    "Authorization",
    "Tenant isolation",
    "Injection and parser security",
    "Business-logic abuse",
    "Cryptography",
    "Secrets exposure",
    "Security configuration",
    "Supply chain",
    "Audit and detection",
    "Penetration",
    "Data inventory and lifecycle",
    "Data minimization",
    "Purpose limitation",
    "Consent and defaults",
    "Access, correction, and export",
    "Deletion",
    "Retention",
    "Logging and analytics privacy",
    "De-identification",
    "Test-data privacy",
    "Compile and type checking",
    "Linting",
    "Static security analysis",
    "Secret scanning",
    "Dependency scanning",
    "Configuration scanning",
    "Manual code review",
    "Threat-model review",
    "Privacy review",
]

EXPECTED_TEST_FIELDS = {
    "identity": {"test_id", "title", "objective"},
    "traceability": {
        "requirement_ids",
        "defect_or_incident_ids",
        "threat_ids",
        "privacy_risk_ids",
        "control_ids",
    },
    "classification": {
        "test_types",
        "test_layer",
        "priority",
        "severity_if_failed",
        "execution_mode",
    },
    "ownership": {"author", "responsible_owner", "reviewer"},
    "scope": {
        "component",
        "included_behaviour",
        "exclusions",
        "supported_versions",
        "supported_platforms",
    },
    "preconditions": {
        "initial_state",
        "dependencies",
        "identity_and_permissions",
        "configuration",
        "feature_flags",
    },
    "test_data": {
        "inputs",
        "generation_method",
        "source",
        "classification",
        "boundary_values",
        "retention_and_cleanup",
    },
    "execution": {
        "steps",
        "concurrency",
        "timing_and_timeouts",
        "random_seed",
        "repetition_count",
    },
    "oracle": {
        "expected_outputs",
        "expected_state_changes",
        "required_invariants",
        "prohibited_side_effects",
        "expected_logs_events_and_alerts",
        "expected_failure_mode",
    },
    "environment": {
        "code_version",
        "dependency_versions",
        "schema_version",
        "infrastructure_configuration",
    },
    "quality": {
        "independent",
        "repeatable",
        "self_validating",
        "maximum_duration",
        "resource_limits",
        "required_failure_diagnostics",
    },
    "cleanup": {"cleanup_steps", "cleanup_verification"},
    "operation": {
        "execution_trigger",
        "pipeline_stage",
        "evidence_retained",
        "failure_owner",
        "blocks_merge",
        "blocks_release",
        "blocks_deployment",
    },
    "exception": {
        "waiver_reason",
        "compensating_controls",
        "accountable_owner",
        "expiry_date",
    },
}

ROLE_OR_CONTEXT_ID = re.compile(r"^(ROLE|CTX)-[A-Z0-9][A-Z0-9._-]*$")


def _load_yaml(path: Path) -> dict[str, Any]:
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _load_schema() -> dict[str, Any]:
    loaded = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _categories(policy: dict[str, Any]) -> dict[str, dict[str, Any]]:
    categories: dict[str, dict[str, Any]] = {}
    for group in policy["test_taxonomy"]["groups"].values():
        for category_id, category in group["categories"].items():
            assert category_id not in categories
            categories[category_id] = category
    return categories


def _canonical_policy_digest(policy: dict[str, Any]) -> str:
    canonical = rfc8785.dumps(policy)
    return f"sha256:{hashlib.sha256(canonical).hexdigest()}"


def _schema_errors(registry: dict[str, Any]) -> list[Any]:
    schema = _load_schema()
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    return sorted(validator.iter_errors(registry), key=lambda error: list(error.path))


def _policy_errors(
    policy: dict[str, Any], registry: dict[str, Any]
) -> list[str]:
    errors: list[str] = []
    categories = _categories(policy)
    applicability = registry["category_applicability"]
    exclusions = registry["exclusions"]
    tests = registry["tests"]

    missing = set(categories) - set(applicability)
    unknown = set(applicability) - set(categories)
    if missing:
        errors.append(f"missing applicability categories: {sorted(missing)}")
    if unknown:
        errors.append(f"unknown applicability categories: {sorted(unknown)}")

    referenced_exclusions: set[str] = set()
    for category_id, disposition in applicability.items():
        if category_id not in categories:
            continue
        if disposition["status"] == "applicable":
            for test_id in disposition["test_ids"]:
                if test_id not in tests:
                    errors.append(
                        f"{category_id} references missing test {test_id}"
                    )
                elif category_id not in tests[test_id]["classification"]["test_types"]:
                    errors.append(
                        f"{test_id} does not classify itself as {category_id}"
                    )
        else:
            exclusion_id = disposition["exclusion_id"]
            referenced_exclusions.add(exclusion_id)
            if exclusion_id not in exclusions:
                errors.append(
                    f"{category_id} references missing exclusion {exclusion_id}"
                )
            elif category_id not in exclusions[exclusion_id]["category_ids"]:
                errors.append(
                    f"{exclusion_id} does not cover {category_id}"
                )

    orphan_exclusions = set(exclusions) - referenced_exclusions
    if orphan_exclusions:
        errors.append(f"orphan exclusions: {sorted(orphan_exclusions)}")

    for exclusion_id, exclusion in exclusions.items():
        if exclusion["exclusion_id"] != exclusion_id:
            errors.append(f"nested exclusion ID mismatch for {exclusion_id}")
        reverse_categories = {
            category_id
            for category_id, disposition in applicability.items()
            if disposition.get("exclusion_id") == exclusion_id
        }
        if set(exclusion["category_ids"]) != reverse_categories:
            errors.append(
                f"{exclusion_id} category_ids do not match reverse references"
            )
        if exclusion["independent_review"]["reviewer"] == exclusion["role_owner"]:
            errors.append(f"{exclusion_id} is not independently reviewed")

    for test_id, test in tests.items():
        if test["identity"]["test_id"] != test_id:
            errors.append(f"nested test ID mismatch for {test_id}")
        unknown_types = (
            set(test["classification"]["test_types"]) - set(categories)
        )
        if unknown_types:
            errors.append(
                f"{test_id} uses unknown test types: {sorted(unknown_types)}"
            )
        ownership = test["ownership"]
        for field in ("author", "responsible_owner", "reviewer"):
            if not ROLE_OR_CONTEXT_ID.fullmatch(ownership[field]):
                errors.append(f"{test_id} has invalid ownership.{field}")
        if ownership["author"] == ownership["reviewer"]:
            errors.append(f"{test_id} author and reviewer are not independent")

    return errors


def assert_policy_preserves_every_test_category() -> None:
    policy = _load_yaml(POLICY_PATH)
    groups = policy["test_taxonomy"]["groups"]

    assert list(groups) == list(EXPECTED_GROUPS)
    for group_id, (expected_name, expected_count) in EXPECTED_GROUPS.items():
        assert groups[group_id]["name"] == expected_name
        assert len(groups[group_id]["categories"]) == expected_count

    categories = _categories(policy)
    assert len(categories) == 68
    assert [category["name"] for category in categories.values()] == (
        EXPECTED_CATEGORY_NAMES
    )
    assert all(re.fullmatch(r"TC-[A-Z0-9][A-Z0-9-]*", item) for item in categories)
    assert all(category["description"].strip() for category in categories.values())


def assert_policy_preserves_every_per_test_field() -> None:
    policy = _load_yaml(POLICY_PATH)
    contract = policy["per_test_contract"]

    assert contract["all_groups_and_fields_required"] is True
    assert contract["additional_groups_or_fields_allowed"] is False
    assert set(contract["groups"]) == set(EXPECTED_TEST_FIELDS)
    for group_name, expected_fields in EXPECTED_TEST_FIELDS.items():
        assert set(contract["groups"][group_name]["fields"]) == expected_fields


def assert_policy_embedding_and_reviewer_gates_are_explicit() -> None:
    policy = _load_yaml(POLICY_PATH)

    assert policy["policy"] == {
        "id": "CQP-001",
        "version": "1.0.0-beta.3",
        "title": "Prompt Package Generator code-quality policy",
        "status": "beta",
        "source": "policies/code-quality-policy.yaml",
        "authority": (
            "This file is the single normative source for code-quality "
            "requirements embedded in generated Prompt Packages."
        ),
    }
    assert policy["integrity"]["canonicalization"] == "rfc8785"
    assert policy["package_embedding"]["required_fields"] == [
        "mode",
        "applicability_reason",
        "policy_id",
        "source",
        "markdown_section_id",
        "resolved",
    ]
    assert policy["package_embedding"]["modes"] == [
        "not_applicable",
        "review_only",
        "change_authorized",
    ]
    assert policy["package_embedding"]["markdown_append"] == {
        "section_id": "SEC_CODE_QUALITY",
        "position": "end_of_prompt",
        "content": "complete_resolved_policy",
        "applies_when": ["review_only", "change_authorized"],
    }
    collaboration = policy["agent_collaboration"]
    assert collaboration["target_file"] == {
        "path": "AGENTS.md",
        "location": "target_repository_root",
        "prompt_package_artifact": False,
    }
    assert collaboration["mode_application"]["change_authorized"]["action"] == (
        "create_or_update"
    )
    assert collaboration["mode_application"]["review_only"]["action"] == (
        "inspect_and_report"
    )
    required_section = collaboration["required_section"]
    assert required_section["default_workflow"] == (
        "Implement → independent review → correct → verify → integrate"
    )
    assert required_section["independent_review"]["default_reviewer_count"] == 1
    assert required_section["independent_review"][
        "maximum_without_user_approval"
    ] == 2
    review_requirements = required_section["independent_review"]["requirements"]
    assert any(
        "same reviewer MUST verify corrections" in item
        for item in review_requirements
    )
    assert any("More than two" in item for item in review_requirements)
    assert any(
        "MUST NOT edit the same workspace" in item
        for item in required_section["shared_context_and_workspaces"]
    )
    clean_code = policy["clean_code"]
    assert clean_code["title"] == "Clean Code Rules"
    assert clean_code["authority"] == (
        "These user-approved rules are mandatory for every code-related Prompt Package."
    )
    assert [rule["id"] for rule in clean_code["core_rules"]] == [
        f"CC-{index:02d}" for index in range(1, 16)
    ]
    assert len(clean_code["refactoring_rules"]) == 10
    assert len(clean_code["prohibited_practices"]) == 13
    assert len(clean_code["ai_context_efficiency"]) == 8
    assert len(clean_code["definition_of_done"]) == 9
    assert (
        clean_code["core_rules"][0]["requirements"][0]
        == "Do not change existing functionality unless the change is explicitly required."
    )
    assert (
        clean_code["core_rules"][-1]["requirements"][-1]
        == "Do not weaken tests merely to make them pass."
    )
    assert clean_code["definition_of_done"][-1] == (
        "The final implementation is no more complex than the problem requires."
    )
    assert _canonical_policy_digest(clean_code) == (
        "sha256:be9376702a9e342109c6464761121534bb26cc9bb3c5f9414e81249f61ca6938"
    )
    gate = policy["reviewer_gate"]
    assert gate["independence"] == {
        "implementer_must_differ_from_reviewer": True,
        "reviewer_must_be_fresh": True,
        "reviewer_is_read_only": True,
        "panel_agents_may_delegate": False,
        "default_reviewer_count": 1,
        "same_reviewer_verifies_corrections": True,
        "maximum_without_user_approval": 2,
    }
    assert gate["completion_blocked_by_open_finding"] is True
    assert gate["finding_dispositions"] == [
        "corrected",
        "user_accepted_exception",
    ]


def assert_policy_and_example_have_normalized_source_text() -> None:
    forbidden_artifacts = ("&#x20;", "â€", "â€™", "\\_", "\\#")
    for path in (POLICY_PATH, EXAMPLE_PATH):
        raw = path.read_text(encoding="utf-8")
        assert not raw.startswith("\ufeff")
        assert "\r" not in raw
        for artifact in forbidden_artifacts:
            assert artifact not in raw


def assert_registry_schema_is_valid_and_accepts_example() -> None:
    schema = _load_schema()
    registry = _load_yaml(EXAMPLE_PATH)

    Draft202012Validator.check_schema(schema)
    assert _schema_errors(registry) == []


def assert_example_is_policy_complete_and_cross_reference_clean() -> None:
    policy = _load_yaml(POLICY_PATH)
    registry = _load_yaml(EXAMPLE_PATH)

    assert registry["policy"]["source"] == policy["policy"]["source"]
    assert registry["policy"]["policy_id"] == policy["policy"]["id"]
    assert registry["policy"]["version"] == policy["policy"]["version"]
    assert _policy_errors(policy, registry) == []


def assert_example_records_the_canonical_policy_digest() -> None:
    policy = _load_yaml(POLICY_PATH)
    registry = _load_yaml(EXAMPLE_PATH)

    assert registry["policy"]["sha256"] == _canonical_policy_digest(policy)


def assert_schema_rejects_unapproved_category_exclusion() -> None:
    registry = _load_yaml(EXAMPLE_PATH)
    malformed = copy.deepcopy(registry)
    del malformed["exclusions"]["EXCLUSION-NON-RUNTIME-EXAMPLE"][
        "user_approval"
    ]

    assert _schema_errors(malformed)


def assert_schema_rejects_personal_name_as_test_owner() -> None:
    registry = _load_yaml(EXAMPLE_PATH)
    malformed = copy.deepcopy(registry)
    malformed["tests"]["TEST-POLICY-CONTRACT-001"]["ownership"][
        "author"
    ] = "Jane Example"

    assert _schema_errors(malformed)


def assert_policy_aware_validation_rejects_taxonomy_substitution() -> None:
    policy = _load_yaml(POLICY_PATH)
    registry = _load_yaml(EXAMPLE_PATH)
    malformed = copy.deepcopy(registry)
    removed = malformed["category_applicability"].pop("TC-FUNCTIONAL-UNIT")
    malformed["category_applicability"]["TC-FUNCTIONAL-UNKNOWN"] = removed

    assert _schema_errors(malformed) == []
    errors = _policy_errors(policy, malformed)
    assert any("missing applicability categories" in error for error in errors)
    assert any("unknown applicability categories" in error for error in errors)


def assert_exception_not_applicable_requires_justification() -> None:
    for field in (
        "waiver_reason",
        "compensating_controls",
        "accountable_owner",
        "expiry_date",
    ):
        registry = _load_yaml(EXAMPLE_PATH)
        malformed = copy.deepcopy(registry)
        malformed["tests"]["TEST-POLICY-CONTRACT-001"]["exception"][field] = {
            "status": "not_applicable",
            "reason": "",
        }

        assert _schema_errors(malformed), field


class PolicyContractTests(unittest.TestCase):
    def test_policy_preserves_every_test_category(self) -> None:
        assert_policy_preserves_every_test_category()

    def test_policy_preserves_every_per_test_field(self) -> None:
        assert_policy_preserves_every_per_test_field()

    def test_policy_embedding_and_reviewer_gates_are_explicit(self) -> None:
        assert_policy_embedding_and_reviewer_gates_are_explicit()

    def test_policy_and_example_have_normalized_source_text(self) -> None:
        assert_policy_and_example_have_normalized_source_text()

    def test_registry_schema_is_valid_and_accepts_example(self) -> None:
        assert_registry_schema_is_valid_and_accepts_example()

    def test_example_is_policy_complete_and_cross_reference_clean(self) -> None:
        assert_example_is_policy_complete_and_cross_reference_clean()

    def test_example_records_the_canonical_policy_digest(self) -> None:
        assert_example_records_the_canonical_policy_digest()

    def test_schema_rejects_unapproved_category_exclusion(self) -> None:
        assert_schema_rejects_unapproved_category_exclusion()

    def test_schema_rejects_personal_name_as_test_owner(self) -> None:
        assert_schema_rejects_personal_name_as_test_owner()

    def test_policy_aware_validation_rejects_taxonomy_substitution(self) -> None:
        assert_policy_aware_validation_rejects_taxonomy_substitution()

    def test_exception_not_applicable_requires_justification(self) -> None:
        assert_exception_not_applicable_requires_justification()


if __name__ == "__main__":
    unittest.main()
