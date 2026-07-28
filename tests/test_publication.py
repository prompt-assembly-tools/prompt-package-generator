from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from promptgen import io as promptgen_io
from promptgen.errors import PromptgenError
from promptgen.io import publish_package_directory
from promptgen.scaffold import create_scaffold


class AtomicPublicationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.drafts = self.root / "drafts"
        self.destination = self.root / "published"
        self.drafts.mkdir()
        self.destination.mkdir()
        self.paths = create_scaffold(
            "release-candidate",
            directory=self.drafts,
            title="Release Candidate",
            objective="Return one verified result.",
            code_mode="not_applicable",
            applicability_reason=(
                "The objective does not involve code or code-related artifacts."
            ),
        )

    def staging_directories(self) -> list[Path]:
        return list(self.destination.glob(".release-candidate.publish-*"))

    def test_publish_exposes_exact_pair_in_one_new_directory(self) -> None:
        markdown_bytes = self.paths.markdown.read_bytes()
        json_bytes = self.paths.json.read_bytes()

        published = publish_package_directory(self.paths, self.destination)

        expected_directory = (self.destination / "release-candidate").resolve(
            strict=True
        )
        self.assertEqual(expected_directory, published.directory)
        self.assertEqual(
            {"release-candidate.json", "release-candidate.md"},
            {entry.name for entry in published.directory.iterdir()},
        )
        self.assertEqual(markdown_bytes, published.markdown.read_bytes())
        self.assertEqual(json_bytes, published.json.read_bytes())
        self.assertEqual([], self.staging_directories())

    def test_publish_refuses_existing_final_directory(self) -> None:
        final_directory = self.destination / "release-candidate"
        final_directory.mkdir()
        sentinel = final_directory / "keep.txt"
        sentinel.write_text("unchanged", encoding="utf-8")

        with self.assertRaisesRegex(PromptgenError, "refusing to replace"):
            publish_package_directory(self.paths, self.destination)

        self.assertEqual("unchanged", sentinel.read_text(encoding="utf-8"))
        self.assertEqual([], self.staging_directories())

    def test_publish_stops_if_source_changed_after_validation(self) -> None:
        expected_markdown = self.paths.markdown.read_bytes()
        expected_json = self.paths.json.read_bytes()
        self.paths.markdown.write_bytes(expected_markdown + b"\nchanged")

        with self.assertRaisesRegex(PromptgenError, "changed after the candidate was validated"):
            publish_package_directory(
                self.paths,
                self.destination,
                expected_markdown_bytes=expected_markdown,
                expected_json_bytes=expected_json,
            )

        self.assertFalse(os.path.lexists(self.destination / "release-candidate"))
        self.assertEqual([], self.staging_directories())

    def test_rename_failure_leaves_no_publication_or_staging_directory(self) -> None:
        with mock.patch(
            "promptgen.io.os.replace",
            side_effect=OSError("injected rename failure"),
        ):
            with self.assertRaisesRegex(PromptgenError, "required same-volume atomic"):
                publish_package_directory(self.paths, self.destination)

        self.assertFalse(os.path.lexists(self.destination / "release-candidate"))
        self.assertEqual([], self.staging_directories())

    def test_staging_failure_leaves_no_publication_or_staging_directory(self) -> None:
        original_writer = promptgen_io._write_staged_component

        def fail_after_first_component(path: Path, content: bytes) -> None:
            if path.suffix == ".json":
                raise OSError("injected staging failure")
            original_writer(path, content)

        with mock.patch(
            "promptgen.io._write_staged_component",
            side_effect=fail_after_first_component,
        ):
            with self.assertRaisesRegex(PromptgenError, "publication failed before completion"):
                publish_package_directory(self.paths, self.destination)

        self.assertFalse(os.path.lexists(self.destination / "release-candidate"))
        self.assertEqual([], self.staging_directories())

    def test_post_rename_verification_failure_rolls_back_visibility(self) -> None:
        with mock.patch(
            "promptgen.io._sync_directory",
            side_effect=[None, OSError("injected final verification failure")],
        ):
            with self.assertRaisesRegex(PromptgenError, "publication failed before completion"):
                publish_package_directory(self.paths, self.destination)

        self.assertFalse(os.path.lexists(self.destination / "release-candidate"))
        self.assertEqual([], self.staging_directories())

        with mock.patch(
            "promptgen.io._write_staged_component",
            side_effect=KeyboardInterrupt,
        ):
            with self.assertRaises(KeyboardInterrupt):
                publish_package_directory(self.paths, self.destination)

        self.assertFalse(os.path.lexists(self.destination / "release-candidate"))
        self.assertEqual([], self.staging_directories())

        with mock.patch(
            "promptgen.io._sync_directory",
            side_effect=[None, KeyboardInterrupt],
        ):
            with self.assertRaises(KeyboardInterrupt):
                publish_package_directory(self.paths, self.destination)

        self.assertFalse(os.path.lexists(self.destination / "release-candidate"))
        self.assertEqual([], self.staging_directories())


if __name__ == "__main__":
    unittest.main()
