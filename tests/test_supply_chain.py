from __future__ import annotations

import hashlib
import json
import re
import tomllib
import unittest
from pathlib import Path, PurePosixPath

from promptgen import __distribution_version__, __version__


ROOT = Path(__file__).resolve().parents[1]
LOCK_RECORD = re.compile(
    r"(?m)^([A-Za-z0-9][A-Za-z0-9_.-]*)==([^\s\\]+)(?P<body>(?:[ \t]*\\\r?\n(?:[ \t]+.*\r?\n?)*)?)"
)
HASH = re.compile(r"--hash=sha256:([0-9a-f]{64})(?:\s|\\|$)")
ACTION = re.compile(r"uses:\s+([^@\s]+)@([0-9a-f]{40})(?:\s|#|$)")


def normalize_package_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def parse_lock(path: Path) -> dict[str, dict[str, object]]:
    text = path.read_text(encoding="utf-8")
    records: dict[str, dict[str, object]] = {}
    for match in LOCK_RECORD.finditer(text):
        normalized = normalize_package_name(match.group(1))
        if normalized in records:
            raise AssertionError(f"duplicate package in {path}: {normalized}")
        records[normalized] = {
            "version": match.group(2),
            "hashes": HASH.findall(match.group(0)),
        }
    return records


def direct_runtime_names() -> set[str]:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    names: set[str] = set()
    for requirement in project["dependencies"]:
        match = re.match(r"[A-Za-z0-9][A-Za-z0-9_.-]*", requirement)
        if match is None:
            raise AssertionError(f"cannot parse project dependency: {requirement!r}")
        names.add(normalize_package_name(match.group(0)))
    return names


