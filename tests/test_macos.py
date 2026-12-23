"""Integration tests that need a real Apple toolchain.

These only run on macOS with Xcode installed. They are what the CI workflow runs
on the macOS runners: they generate a small Swift package, make it fail for real,
and check that xcwhy diagnoses the failure from the toolchain's own output.
"""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

from xcwhy.cli import main
from xcwhy.diagnose import diagnose_text
from xcwhy.runner import xcodebuild_path, xcodebuild_version, xcresult_to_text

DARWIN = sys.platform == "darwin"
HAS_XCODEBUILD = shutil.which("xcodebuild") is not None
HAS_SWIFT = shutil.which("swift") is not None

MANIFEST = """\
// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "Demo",
    targets: [.executableTarget(name: "Demo")]
)
"""

BROKEN_SOURCE = """\
let broken: Int = "this is not an int"
print(broken)
"""


def make_package(root):
    package = pathlib.Path(root) / "Demo"
    (package / "Sources" / "Demo").mkdir(parents=True)
    (package / "Package.swift").write_text(MANIFEST, encoding="utf-8")
    (package / "Sources" / "Demo" / "main.swift").write_text(BROKEN_SOURCE, encoding="utf-8")
    return package


@unittest.skipUnless(DARWIN, "the Apple toolchain only exists on macOS")
class TestToolchain(unittest.TestCase):
    def test_xcodebuild_is_present(self):
        self.assertTrue(HAS_XCODEBUILD, "no xcodebuild on this runner")
        self.assertIn("Xcode", xcodebuild_version())

    def test_run_command_works_against_the_real_tool(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = os.path.join(tmp, "version.log")
            code = main(["run", "--quiet", "--log", log, "--", "-version"])
            self.assertEqual(code, 0)
            self.assertTrue(os.path.exists(log))


@unittest.skipUnless(DARWIN and HAS_SWIFT, "needs the Swift toolchain")
class TestSwiftBuild(unittest.TestCase):
    def test_a_real_compile_error_is_diagnosed_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = make_package(tmp)
            result = subprocess.run(
                ["swift", "build"],
                cwd=str(package),
                capture_output=True,
                text=True,
                errors="replace",
            )
            self.assertNotEqual(result.returncode, 0, "the package was supposed to fail")
            output = (result.stdout or "") + (result.stderr or "")
            self.assertIn("error:", output)

            diagnosis = diagnose_text(output, source="swift build")
            self.assertEqual(diagnosis.status, "failed")
            self.assertIsNotNone(diagnosis.root_cause)
            self.assertEqual(diagnosis.root_cause.rule.id, "swift/compile-error")
            self.assertIn("main.swift", diagnosis.root_cause.evidence[0].text)

            log = os.path.join(tmp, "swift-build.log")
            with open(log, "w", encoding="utf-8") as handle:
                handle.write(output)
            self.assertEqual(main(["log", "--no-color", log]), 1)


@unittest.skipUnless(DARWIN and HAS_XCODEBUILD, "needs xcodebuild")
class TestXcodebuildAndXcresult(unittest.TestCase):
    def test_failing_xcodebuild_build_is_diagnosed_and_its_xcresult_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = make_package(tmp)
            bundle = os.path.join(tmp, "Demo.xcresult")
            log = os.path.join(tmp, "xcodebuild.log")
            argv = [
                "xcodebuild",
                "-scheme",
                "Demo",
                "-destination",
                "platform=macOS",
                "-resultBundlePath",
                bundle,
                "build",
            ]
            result = subprocess.run(
                argv, cwd=str(package), capture_output=True, text=True, errors="replace"
            )
            output = (result.stdout or "") + (result.stderr or "")
            with open(log, "w", encoding="utf-8") as handle:
                handle.write(output)

            if "does not contain a scheme" in output:
                self.skipTest("xcodebuild would not build this package by scheme on this Xcode")

            self.assertNotEqual(result.returncode, 0, "the package was supposed to fail")
            diagnosis = diagnose_text(output, source=log)
            self.assertEqual(diagnosis.status, "failed")
            self.assertIsNotNone(diagnosis.root_cause)

            if not os.path.exists(bundle):
                self.skipTest("this Xcode did not write an .xcresult bundle for a package build")

            text = xcresult_to_text(bundle)
            self.assertIsInstance(text, str)
            self.assertIn("error", text.lower())
            from_bundle = diagnose_text(text, source=bundle)
            self.assertEqual(from_bundle.status, "failed")
