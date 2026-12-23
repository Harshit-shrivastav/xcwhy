import unittest

from xcwhy import parsers
from tests.fixtures import COLOURED, XCRESULT_SAMPLE


class TestNormalise(unittest.TestCase):
    def test_strip_ansi_removes_colour_codes(self):
        self.assertEqual(parsers.strip_ansi("\x1b[31mred\x1b[0m"), "red")

    def test_normalize_handles_crlf_and_missing_final_newline(self):
        self.assertEqual(parsers.normalize("a\r\nb"), "a\nb\n")

    def test_normalize_leaves_plain_text_alone(self):
        self.assertEqual(parsers.normalize("a\nb\n"), "a\nb\n")

    def test_coloured_log_still_parses(self):
        errors = parsers.extract_errors(COLOURED)
        self.assertEqual(len(errors), 1)
        self.assertIn("No profiles", errors[0].message)


class TestErrorExtraction(unittest.TestCase):
    def test_located_error_carries_file_line_and_column(self):
        text = "/Users/dev/App/Entry.swift:42:31: error: cannot convert value of type 'String'"
        errors = parsers.extract_errors(text)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].file, "/Users/dev/App/Entry.swift")
        self.assertEqual(errors[0].line, 42)
        self.assertEqual(errors[0].column, 31)
        self.assertEqual(errors[0].lineno, 1)

    def test_bare_error_line_is_kept(self):
        errors = parsers.extract_errors("error: No profiles for 'x' were found")
        self.assertEqual(len(errors), 1)
        self.assertIsNone(errors[0].file)
        self.assertEqual(errors[0].lineno, 1)

    def test_tool_prefixed_error_is_kept(self):
        errors = parsers.extract_errors("clang: error: linker command failed with exit code 1")
        self.assertEqual(len(errors), 1)
        self.assertIn("linker command failed", errors[0].message)

    def test_duplicate_errors_are_collapsed(self):
        text = "error: same thing\nerror: same thing\n"
        self.assertEqual(len(parsers.extract_errors(text)), 1)

    def test_warnings_are_separate_from_errors(self):
        text = "/Users/dev/App.swift:1:1: warning: unused variable\n"
        self.assertEqual(parsers.extract_errors(text), [])
        warnings = parsers.extract_warnings(text)
        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0].file, "/Users/dev/App.swift")

    def test_line_numbers_follow_the_log(self):
        text = "one\ntwo\nerror: third line\n"
        errors = parsers.extract_errors(text)
        self.assertEqual(errors[0].lineno, 3)

    def test_zero_errors_summary_is_not_an_error(self):
        self.assertEqual(parsers.extract_errors("0 errors generated.\n"), [])


class TestBuildResult(unittest.TestCase):
    def test_failed_marker(self):
        self.assertTrue(parsers.build_failed("noise\n** BUILD FAILED **\n"))

    def test_succeeded_marker(self):
        self.assertTrue(parsers.build_succeeded("** BUILD SUCCEEDED **\n"))
        self.assertFalse(parsers.build_failed("** BUILD SUCCEEDED **\n"))


class TestPhaseScripts(unittest.TestCase):
    def test_failure_is_captured_with_its_output(self):
        from tests.fixtures import LOGS

        failures = parsers.extract_phase_script_failures(LOGS["phase_script_failed"])
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0].name, "SwiftLint")
        self.assertTrue(any("Found 1 violation" in line for line in failures[0].output))

    def test_escaped_spaces_in_phase_name_are_unescaped(self):
        from tests.fixtures import LOGS

        failures = parsers.extract_phase_script_failures(LOGS["sandbox_denied"])
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0].name, "Copy Frameworks")

    def test_a_phase_that_succeeded_is_not_reported(self):
        text = "PhaseScriptExecution Lint /tmp/Script-1.sh\n    All good\n** BUILD SUCCEEDED **\n"
        self.assertEqual(parsers.extract_phase_script_failures(text), [])


class TestXcresultFlattening(unittest.TestCase):
    def test_errors_and_warnings_become_log_lines(self):
        text = parsers.xcresult_issues_to_text(XCRESULT_SAMPLE)
        self.assertIn("error: No profiles for 'com.example.app' were found", text)
        self.assertIn("file:///Users/dev/App.xcodeproj", text)
        self.assertIn("warning: variable 'unused' was never used", text)

    def test_empty_payload_returns_empty_text(self):
        self.assertEqual(parsers.xcresult_issues_to_text({}), "")

    def test_unknown_shapes_are_walked_not_guessed(self):
        payload = {"a": [{"b": {"message": "deep message", "issueType": "Error"}}]}
        self.assertIn("error: deep message", parsers.xcresult_issues_to_text(payload))

    def test_a_renamed_message_field_is_picked_up_when_it_is_marked_as_an_issue(self):
        payload = {"issues": [{"issueType": "Error", "title": "renamed field message"}]}
        self.assertIn("error: renamed field message", parsers.xcresult_issues_to_text(payload))

    def test_a_title_without_an_issue_marker_is_ignored(self):
        payload = {"things": [{"title": "just a label"}]}
        self.assertEqual(parsers.xcresult_issues_to_text(payload), "")
