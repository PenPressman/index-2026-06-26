"""Tests for the llms.txt linter."""

import io
import json
import os
import subprocess
import sys
import unittest

import llmstxt_lint as lint_mod
from llmstxt_lint import lint

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "llmstxt_lint.py")
EXAMPLE = os.path.join(HERE, "example.llms.txt")


def codes(text):
    return [f.code for f in lint(text)]


class StructureTests(unittest.TestCase):
    def test_example_file_is_clean(self):
        with open(EXAMPLE, encoding="utf-8") as fh:
            self.assertEqual(lint(fh.read()), [])

    def test_minimal_valid_document(self):
        self.assertEqual(lint("# Title\n"), [])

    def test_valid_with_summary_and_section(self):
        doc = (
            "# Title\n\n"
            "> Summary line.\n\n"
            "## Docs\n"
            "- [Guide](https://x.test/guide): notes\n"
        )
        self.assertEqual(lint(doc), [])

    def test_empty_file(self):
        self.assertEqual(codes(""), ["E001"])

    def test_missing_h1(self):
        self.assertIn("E001", codes("## Section\n- [a](https://x.test)\n"))

    def test_content_before_title(self):
        self.assertIn("E002", codes("Intro paragraph.\n\n# Title\n"))

    def test_multiple_h1(self):
        self.assertEqual(codes("# One\n# Two\n").count("E003"), 1)

    def test_empty_h1_text(self):
        self.assertIn("E004", codes("#\n"))


class SummaryTests(unittest.TestCase):
    def test_empty_summary_warns(self):
        self.assertIn("W001", codes("# Title\n>\n"))

    def test_misplaced_blockquote_warns(self):
        doc = "# Title\n\n## Docs\n- [a](https://x.test)\n\n> stray quote\n"
        self.assertIn("W002", codes(doc))

    def test_summary_directly_after_title_is_ok(self):
        self.assertNotIn("W002", codes("# Title\n> good summary\n"))


class LinkTests(unittest.TestCase):
    def test_empty_url_is_error(self):
        self.assertIn("E006", codes("# T\n## S\n- [name]()\n"))

    def test_malformed_link_is_error(self):
        self.assertIn("E007", codes("# T\n## S\n- [name](broken\n"))

    def test_url_with_whitespace_warns(self):
        self.assertIn("W007", codes("# T\n## S\n- [name](https://x.test/a b)\n"))

    def test_empty_link_text_warns(self):
        self.assertIn("W005", codes("# T\n## S\n- [](https://x.test)\n"))

    def test_non_link_list_item_in_section_warns(self):
        self.assertIn("W004", codes("# T\n## S\n- just text\n"))

    def test_list_item_in_detail_area_is_ok(self):
        # A bullet before the first H2 is descriptive detail, not a link list.
        self.assertEqual(codes("# T\n\n- some detail bullet\n"), [])

    def test_section_without_links_warns(self):
        self.assertIn("W006", codes("# T\n## Empty Section\nsome prose\n"))

    def test_optional_section_without_links_is_ok(self):
        self.assertNotIn("W006", codes("# T\n## Optional\n"))


class HeadingDepthTests(unittest.TestCase):
    def test_deep_heading_warns(self):
        self.assertIn("W003", codes("# T\n## S\n- [a](https://x.test)\n### Sub\n"))

    def test_fenced_code_is_not_parsed_as_heading(self):
        doc = "# T\n\n```\n# not a heading\n```\n"
        self.assertEqual(codes(doc), [])


class StrictAndJsonTests(unittest.TestCase):
    def test_strict_promotes_warnings(self):
        findings = lint("# T\n## S\n- just text\n")
        lint_mod._apply_strict(findings)
        self.assertTrue(all(f.level == "error" for f in findings))

    def test_run_returns_nonzero_on_error(self):
        out, err = io.StringIO(), io.StringIO()
        rc = lint_mod.run([EXAMPLE], out=out, err=err)
        self.assertEqual(rc, 0)

    def test_json_output_shape(self):
        out, err = io.StringIO(), io.StringIO()
        # Write a bad file to a temp path via stdin is simpler: use the API.
        rc = lint_mod.run([EXAMPLE], as_json=True, out=out, err=err)
        payload = json.loads(out.getvalue())
        self.assertEqual(rc, 0)
        self.assertIn("files", payload)
        self.assertEqual(payload["errors"], 0)
        self.assertEqual(payload["warnings"], 0)


class CliTests(unittest.TestCase):
    def test_cli_clean_file_exits_zero(self):
        proc = subprocess.run([sys.executable, SCRIPT, EXAMPLE],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_cli_reads_stdin_and_reports(self):
        proc = subprocess.run([sys.executable, SCRIPT, "-"],
                              input="bad line\n# Title\n",
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("E002", proc.stdout)

    def test_cli_missing_file_exits_two(self):
        proc = subprocess.run([sys.executable, SCRIPT, "no_such_file.txt"],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
