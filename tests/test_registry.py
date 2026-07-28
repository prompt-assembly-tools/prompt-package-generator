from __future__ import annotations

import hashlib
import json
import re
import unittest
from pathlib import Path
from typing import Any, Iterator

import rfc8785
import yaml
from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "test-registry.yaml"
POLICY_PATH = ROOT / "policies/code-quality-policy.yaml"
SCHEMA_PATH = ROOT / "schemas/test-registry.schema.json"
EXAMPLE_PATH = ROOT / "examples/test-registry.yaml"
UNITTEST_TRIGGER = re.compile(
    r"^python -m unittest tests\."
    r"(?P<test_id>[A-Za-z_][A-Za-z0-9_]*"
    r"(?:\.[A-Za-z_][A-Za-z0-9_]*){2})$"
)
ROLE_OR_CONTEXT_ID = re.compile(r"^(?:ROLE|CTX)-[A-Z0-9][A-Z0-9._-]*$")

RETAINED_MANUAL_TEST_IDS = {
    "TEST-MANUAL-FUNCTIONAL-RELEASE-ACCEPTANCE",
    "TEST-MANUAL-GENERATIVE-ROBUSTNESS-REVIEW",
    "TEST-MANUAL-DATA-RECOVERY-REVIEW",
    "TEST-MANUAL-CONCURRENCY-OPERATIONS-REVIEW",
    "TEST-RELEASE-CI-MATRIX-COMPATIBILITY",
    "TEST-MANUAL-SECURITY-THREAT-REVIEW",
    "TEST-RELEASE-ONLINE-DEPENDENCY-AUDIT",
    "TEST-MANUAL-PRIVACY-REVIEW",
    "TEST-RELEASE-PRIVATE-PUBLICATION-BOUNDARY",
    "TEST-MANUAL-LICENSE-NOTICES-REVIEW",
}


def load_yaml(path: Path) -> dict[str, Any]:
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise AssertionError(f"{path} must contain a mapping")
    return value


def policy_categories(policy: dict[str, Any]) -> set[str]:
    return {
        category_id
        for group in policy["test_taxonomy"]["groups"].values()
        for category_id in group["categories"]
    }


def iter_test_cases(suite: unittest.TestSuite) -> Iterator[unittest.TestCase]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from iter_test_cases(item)
        else:
            if not isinstance(item, unittest.TestCase):
                raise AssertionError(f"unexpected discovery item: {item!r}")
            yield item


def discovered_unittest_ids() -> set[str]:
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    return {case.id() for case in iter_test_cases(suite)}


class RegistryContractTests(unittest.TestCase):
    def test_root_registry_validates_and_matches_unittests_bidirectionally(
        self,
    ) -> None:
        registry = load_yaml(REGISTRY_PATH)
        policy = load_yaml(POLICY_PATH)
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        errors = sorted(
            Draft202012Validator(
                schema, format_checker=FormatChecker()
            ).iter_errors(registry),
            key=lambda error: list(error.absolute_path),
        )
        self.assertEqual(
            errors,
            [],
            "\n".join(
                f"{'/'.join(map(str, error.absolute_path))}: {error.message}"
                for error in errors
            ),
        )

        canonical_policy = rfc8785.dumps(policy)
        self.assertEqual(
            registry["policy"],
            {
                "source": policy["policy"]["source"],
                "policy_id": policy["policy"]["id"],
                "version": policy["policy"]["version"],
                "sha256": (
                    "sha256:" + hashlib.sha256(canonical_policy).hexdigest()
                ),
            },
        )

        discovered = discovered_unittest_ids()
        registered: dict[str, str] = {}
        for stable_id, definition in registry["tests"].items():
            self.assertEqual(definition["identity"]["test_id"], stable_id)
            ownership = definition["ownership"]
            self.assertNotEqual(ownership["author"], ownership["reviewer"])
            for role in ownership.values():
                self.assertRegex(role, ROLE_OR_CONTEXT_ID)
            if definition["classification"]["execution_mode"] != "automated":
                continue
            trigger = definition["operation"]["execution_trigger"]
            match = UNITTEST_TRIGGER.fullmatch(trigger)
            self.assertIsNotNone(
                match,
                f"{stable_id} must name exactly one unittest method",
            )
            executable_id = match.group("test_id")
            self.assertNotIn(
                executable_id,
                registered,
                f"{executable_id} has more than one registry record",
            )
            registered[executable_id] = stable_id

            import_resolution = unittest.defaultTestLoader.loadTestsFromName(
                "tests." + executable_id
            )
            resolved_cases = list(iter_test_cases(import_resolution))
            self.assertEqual(
                len(resolved_cases),
                1,
                f"{trigger} must import-resolve to exactly one unittest method",
            )
            self.assertNotEqual(
                resolved_cases[0].__class__.__name__,
                "_FailedTest",
                f"{trigger} does not resolve from the repository root",
            )
            self.assertEqual(
                resolved_cases[0].id().removeprefix("tests."),
                executable_id,
            )

        self.assertEqual(
            set(registered),
            discovered,
            "Executable unittest methods and automated registry records drifted",
        )

    def test_applicability_and_retained_procedures_are_complete_without_exclusions(
        self,
    ) -> None:
        registry = load_yaml(REGISTRY_PATH)
        policy = load_yaml(POLICY_PATH)
        categories = policy_categories(policy)
        tests = registry["tests"]

        self.assertEqual(registry["exclusions"], {})
        self.assertEqual(set(registry["category_applicability"]), categories)
        self.assertEqual(len(categories), 68)

        reverse: dict[str, set[str]] = {category_id: set() for category_id in categories}
        for stable_id, definition in tests.items():
            for category_id in definition["classification"]["test_types"]:
                self.assertIn(category_id, categories)
                reverse[category_id].add(stable_id)

        for category_id, disposition in registry["category_applicability"].items():
            with self.subTest(category=category_id):
                self.assertEqual(disposition["status"], "applicable")
                self.assertEqual(set(disposition["test_ids"]), reverse[category_id])
                self.assertTrue(disposition["test_ids"])

        manual = {
            stable_id
            for stable_id, definition in tests.items()
            if definition["classification"]["execution_mode"] == "manual"
        }
        self.assertEqual(manual, RETAINED_MANUAL_TEST_IDS)
        for stable_id in manual:
            with self.subTest(manual_test=stable_id):
                definition = tests[stable_id]
                self.assertTrue(
                    definition["operation"]["execution_trigger"].startswith("manual:")
                )
                self.assertGreaterEqual(len(definition["execution"]["steps"]), 3)
                self.assertFalse(definition["quality"]["self_validating"])
                self.assertTrue(definition["operation"]["blocks_release"])
                self.assertIn(
                    "Dated pass/fail decision for the exact revision",
                    definition["operation"]["evidence_retained"],
                )

        first_lines = EXAMPLE_PATH.read_text(encoding="utf-8").splitlines()[:2]
        self.assertIn("ILLUSTRATIVE ONLY", " ".join(first_lines))
        self.assertNotEqual(
            load_yaml(EXAMPLE_PATH)["registry_id"],
            registry["registry_id"],
        )


if __name__ == "__main__":
    unittest.main()
