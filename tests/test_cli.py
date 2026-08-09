from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import tempfile
import tomllib
import unittest
from copy import deepcopy
from pathlib import Path
from unittest import mock

from promptgen import __distribution_version__, __version__
from promptgen.assembly import assemble_package
from promptgen.canonical import canonical_json_bytes, canonical_sha256, sha256_bytes
from promptgen.cli import build_parser, main
from promptgen.io import read_json, resolve_package_paths
from promptgen.policy import load_policy, rendered_policy_yaml
from promptgen.schema import bundled_schema_path, load_schema, validate_json_schema
from promptgen.validation import EXCEPTION_ELIGIBLE_CHECK_IDS, validate_package


class PromptgenCliTests(unittest.TestCase):
    maxDiff = None

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    def run_main(self, *arguments: str) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(list(arguments))
        return code, stdout.getvalue(), stderr.getvalue()

    def init_complete(self, prompt_id: str = "example-prompt") -> Path:
        code, stdout, stderr = self.run_main(
            "init",
            prompt_id,
            "--directory",
            str(self.directory),
            "--title",
            "Example Prompt",
            "--objective",
            "Return one concise, evidence-backed answer.",
            "--code-mode",
            "not_applicable",
            "--applicability-reason",
            "The objective does not involve code or code-related artifacts.",
        )
        self.assertEqual(0, code, stderr)
        self.assertIn(f"{prompt_id}.md", stdout)
        return self.directory / prompt_id

    def configure_variables(
        self,
        prompt_id: str,
        template: str,
        variables: dict[str, object],
    ) -> Path:
        base = self.init_complete(prompt_id)
        package, _ = read_json(base.with_suffix(".json"))
        markdown_path = base.with_suffix(".md")
        markdown = markdown_path.read_text(encoding="utf-8").replace(
            "Return one concise, evidence-backed answer.",
            template,
        )
        markdown_path.write_text(markdown, encoding="utf-8", newline="\n")
        package["markdown"]["sha256"] = sha256_bytes(markdown.encode("utf-8"))
        package["context"]["variables"] = variables
        base.with_suffix(".json").write_bytes(canonical_json_bytes(package))
        return base

    def test_init_creates_a_synchronized_canonical_pair(self) -> None:
        base = self.init_complete()
        markdown_path = base.with_suffix(".md")
        json_path = base.with_suffix(".json")
        self.assertTrue(markdown_path.is_file())
        self.assertTrue(json_path.is_file())

        package, raw_json = read_json(json_path)
        markdown_bytes = markdown_path.read_bytes()
        self.assertEqual(canonical_json_bytes(package), raw_json)
        self.assertFalse(raw_json.endswith(b"\n"))
        self.assertEqual("0.1.0-beta.2", package["schema_version"])
        self.assertIn("VAL_CANONICAL_JSON", package["validation"]["required_check_ids"])
        self.assertEqual(
            list(EXCEPTION_ELIGIBLE_CHECK_IDS),
            package["validation"]["exception_eligible_check_ids"],
        )
        self.assertEqual("example-prompt.md", package["markdown"]["filename"])
        self.assertEqual(sha256_bytes(markdown_bytes), package["markdown"]["sha256"])
        self.assertEqual(
            canonical_sha256(package["input_digest"]["entries"]),
            package["input_digest"]["revision_id"],
        )
        self.assertEqual(
            {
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
            package["runtime"]["agent_budget"],
        )
        self.assertEqual("not_applicable", package["code_policy"]["mode"])
        self.assertIsNone(package["code_policy"]["resolved"])
        markdown_text = markdown_bytes.decode("utf-8")
        self.assertNotIn("[ID: SEC_CODE_QUALITY]", markdown_text)
        self.assertNotIn("Clean Code Rules", markdown_text)
        _, assembly, _ = assemble_package(resolve_package_paths(base))
        self.assertNotIn("Clean Code Rules", assembly["channels"]["instructions"])
        project = tomllib.loads(
            (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual("0.1.0-beta.2", __version__)
        self.assertEqual(__version__.replace("-beta.", "b"), __distribution_version__)
        self.assertEqual(__distribution_version__, project["project"]["version"])

        stray_policy_markdown = (
            markdown_text.rstrip()
            + "\n\n[ID: SEC_CODE_QUALITY]\n"
            + "## Code quality policy\n\n"
            + "```yaml\npolicy: {}\n```\n"
        )
        markdown_path.write_text(
            stray_policy_markdown,
            encoding="utf-8",
            newline="\n",
        )
        package["markdown"]["sha256"] = sha256_bytes(
            stray_policy_markdown.encode("utf-8")
        )
        package["markdown"]["section_ids"].append("SEC_CODE_QUALITY")
        json_path.write_bytes(canonical_json_bytes(package))
        stray_report = validate_package(resolve_package_paths(base))
        self.assertIn("VAL_CODE_POLICY", [check.id for check in stray_report.errors])

    def test_validate_accepts_completed_scaffold_and_rejects_tampering(self) -> None:
        base = self.init_complete()
        code, output, stderr = self.run_main("validate", str(base))
        self.assertEqual(0, code, output + stderr)
        self.assertIn("VALID: example-prompt", output)

        markdown_path = base.with_suffix(".md")
        markdown_path.write_text(
            markdown_path.read_text(encoding="utf-8") + "\nunauthorized change\n",
            encoding="utf-8",
            newline="\n",
        )
        code, output, _ = self.run_main("validate", str(base))
        self.assertEqual(1, code)
        self.assertIn("[FAIL] VAL_MARKDOWN_HASH", output)

        canonical_base = self.init_complete("canonical-json")
        package, _ = read_json(canonical_base.with_suffix(".json"))
        package["runtime"]["parameters"]["unsafe_integer"] = 9007199254740992
        canonical_base.with_suffix(".json").write_bytes(
            json.dumps(
                package,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
        )
        code, output, stderr = self.run_main("validate", str(canonical_base))
        self.assertEqual(1, code, output + stderr)
        self.assertIn("[FAIL] VAL_CANONICAL_JSON", output)
        self.assertIn("safe integer domain", output)

        deep_base = self.init_complete("deep-json")
        deep_json_path = deep_base.with_suffix(".json")
        original_json = deep_json_path.read_bytes()
        deep_value = (b"[" * 2000) + b"0" + (b"]" * 2000)
        deep_json_path.write_bytes(b'{"deep":' + deep_value + b"," + original_json[1:])
        code, output, stderr = self.run_main("validate", str(deep_base))
        self.assertIn(code, {1, 2}, output + stderr)
        if code == 1:
            self.assertIn("[FAIL] VAL_CANONICAL_JSON", output)
            self.assertIn("nesting exceeds the supported limit", output)
            self.assertEqual("", stderr)
        else:
            self.assertEqual("", output)
            self.assertIn("exceeds the supported JSON nesting limit", stderr)
        self.assertNotIn("Traceback", output + stderr)

    def test_validate_rejects_every_invalid_embedded_schema_location(self) -> None:
        draft = "https://json-schema.org/draft/2020-12/schema"
        cases = (
            ("runtime-input", "input_schema", {"$schema": draft, "type": "not-a-type"}),
            (
                "runtime-output",
                "output_schema",
                {
                    "$schema": "http://json-schema.org/draft-07/schema#",
                    "type": "object",
                },
            ),
            ("tool-input", "tool", {"$schema": draft, "type": "not-a-type"}),
        )
        for prompt_id, location, invalid_schema in cases:
            with self.subTest(location=location):
                base = self.init_complete(prompt_id)
                package, _ = read_json(base.with_suffix(".json"))
                if location == "tool":
                    package["runtime"]["tools"]["BROKEN_TOOL"] = {
                        "name": "Broken tool",
                        "description": "Carries an invalid embedded schema.",
                        "input_schema": invalid_schema,
                        "permission": "read_only",
                        "requires_user_approval": False,
                    }
                else:
                    package["runtime"][location] = invalid_schema
                base.with_suffix(".json").write_bytes(canonical_json_bytes(package))

                code, output, stderr = self.run_main("validate", str(base))
                self.assertEqual(1, code, output + stderr)
                self.assertIn("[FAIL] VAL_EMBEDDED_SCHEMAS", output)

    def test_init_without_objective_is_an_explicit_incomplete_scaffold(self) -> None:
        parser = build_parser()
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                parser.parse_args(
                    [
                        "init",
                        "unclassified",
                        "--objective",
                        "Return one result.",
                    ]
                )
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                parser.parse_args(
                    [
                        "init",
                        "unjustified",
                        "--objective",
                        "Return one result.",
                        "--code-mode",
                        "not_applicable",
                    ]
                )
        code, _, stderr = self.run_main(
            "init",
            "blank-reason",
            "--objective",
            "Return one result.",
            "--code-mode",
            "not_applicable",
            "--applicability-reason",
            "   ",
        )
        self.assertEqual(2, code)
        self.assertIn("concrete code-policy applicability reason", stderr)
        code, output, stderr = self.run_main(
            "init",
            "draft",
            "--directory",
            str(self.directory),
            "--code-mode",
            "not_applicable",
            "--applicability-reason",
            "The draft does not involve code or code-related artifacts.",
        )
        self.assertEqual(0, code, stderr)
        self.assertIn("unresolved objective", output)
        code, output, _ = self.run_main("validate", str(self.directory / "draft"))
        self.assertEqual(1, code)
        self.assertIn("[FAIL] VAL_COMPLETION", output)

    def test_init_refuses_overwrite_without_force(self) -> None:
        base = self.init_complete()
        original_markdown = base.with_suffix(".md").read_bytes()
        original_json = base.with_suffix(".json").read_bytes()
        code, _, stderr = self.run_main(
            "init",
            "example-prompt",
            "--directory",
            str(self.directory),
            "--objective",
            "A different objective.",
            "--code-mode",
            "not_applicable",
            "--applicability-reason",
            "The objective does not involve code or code-related artifacts.",
        )
        self.assertEqual(2, code)
        self.assertIn("refusing to overwrite", stderr)
        self.assertEqual(original_markdown, base.with_suffix(".md").read_bytes())
        self.assertEqual(original_json, base.with_suffix(".json").read_bytes())

    def test_assemble_is_byte_deterministic_and_provider_neutral(self) -> None:
        base = self.init_complete()
        paths = resolve_package_paths(base)
        _, assembly_one, bytes_one = assemble_package(paths)
        _, assembly_two, bytes_two = assemble_package(paths)
        self.assertEqual(bytes_one, bytes_two)
        self.assertEqual(canonical_json_bytes(assembly_one), bytes_one)
        self.assertEqual(assembly_one, assembly_two)
        self.assertEqual(
            {
                "instructions",
                "structured_context",
                "input_schema",
                "output_schema",
                "tools",
                "parameters",
                "resources",
            },
            set(assembly_one["channels"]),
        )
        self.assertNotIn("provider_request", assembly_one)

    def test_assemble_resolves_declared_variables_and_rejects_missing_values(self) -> None:
        base = self.init_complete("variables")
        package, _ = read_json(base.with_suffix(".json"))
        markdown_path = base.with_suffix(".md")
        markdown = markdown_path.read_text(encoding="utf-8").replace(
            "Return one concise, evidence-backed answer.",
            "Summarize {{topic}} in {{max_words}} words.",
        )
        markdown_path.write_text(markdown, encoding="utf-8", newline="\n")
        package["markdown"]["sha256"] = sha256_bytes(markdown.encode("utf-8"))
        package["context"]["variables"] = {
            "max_words": {
                "type": "integer",
                "description": "Maximum word count.",
                "required": True,
                "source": "user",
                "sensitive": False,
            },
            "topic": {
                "type": "string",
                "description": "Subject to summarize.",
                "required": True,
                "source": "user",
                "sensitive": False,
            },
        }
        base.with_suffix(".json").write_bytes(canonical_json_bytes(package))

        paths = resolve_package_paths(base)
        with self.assertRaisesRegex(Exception, "unresolved Markdown placeholder"):
            assemble_package(paths)
        _, assembled, _ = assemble_package(
            paths,
            variable_assignments=["topic=release safety", "max_words=80"],
        )
        instructions = assembled["channels"]["instructions"]
        self.assertIn("Summarize release safety in 80 words.", instructions)
        self.assertNotIn("{{topic}}", instructions)

    def test_json_variables_use_strict_json_and_canonical_rendering(self) -> None:
        base = self.configure_variables(
            "json-variable",
            "Payload: {{payload}}",
            {
                "payload": {
                    "type": "json",
                    "description": "Arbitrary JSON payload.",
                    "required": True,
                    "source": "user",
                    "sensitive": False,
                }
            },
        )
        paths = resolve_package_paths(base)
        _, assembled, _ = assemble_package(
            paths,
            variable_assignments=['payload={"b":[1,true,null],"a":"x"}'],
        )
        self.assertIn(
            'Payload: {"a":"x","b":[1,true,null]}',
            assembled["channels"]["instructions"],
        )
        _, string_assembly, _ = assemble_package(
            paths,
            variable_assignments=['payload="quoted"'],
        )
        self.assertIn(
            'Payload: "quoted"',
            string_assembly["channels"]["instructions"],
        )

        for index, raw in enumerate(("NaN", "1e999")):
            with self.subTest(raw=raw):
                code, _, stderr = self.run_main(
                    "assemble",
                    str(base),
                    "--var",
                    f"payload={raw}",
                    "--output",
                    str(self.directory / f"nonfinite-{index}.json"),
                )
                self.assertEqual(2, code)
                self.assertIn("finite", stderr.lower())

        code, _, stderr = self.run_main(
            "assemble",
            str(base),
            "--var",
            'payload={"duplicate":1,"duplicate":2}',
            "--output",
            str(self.directory / "duplicate-key.json"),
        )
        self.assertEqual(2, code)
        self.assertIn("strict finite JSON", stderr)

    def test_variable_defaults_must_match_every_declared_concrete_type(self) -> None:
        mismatches = (
            ("string", 1),
            ("integer", True),
            ("number", False),
            ("boolean", 0),
            ("object", []),
            ("array", {}),
        )
        for index, (kind, default) in enumerate(mismatches):
            with self.subTest(kind=kind):
                base = self.configure_variables(
                    f"default-{index}",
                    "Value: {{value}}",
                    {
                        "value": {
                            "type": kind,
                            "description": "Deliberately invalid default.",
                            "required": False,
                            "source": "constant",
                            "sensitive": False,
                            "default": default,
                        }
                    },
                )
                code, output, stderr = self.run_main("validate", str(base))
                self.assertEqual(1, code, output + stderr)
                self.assertIn("[FAIL] VAL_JSON_SCHEMA", output)

    def test_generated_outputs_cannot_alias_package_components(self) -> None:
        base = self.init_complete("collision")
        markdown_path = base.with_suffix(".md")
        json_path = base.with_suffix(".json")
        markdown_before = markdown_path.read_bytes()
        json_before = json_path.read_bytes()
        alias_directory = self.directory / "alias"
        alias_directory.mkdir()
        normalized_json_alias = alias_directory / ".." / json_path.name

        code, _, stderr = self.run_main(
            "assemble",
            str(base),
            "--output",
            str(markdown_path),
        )
        self.assertEqual(2, code)
        self.assertIn("must not overwrite", stderr)

        code, _, stderr = self.run_main(
            "receipt",
            str(base),
            "--output",
            str(normalized_json_alias),
        )
        self.assertEqual(2, code)
        self.assertIn("must not overwrite", stderr)
        self.assertEqual(markdown_before, markdown_path.read_bytes())
        self.assertEqual(json_before, json_path.read_bytes())

    def test_receipt_binds_exact_component_and_assembly_hashes(self) -> None:
        base = self.init_complete()
        output_path = self.directory / "receipt.json"
        created_at = "2026-07-28T12:00:00Z"
        code, output, stderr = self.run_main(
            "receipt",
            str(base),
            "--created-at",
            created_at,
            "--output",
            str(output_path),
        )
        self.assertEqual(0, code, output + stderr)
        receipt = json.loads(output_path.read_text(encoding="utf-8"))
        package, _ = read_json(base.with_suffix(".json"))
        markdown_sha = sha256_bytes(base.with_suffix(".md").read_bytes())
        json_sha = canonical_sha256(package)
        revision = sha256_bytes(f"{markdown_sha}\n{json_sha}".encode("utf-8"))
        self.assertEqual(created_at, receipt["created_at"])
        self.assertEqual(markdown_sha, receipt["markdown_sha256"])
        self.assertEqual(json_sha, receipt["json_sha256"])
        self.assertEqual(revision, receipt["package_revision_id"])
        self.assertEqual("passed", receipt["aggregate_status"])
        self.assertTrue(all(item["status"] == "passed" for item in receipt["checks"]))
        self.assertTrue(all(isinstance(item["evidence"], list) for item in receipt["checks"]))
        schema = load_schema(bundled_schema_path())
        receipt_schema = dict(schema["$defs"]["validationReceipt"])
        receipt_schema["$defs"] = schema["$defs"]
        self.assertEqual([], validate_json_schema(receipt, receipt_schema))
        self.assertEqual(canonical_json_bytes(receipt), output_path.read_bytes())

    def test_receipt_rejects_exception_records_outside_authoritative_schema(self) -> None:
        base = self.init_complete("exception-package")
        valid = {
            "id": "EXC_ONE",
            "check_id": "VAL_COMPLETION",
            "package_revision_id": "sha256:" + ("0" * 64),
            "reason": "A narrow temporary exception.",
            "scope": "This package revision only.",
            "approved_by_role": "user",
            "approved_at": "2026-07-28T12:00:00Z",
            "review_date": "2026-08-28",
            "compensating_controls": ["Manual review before use."],
            "residual_risk": "A known bounded risk remains.",
        }
        invalid_fields = (
            ("id", "bad id"),
            ("approved_by_role", "reviewer"),
            ("approved_at", "not-a-date-time"),
            ("review_date", "not-a-date"),
        )
        exception_path = self.directory / "approval-records.json"
        for field, invalid_value in invalid_fields:
            with self.subTest(field=field):
                record = dict(valid)
                record[field] = invalid_value
                exception_path.write_text(
                    json.dumps([record]),
                    encoding="utf-8",
                    newline="\n",
                )
                code, _, stderr = self.run_main(
                    "receipt",
                    str(base),
                    "--exceptions",
                    str(exception_path),
                    "--output",
                    str(self.directory / f"receipt-{field}.json"),
                )
                self.assertEqual(2, code)
                self.assertIn("$defs/validationException", stderr)

        malformed_documents = (
            ("duplicate", b'[{"id":"EXC_ONE","id":"EXC_TWO"}]', "duplicate JSON object key"),
            ("nonfinite", b"[NaN]", "non-finite JSON number"),
            ("bom", b"\xef\xbb\xbf[]", "without a byte-order mark"),
        )
        for label, content, expected in malformed_documents:
            with self.subTest(strict_json=label):
                exception_path.write_bytes(content)
                code, _, stderr = self.run_main(
                    "receipt",
                    str(base),
                    "--exceptions",
                    str(exception_path),
                    "--output",
                    str(self.directory / f"receipt-{label}.json"),
                )
                self.assertEqual(2, code)
                self.assertIn(expected, stderr)

        nonwaivable_base = self.init_complete("nonwaivable-schema")
        nonwaivable_package, _ = read_json(nonwaivable_base.with_suffix(".json"))
        nonwaivable_package["package_version"] = "not-semver"
        nonwaivable_base.with_suffix(".json").write_bytes(
            canonical_json_bytes(nonwaivable_package)
        )
        nonwaivable_report = validate_package(resolve_package_paths(nonwaivable_base))
        self.assertIn(
            "VAL_JSON_SCHEMA",
            [check.id for check in nonwaivable_report.errors],
        )
        nonwaivable_markdown_sha = sha256_bytes(
            nonwaivable_base.with_suffix(".md").read_bytes()
        )
        nonwaivable_json_sha = canonical_sha256(nonwaivable_package)
        nonwaivable_revision = sha256_bytes(
            f"{nonwaivable_markdown_sha}\n{nonwaivable_json_sha}".encode("utf-8")
        )
        nonwaivable_record = dict(valid)
        nonwaivable_record.update(
            {
                "id": "EXC_SCHEMA",
                "check_id": "VAL_JSON_SCHEMA",
                "package_revision_id": nonwaivable_revision,
            }
        )
        exception_path.write_bytes(canonical_json_bytes([nonwaivable_record]))

        code, _, stderr = self.run_main(
            "receipt",
            str(nonwaivable_base),
            "--exceptions",
            str(exception_path),
            "--output",
            str(self.directory / "nonwaivable-receipt.json"),
        )
        self.assertEqual(2, code)
        self.assertIn("VAL_JSON_SCHEMA is not exception-eligible", stderr)

        nonwaivable_destination = self.directory / "nonwaivable-published"
        nonwaivable_destination.mkdir()
        code, _, stderr = self.run_main(
            "publish",
            str(nonwaivable_base),
            str(nonwaivable_destination),
            "--exceptions",
            str(exception_path),
        )
        self.assertEqual(2, code)
        self.assertIn("VAL_JSON_SCHEMA is not exception-eligible", stderr)
        self.assertFalse((nonwaivable_destination / "nonwaivable-schema").exists())

    def test_publish_validates_then_copies_exact_two_file_bundle(self) -> None:
        base = self.init_complete("publishable")
        destination = self.directory / "published"
        destination.mkdir()
        parser = build_parser()
        for forbidden in ("--schema", "--policy"):
            with self.subTest(forbidden_publish_override=forbidden):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        parser.parse_args(
                            [
                                "publish",
                                str(base),
                                str(destination),
                                forbidden,
                                str(self.directory / "override"),
                            ]
                        )

        code, output, stderr = self.run_main(
            "publish",
            str(base),
            str(destination),
        )
        self.assertEqual(0, code, output + stderr)
        final = destination / "publishable"
        self.assertIn(f"Published {final.resolve(strict=True)}", output)
        self.assertIn("Revision sha256:", output)
        self.assertIn("Validation status: passed", output)
        self.assertEqual(
            {"publishable.md", "publishable.json"},
            {entry.name for entry in final.iterdir()},
        )
        self.assertEqual(
            base.with_suffix(".md").read_bytes(),
            (final / "publishable.md").read_bytes(),
        )
        self.assertEqual(
            base.with_suffix(".json").read_bytes(),
            (final / "publishable.json").read_bytes(),
        )

        invalid = self.init_complete("not-publishable")
        invalid.with_suffix(".md").write_text(
            invalid.with_suffix(".md").read_text(encoding="utf-8") + "\ntampered\n",
            encoding="utf-8",
            newline="\n",
        )
        code, _, stderr = self.run_main(
            "publish",
            str(invalid),
            str(destination),
        )
        self.assertEqual(2, code)
        self.assertIn("cannot publish an invalid Prompt Package", stderr)
        self.assertFalse((destination / "not-publishable").exists())

        code, _, stderr = self.run_main(
            "init",
            "excepted-publish",
            "--directory",
            str(self.directory),
            "--code-mode",
            "not_applicable",
            "--applicability-reason",
            "The draft does not involve code or code-related artifacts.",
        )
        self.assertEqual(0, code, stderr)
        excepted_base = self.directory / "excepted-publish"
        excepted_markdown_path = excepted_base.with_suffix(".md")
        excepted_json_path = excepted_base.with_suffix(".json")
        excepted_package, _ = read_json(excepted_json_path)
        template = "Payload: {{payload}}"
        markdown = excepted_markdown_path.read_text(encoding="utf-8").replace(
            "TODO: Define this Prompt Package's one primary executable objective.",
            template,
        )
        excepted_markdown_path.write_text(markdown, encoding="utf-8", newline="\n")
        excepted_package["objective"] = template
        excepted_package["markdown"]["sha256"] = sha256_bytes(markdown.encode("utf-8"))
        excepted_package["input_digest"]["entries"][0]["statement"] = template
        excepted_package["input_digest"]["revision_id"] = canonical_sha256(
            excepted_package["input_digest"]["entries"]
        )
        excepted_package["context"]["variables"] = {
            "payload": {
                "type": "json",
                "description": "Payload required to produce the real assembly.",
                "required": True,
                "source": "user",
                "sensitive": False,
            }
        }
        excepted_json_path.write_bytes(canonical_json_bytes(excepted_package))
        report = validate_package(resolve_package_paths(excepted_base))
        self.assertEqual(["VAL_COMPLETION"], [check.id for check in report.errors])
        markdown_sha = sha256_bytes(excepted_markdown_path.read_bytes())
        json_sha = canonical_sha256(excepted_package)
        revision = sha256_bytes(f"{markdown_sha}\n{json_sha}".encode("utf-8"))
        exception_path = self.directory / "publish-exceptions.json"
        exception_path.write_bytes(
            canonical_json_bytes(
                [
                    {
                        "id": "EXC_COMPLETION",
                        "check_id": "VAL_COMPLETION",
                        "package_revision_id": revision,
                        "reason": "The user approved this exact incomplete digest state.",
                        "scope": "VAL_COMPLETION for this exact revision only.",
                        "approved_by_role": "user",
                        "approved_at": "2026-07-28T12:00:00Z",
                        "review_date": "2026-08-28",
                        "compensating_controls": [
                            "Supply the required payload before publication."
                        ],
                        "residual_risk": "The approved digest remains incomplete.",
                    }
                ]
            )
        )

        code, _, stderr = self.run_main(
            "publish",
            str(excepted_base),
            str(destination),
            "--exceptions",
            str(exception_path),
        )
        self.assertEqual(2, code)
        self.assertIn("cannot be loaded, canonicalized, and assembled", stderr)
        self.assertFalse((destination / "excepted-publish").exists())

        code, output, stderr = self.run_main(
            "publish",
            str(excepted_base),
            str(destination),
            "--var",
            'payload={"approved":true}',
            "--exceptions",
            str(exception_path),
        )
        self.assertEqual(0, code, output + stderr)
        excepted_final = destination / "excepted-publish"
        self.assertIn(f"Published {excepted_final.resolve(strict=True)}", output)
        self.assertIn(f"Revision {revision}", output)
        self.assertIn("Validation status: passed_with_exceptions", output)
        self.assertEqual(
            {"excepted-publish.md", "excepted-publish.json"},
            {entry.name for entry in excepted_final.iterdir()},
        )
        self.assertEqual(
            excepted_markdown_path.read_bytes(),
            (excepted_final / "excepted-publish.md").read_bytes(),
        )
        self.assertEqual(
            excepted_json_path.read_bytes(),
            (excepted_final / "excepted-publish.json").read_bytes(),
        )

        interrupted = self.init_complete("interrupted-publish")
        with mock.patch(
            "promptgen.cli.publish_package_directory",
            side_effect=KeyboardInterrupt,
        ):
            code, output, stderr = self.run_main(
                "publish",
                str(interrupted),
                str(destination),
            )
        self.assertEqual(130, code, output + stderr)
        self.assertEqual("", output)
        self.assertIn("promptgen: interrupted", stderr)

    def test_code_related_init_embeds_and_validates_the_authoritative_policy(self) -> None:
        code, output, stderr = self.run_main(
            "init",
            "code-review",
            "--directory",
            str(self.directory),
            "--objective",
            "Review the codebase and report actionable defects.",
            "--code-mode",
            "review_only",
            "--applicability-reason",
            "The prompt requests a read-only source-code review.",
        )
        self.assertEqual(0, code, output + stderr)
        base = self.directory / "code-review"
        package, _ = read_json(base.with_suffix(".json"))
        policy = package["code_policy"]
        authoritative_policy = load_policy(
            Path(__file__).resolve().parents[1]
            / "policies"
            / "code-quality-policy.yaml"
        )
        self.assertEqual("review_only", policy["mode"])
        self.assertEqual("CQP-001", policy["policy_id"])
        self.assertEqual("1.0.0-beta.3", policy["source"]["version"])
        self.assertEqual(authoritative_policy, policy["resolved"])
        self.assertEqual(15, len(policy["resolved"]["clean_code"]["core_rules"]))
        collaboration = policy["resolved"]["agent_collaboration"]
        self.assertEqual("AGENTS.md", collaboration["target_file"]["path"])
        self.assertFalse(collaboration["target_file"]["prompt_package_artifact"])
        self.assertEqual(
            "Implement → independent review → correct → verify → integrate",
            collaboration["required_section"]["default_workflow"],
        )
        review_contract = collaboration["required_section"]["independent_review"]
        self.assertEqual(1, review_contract["default_reviewer_count"])
        self.assertEqual(2, review_contract["maximum_without_user_approval"])
        self.assertEqual(
            canonical_sha256(policy["resolved"]), policy["source"]["sha256"]
        )
        invalid_clean_code = deepcopy(package)
        invalid_clean_code["code_policy"]["resolved"]["clean_code"] = None
        schema_errors = validate_json_schema(
            invalid_clean_code,
            load_schema(bundled_schema_path()),
        )
        self.assertTrue(
            any("/code_policy/resolved/clean_code" in error for error in schema_errors),
            schema_errors,
        )
        invalid_collaboration = deepcopy(package)
        invalid_collaboration["code_policy"]["resolved"]["agent_collaboration"] = None
        collaboration_errors = validate_json_schema(
            invalid_collaboration,
            load_schema(bundled_schema_path()),
        )
        self.assertTrue(
            any(
                "/code_policy/resolved/agent_collaboration" in error
                for error in collaboration_errors
            ),
            collaboration_errors,
        )
        markdown = base.with_suffix(".md").read_text(encoding="utf-8")
        self.assertEqual(
            "[ID: SEC_CODE_QUALITY]",
            [line for line in markdown.splitlines() if line.startswith("[ID: ")][-1],
        )
        self.assertIn("must adhere to the complete\nClean Code Rules", markdown)
        self.assertIn(
            "In review_only mode, you MUST inspect the target repository root "
            "AGENTS.md",
            markdown,
        )
        self.assertIn("You MUST NOT create, edit, or delete AGENTS.md.", markdown)
        self.assertIn(
            "More than two independent reviewers MUST NOT be assigned without prior "
            "user approval.",
            markdown,
        )
        self.assertEqual(
            ["NC_AGENT_COLLABORATION"],
            package["traceability"]["requirements"]["REQ_AGENT_COLLABORATION"][
                "digest_entry_ids"
            ],
        )
        self.assertIn("Do not weaken tests merely to make them pass.", markdown)
        self.assertTrue(markdown.endswith("```\n"))
        report = validate_package(resolve_package_paths(base))
        self.assertTrue(report.ok, [check.as_dict() for check in report.errors])
        _, assembly, _ = assemble_package(resolve_package_paths(base))
        self.assertEqual(markdown, assembly["channels"]["instructions"])

        code, output, stderr = self.run_main(
            "init",
            "code-change",
            "--directory",
            str(self.directory),
            "--objective",
            "Implement one approved codebase correction.",
            "--code-mode",
            "change_authorized",
            "--applicability-reason",
            "The prompt explicitly authorizes a source-code change.",
        )
        self.assertEqual(0, code, output + stderr)
        change_base = self.directory / "code-change"
        change_package, _ = read_json(change_base.with_suffix(".json"))
        self.assertEqual("change_authorized", change_package["code_policy"]["mode"])
        change_markdown = change_base.with_suffix(".md").read_text(encoding="utf-8")
        self.assertIn(
            "In change_authorized mode, you MUST create or update AGENTS.md at "
            "the target repository root.",
            change_markdown,
        )
        self.assertIn(
            "Ask the user to adjudicate any genuine instruction conflict.",
            change_markdown,
        )
        change_markdown = (
            change_markdown.rstrip()
            + "\n\n[ID: SEC_AFTER_POLICY]\n"
            + "## Invalid section after policy\n\n"
            + "This section must make code-policy validation fail.\n"
        )
        change_base.with_suffix(".md").write_text(
            change_markdown,
            encoding="utf-8",
            newline="\n",
        )
        change_package["markdown"]["sha256"] = sha256_bytes(
            change_markdown.encode("utf-8")
        )
        change_package["markdown"]["section_ids"].append("SEC_AFTER_POLICY")
        change_base.with_suffix(".json").write_bytes(
            canonical_json_bytes(change_package)
        )
        change_report = validate_package(resolve_package_paths(change_base))
        code_policy_error = next(
            check for check in change_report.errors if check.id == "VAL_CODE_POLICY"
        )
        self.assertIn("must be the final Markdown section", code_policy_error.evidence)

        local_policy = self.directory / "policies" / "code-quality-policy.yaml"
        local_policy.parent.mkdir()
        weakened_policy = deepcopy(authoritative_policy)
        weakened_policy["clean_code"]["core_rules"][-1]["requirements"][-1] = (
            "Tests may be weakened merely to make them pass."
        )
        local_policy.write_text(
            rendered_policy_yaml(weakened_policy),
            encoding="utf-8",
            newline="\n",
        )
        parser = build_parser()
        override_attempts = [
            [
                "init",
                "blocked-policy-override",
                "--code-mode",
                "change_authorized",
                "--applicability-reason",
                "The prompt authorizes a code change.",
                "--policy",
                str(local_policy),
            ],
            ["validate", str(base), "--policy", str(local_policy)],
            ["assemble", str(base), "--policy", str(local_policy)],
            ["receipt", str(base), "--policy", str(local_policy)],
        ]
        for arguments in override_attempts:
            with self.subTest(policy_override_command=arguments[0]):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        parser.parse_args(arguments)

        local_report = validate_package(resolve_package_paths(base))
        self.assertTrue(
            local_report.ok,
            [check.as_dict() for check in local_report.errors],
        )

        weakened_markdown = markdown.replace(
            rendered_policy_yaml(authoritative_policy).rstrip(),
            rendered_policy_yaml(weakened_policy).rstrip(),
        )
        self.assertNotEqual(markdown, weakened_markdown)
        weakened_package = deepcopy(package)
        weakened_package["code_policy"]["resolved"] = weakened_policy
        weakened_package["code_policy"]["source"]["sha256"] = canonical_sha256(
            weakened_policy
        )
        weakened_package["markdown"]["sha256"] = sha256_bytes(
            weakened_markdown.encode("utf-8")
        )
        base.with_suffix(".md").write_text(
            weakened_markdown,
            encoding="utf-8",
            newline="\n",
        )
        base.with_suffix(".json").write_bytes(canonical_json_bytes(weakened_package))
        weakened_report = validate_package(resolve_package_paths(base))
        weakened_error = next(
            check for check in weakened_report.errors if check.id == "VAL_CODE_POLICY"
        )
        self.assertIn("bundled authoritative policy", weakened_error.evidence)
        blocked_root = self.directory / "blocked-weakened-policy"
        blocked_root.mkdir()
        code, _, stderr = self.run_main(
            "publish",
            str(base),
            str(blocked_root),
        )
        self.assertEqual(2, code, stderr)
        self.assertFalse((blocked_root / "code-review").exists())

        base.with_suffix(".md").write_text(markdown, encoding="utf-8", newline="\n")
        base.with_suffix(".json").write_bytes(canonical_json_bytes(package))
        local_policy.unlink()
        local_policy.parent.rmdir()

        publication_root = self.directory / "published-code-policy"
        publication_root.mkdir()
        code, output, stderr = self.run_main(
            "publish",
            str(base),
            str(publication_root),
        )
        self.assertEqual(0, code, output + stderr)
        self.assertIn("Validation status: passed", output)
        self.assertEqual(
            {"code-review.md", "code-review.json"},
            {
                entry.name
                for entry in (publication_root / "code-review").iterdir()
            },
        )

        trailing_markdown = markdown.rstrip() + "\nUnexpected trailing policy text.\n"
        base.with_suffix(".md").write_text(
            trailing_markdown,
            encoding="utf-8",
            newline="\n",
        )
        package["markdown"]["sha256"] = sha256_bytes(
            trailing_markdown.encode("utf-8")
        )
        base.with_suffix(".json").write_bytes(canonical_json_bytes(package))
        trailing_report = validate_package(resolve_package_paths(base))
        trailing_error = next(
            check for check in trailing_report.errors if check.id == "VAL_CODE_POLICY"
        )
        self.assertIn(
            "must end with its YAML code fence",
            trailing_error.evidence,
        )


class BundledAssetDriftTests(unittest.TestCase):
    """Source checkouts must not ship stale schema or policy copies."""

    repository = Path(__file__).resolve().parents[1]
    data = repository / "src" / "promptgen" / "data"

    def test_bundled_prompt_package_schema_matches_root(self) -> None:
        root = self.repository / "PROMPT_PACKAGE_SCHEMA.json"
        bundled = self.data / "prompt-package.schema.json"
        if not root.is_file():
            self.skipTest("installed distribution has no root authoring schema")
        self.assertTrue(bundled.is_file(), "bundled Prompt Package schema is missing")
        self.assertEqual(root.read_bytes(), bundled.read_bytes())

    def test_bundled_code_policy_matches_root(self) -> None:
        root = self.repository / "policies" / "code-quality-policy.yaml"
        bundled = self.data / "code-quality-policy.yaml"
        if not root.is_file():
            self.skipTest("installed distribution has no root authoring policy")
        self.assertTrue(bundled.is_file(), "bundled code-quality policy is missing")
        self.assertEqual(root.read_bytes(), bundled.read_bytes())

    def test_bundled_test_registry_schema_matches_root(self) -> None:
        root = self.repository / "schemas" / "test-registry.schema.json"
        bundled = self.data / "test-registry.schema.json"
        if not root.is_file():
            self.skipTest("installed distribution has no root test-registry schema")
        self.assertTrue(bundled.is_file(), "bundled test-registry schema is missing")
        self.assertEqual(root.read_bytes(), bundled.read_bytes())

    def test_reference_prompt_package_validates(self) -> None:
        base = self.repository / "examples" / "reference-summary"
        if not base.with_suffix(".json").is_file():
            self.skipTest("installed distribution has no repository examples")
        report = validate_package(resolve_package_paths(base))
        self.assertTrue(report.ok, [check.as_dict() for check in report.errors])


if __name__ == "__main__":
    unittest.main()
