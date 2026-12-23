import contextlib
import io
import json
import os
import pathlib
import shutil
import stat
import tempfile
import unittest

from xcwhy.cli import EXIT_FAILED, EXIT_OK, EXIT_USAGE, main
from tests.fixtures import LOGS


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write_log(self, name, text):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path


class TestLogCommand(CliTestCase):
    def test_failing_log_exits_one_and_names_the_rule(self):
        path = self.write_log("build.log", LOGS["signing_profile"])
        code, out, _ = run_cli(["log", path, "--no-color"])
        self.assertEqual(code, EXIT_FAILED)
        self.assertIn("signing/no-provisioning-profile", out)
        self.assertIn("Root cause", out)

    def test_successful_log_exits_zero(self):
        path = self.write_log("ok.log", LOGS["success"])
        code, out, _ = run_cli(["log", path, "--no-color"])
        self.assertEqual(code, EXIT_OK)
        self.assertIn("BUILD SUCCEEDED", out)

    def test_json_output_is_parseable(self):
        path = self.write_log("build.log", LOGS["missing_module"])
        code, out, _ = run_cli(["log", path, "--json"])
        self.assertEqual(code, EXIT_FAILED)
        payload = json.loads(out)
        self.assertEqual(payload["root_cause"]["id"], "swift/missing-module")
        self.assertEqual(payload["tool"], "xcwhy")

    def test_stdin_is_accepted(self):
        original = __import__("sys").stdin
        __import__("sys").stdin = io.StringIO(LOGS["undefined_symbols"])
        try:
            code, out, _ = run_cli(["log", "-", "--no-color"])
        finally:
            __import__("sys").stdin = original
        self.assertEqual(code, EXIT_FAILED)
        self.assertIn("linker/undefined-symbols", out)

    def test_missing_file_exits_two(self):
        code, _, err = run_cli(["log", os.path.join(self.tmp, "nope.log")])
        self.assertEqual(code, EXIT_USAGE)
        self.assertIn("xcwhy:", err)

    def test_missing_xcresult_bundle_exits_two(self):
        code, _, err = run_cli(["xcresult", os.path.join(self.tmp, "nope.xcresult")])
        self.assertEqual(code, EXIT_USAGE)
        self.assertIn("no such .xcresult bundle", err)

    def test_no_colour_flag_removes_escapes(self):
        path = self.write_log("build.log", LOGS["signing_profile"])
        _, out, _ = run_cli(["log", path, "--no-color"])
        self.assertNotIn("\x1b[", out)


class TestRulesAndExplain(CliTestCase):
    def test_rules_lists_every_rule(self):
        code, out, _ = run_cli(["rules", "--json"])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(out)
        self.assertGreaterEqual(len(payload), 20)
        self.assertTrue(all("id" in entry for entry in payload))

    def test_rules_filtered_by_category(self):
        code, out, _ = run_cli(["rules", "--json", "--category", "linker"])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(out)
        self.assertTrue(payload)
        self.assertTrue(all(entry["category"] == "linker" for entry in payload))

    def test_explain_known_rule(self):
        code, out, _ = run_cli(["explain", "linker/undefined-symbols"])
        self.assertEqual(code, EXIT_OK)
        self.assertIn("Undefined symbols", out)

    def test_explain_unknown_rule_exits_two(self):
        code, _, err = run_cli(["explain", "nope/nothing"])
        self.assertEqual(code, EXIT_USAGE)
        self.assertIn("no rule with id", err)


class TestRunCommand(CliTestCase):
    def test_run_without_arguments_exits_two(self):
        code, _, err = run_cli(["run"])
        self.assertEqual(code, EXIT_USAGE)
        self.assertIn("after --", err)

    @unittest.skipUnless(os.name == "posix", "needs a POSIX shell to fake xcodebuild")
    def test_run_uses_a_fake_xcodebuild_and_writes_the_log(self):
        if shutil.which("xcodebuild"):
            self.skipTest("a real xcodebuild is on PATH on this machine")
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir)
        fake = os.path.join(bin_dir, "xcodebuild")
        with open(fake, "w", encoding="utf-8") as handle:
            handle.write(
                "#!/bin/sh\n"
                "echo \"error: No profiles for 'com.example.app' were found\"\n"
                "echo '** BUILD FAILED **'\n"
                "exit 65\n"
            )
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        log_path = os.path.join(self.tmp, "out.log")
        old_path = os.environ.get("PATH", "")
        os.environ["PATH"] = bin_dir + os.pathsep + old_path
        try:
            code, out, _ = run_cli(["run", "--quiet", "--log", log_path, "--", "-scheme", "App"])
        finally:
            os.environ["PATH"] = old_path
        self.assertEqual(code, EXIT_FAILED)
        self.assertIn("signing/no-provisioning-profile", out)
        self.assertTrue(os.path.exists(log_path))
        with open(log_path, encoding="utf-8") as handle:
            self.assertIn("BUILD FAILED", handle.read())


class TestToolMissing(unittest.TestCase):
    @unittest.skipIf(shutil.which("xcodebuild"), "xcodebuild exists here")
    def test_run_explains_that_it_needs_macos(self):
        code, _, err = run_cli(["run", "--", "-scheme", "App"])
        self.assertEqual(code, EXIT_USAGE)
        self.assertIn("macOS", err)
