import pathlib
import unittest

from xcwhy.diagnose import diagnose_text
from xcwhy.rules import RULES, find_matches, rule
from tests.fixtures import EXPECTED, LOGS

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestRuleCatalogue(unittest.TestCase):
    def test_rule_ids_are_unique(self):
        ids = [r.id for r in RULES]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_rule_has_a_fixture(self):
        covered = set(EXPECTED.values())
        missing = [r.id for r in RULES if r.id not in covered]
        self.assertEqual(missing, [], "rules with no fixture: %s" % missing)

    def test_every_rule_has_advice(self):
        for r in RULES:
            self.assertTrue(r.why.strip(), r.id)
            self.assertGreaterEqual(len(r.fix), 2, r.id)
            self.assertTrue(r.title.strip(), r.id)

    def test_readme_states_the_real_rule_count(self):
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("%d rules" % len(RULES), readme)

    def test_lookup_by_id(self):
        self.assertIsNotNone(rule("linker/undefined-symbols"))
        self.assertIsNone(rule("nope/nothing"))


class TestDiagnosis(unittest.TestCase):
    def test_every_fixture_lands_on_its_rule(self):
        for name, expected in sorted(EXPECTED.items()):
            with self.subTest(fixture=name):
                diagnosis = diagnose_text(LOGS[name], source=name)
                self.assertIsNotNone(diagnosis.root_cause, "no rule matched %s" % name)
                self.assertEqual(diagnosis.root_cause.rule.id, expected)
                self.assertEqual(diagnosis.status, "failed")

    def test_successful_build_has_no_root_cause(self):
        diagnosis = diagnose_text(LOGS["success"])
        self.assertEqual(diagnosis.status, "passed")
        self.assertIsNone(diagnosis.root_cause)
        self.assertEqual(len(diagnosis.warnings), 1)

    def test_truncated_log_still_fails(self):
        diagnosis = diagnose_text(LOGS["truncated"])
        self.assertEqual(diagnosis.status, "failed")
        self.assertEqual(diagnosis.root_cause.rule.id, "swift/compile-error")

    def test_empty_log_is_unknown(self):
        diagnosis = diagnose_text("")
        self.assertEqual(diagnosis.status, "unknown")
        self.assertIsNone(diagnosis.root_cause)

    def test_details_are_extracted(self):
        diagnosis = diagnose_text(LOGS["signing_profile"])
        self.assertEqual(diagnosis.root_cause.details.get("bundle"), "com.example.app")

    def test_module_name_is_extracted(self):
        diagnosis = diagnose_text(LOGS["missing_module"])
        self.assertEqual(diagnosis.root_cause.details.get("module"), "Alamofire")

    def test_phase_script_evidence_includes_the_script_output(self):
        diagnosis = diagnose_text(LOGS["phase_script_failed"])
        self.assertEqual(diagnosis.root_cause.details.get("script"), "SwiftLint")
        self.assertTrue(any("Found 1 violation" in m.text for m in diagnosis.root_cause.evidence))

    def test_specific_rule_beats_the_generic_fallback(self):
        diagnosis = diagnose_text(LOGS["signing_profile"])
        ids = [f.rule.id for f in diagnosis.also_matched]
        self.assertIn("build/generic-error", ids)
        self.assertEqual(diagnosis.root_cause.rule.id, "signing/no-provisioning-profile")

    def test_cascading_errors_are_reported_once(self):
        diagnosis = diagnose_text(LOGS["swift_compile_error"])
        self.assertEqual(len(diagnosis.errors), 2)
        self.assertEqual(diagnosis.root_cause.rule.id, "swift/compile-error")

    def test_json_shape(self):
        payload = diagnose_text(LOGS["undefined_symbols"], source="build.log").to_dict()
        self.assertEqual(payload["status"], "failed")
        self.assertEqual(payload["source"], "build.log")
        self.assertEqual(payload["root_cause"]["id"], "linker/undefined-symbols")
        self.assertIsInstance(payload["root_cause"]["evidence"], list)
        self.assertEqual(payload["error_count"], len(payload["errors"]))


class TestMatching(unittest.TestCase):
    def test_matches_carry_line_numbers(self):
        matches = find_matches("one\ntwo\nerror: No profiles for 'x' were found\n")
        self.assertTrue(matches)
        self.assertEqual(matches[0].lineno, 3)

    def test_at_most_three_matches_per_rule(self):
        text = "error: No profiles for 'x' were found\n" * 10
        matches = find_matches(text)
        per_rule = {}
        for match in matches:
            per_rule[match.rule.id] = per_rule.get(match.rule.id, 0) + 1
        self.assertTrue(all(count <= 3 for count in per_rule.values()))