class SupplyChainContractTests(unittest.TestCase):
    def test_dependency_locks_are_exact_hashed_and_machine_neutral(self) -> None:
        for relative_path in (
            "requirements/bootstrap.lock",
            "requirements/runtime.lock",
        ):
            path = ROOT / relative_path
            text = path.read_text(encoding="utf-8")
            records = parse_lock(path)

            self.assertTrue(records, f"{relative_path} must contain pinned packages")
            self.assertNotRegex(
                text,
                r"(?im)(?:file://|https?://|^[A-Za-z]:\\|/Users/|/home/)",
                f"{relative_path} must not contain local paths or mutable URLs",
            )
            self.assertNotIn("===", text)
            for package, record in records.items():
                with self.subTest(lock=relative_path, package=package):
                    hashes = record["hashes"]
                    self.assertTrue(
                        hashes, f"{package} must have at least one SHA-256 artifact hash"
                    )
                    self.assertEqual(
                        len(hashes),
                        len(set(hashes)),
                        f"{package} repeats an artifact hash",
                    )

        runtime = parse_lock(ROOT / "requirements/runtime.lock")
        self.assertEqual(
            direct_runtime_names(),
            {"jsonschema", "pyyaml", "rfc8785"},
        )
        self.assertTrue(direct_runtime_names() <= runtime.keys())

        bootstrap_input = {
            line.split("==", 1)[0]
            for line in (ROOT / "requirements/bootstrap.in")
            .read_text(encoding="utf-8")
            .splitlines()
            if line and not line.startswith("#")
        }
        bootstrap = parse_lock(ROOT / "requirements/bootstrap.lock")
        self.assertEqual(
            {normalize_package_name(name) for name in bootstrap_input},
            {"pip", "setuptools", "wheel"},
        )
        self.assertTrue(
            {normalize_package_name(name) for name in bootstrap_input}
            <= bootstrap.keys()
        )

    def test_runtime_sbom_matches_lock_notices_and_dependency_graph(self) -> None:
        runtime = parse_lock(ROOT / "requirements/runtime.lock")
        sbom = json.loads(
            (ROOT / "supply-chain/runtime.cdx.json").read_text(encoding="utf-8")
        )
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        project = tomllib.loads(
            (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        )["project"]

        self.assertEqual(__version__, "0.1.0-beta.2")
        self.assertEqual(__distribution_version__, "0.1.0b2")
        self.assertEqual(project["version"], __distribution_version__)
        self.assertEqual(sbom["bomFormat"], "CycloneDX")
        self.assertEqual(sbom["specVersion"], "1.6")
        self.assertEqual(
            sbom["metadata"]["component"]["version"],
            __distribution_version__,
        )

        components = {
            normalize_package_name(component["name"]): component
            for component in sbom["components"]
        }
        self.assertEqual(set(components), set(runtime))
        for name, record in runtime.items():
            with self.subTest(package=name):
                component = components[name]
                self.assertEqual(component["version"], record["version"])
                self.assertEqual(component["bom-ref"], component["purl"])
                self.assertEqual(
                    component["purl"],
                    f"pkg:pypi/{name}@{record['version']}",
                )
                self.assertIn(f"| {record['version']} |", notices)
                scopes = {
                    item["value"]
                    for item in component.get("properties", [])
                    if item["name"] == "promptgen:dependency-scope"
                }
                expected_scope = (
                    "direct" if name in direct_runtime_names() else "transitive"
                )
                self.assertEqual(scopes, {expected_scope})
                self.assertTrue(
                    component.get("licenses"),
                    f"{name} must record an upstream-declared license",
                )

        root_ref = sbom["metadata"]["component"]["bom-ref"]
        component_refs = {component["bom-ref"] for component in sbom["components"]}
        dependency_nodes = {
            node["ref"]: set(node.get("dependsOn", []))
            for node in sbom["dependencies"]
        }
        self.assertEqual(set(dependency_nodes), component_refs | {root_ref})
        self.assertEqual(
            dependency_nodes[root_ref],
            {components[name]["bom-ref"] for name in direct_runtime_names()},
        )
        for ref, dependencies in dependency_nodes.items():
            with self.subTest(dependency_node=ref):
                self.assertTrue(dependencies <= component_refs)
                self.assertNotIn(ref, dependencies)

    def test_ci_uses_locked_unittest_and_pinned_advisory_controls(self) -> None:
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

        self.assertIn(
            "pip install --disable-pip-version-check --require-hashes --no-deps "
            "-r requirements/bootstrap.lock",
            workflow,
        )
        self.assertIn(
            "pip install --disable-pip-version-check --require-hashes "
            "-r requirements/runtime.lock",
            workflow,
        )
        self.assertIn(
            "pip install --disable-pip-version-check --no-build-isolation "
            "--no-deps -e .",
            workflow,
        )
        self.assertIn("python -m unittest discover -s tests -v", workflow)
        self.assertNotIn("pytest", workflow.lower())
        self.assertIn("schedule:", workflow)
        self.assertIn("inputs: requirements/runtime.lock", workflow)

        actions = ACTION.findall(workflow)
        self.assertTrue(actions, "workflow must use commit-pinned actions")
        self.assertEqual(
            [name for name, _ in actions].count("pypa/gh-action-pip-audit"),
            1,
        )
        self.assertNotRegex(workflow, r"uses:\s+[^@\s]+@(?![0-9a-f]{40}(?:\s|#|$))")

        docs = (ROOT / "docs/SUPPLY_CHAIN.md").read_text(encoding="utf-8")
        self.assertIn("online control", docs)
        self.assertIn("cannot support a “no vulnerabilities” conclusion", docs)
        self.assertIn("not a SLSA provenance attestation", docs)

    def test_source_integrity_manifest_hashes_every_declared_material(self) -> None:
        manifest = json.loads(
            (ROOT / "supply-chain/source-provenance.json").read_text(
                encoding="utf-8"
            )
        )

        self.assertEqual(manifest["document_type"], "source-integrity-manifest")
        self.assertEqual(manifest["schema_version"], "1.0")
        self.assertFalse(manifest["attestation"])
        self.assertFalse(manifest["signed"])
        self.assertEqual(manifest["hash_algorithm"], "sha256")
        self.assertEqual(
            manifest["limitations"]["claim"],
            "This is not a signed SLSA provenance attestation.",
        )
        self.assertEqual(
            {
                (entry["os"], entry["python"])
                for entry in manifest["supported_environments"]
            },
            {
                (operating_system, python)
                for operating_system in ("linux", "macos", "windows")
                for python in ("3.11", "3.12", "3.13")
            },
        )

        materials = manifest["materials"]
        paths = [material["path"] for material in materials]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertEqual(paths, sorted(paths))
        self.assertIn("test-registry.yaml", paths)
        self.assertIn("supply-chain/runtime.cdx.json", paths)
        for material in materials:
            relative = PurePosixPath(material["path"])
            with self.subTest(material=relative.as_posix()):
                self.assertFalse(relative.is_absolute())
                self.assertNotIn("..", relative.parts)
                path = ROOT.joinpath(*relative.parts)
                self.assertTrue(path.is_file())
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                self.assertEqual(material["sha256"], digest)


if __name__ == "__main__":
    unittest.main()
