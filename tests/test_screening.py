"""Tests for publishing/schemas/screening.schema.json, tools/validate_screening.py and how
tools/check_submission.py treats papers/<slug>/screening/*.json. Run: python -I -B -m unittest discover -s tests
"""
import contextlib
import copy
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import check_submission as cs  # noqa: E402
import validate_screening as vs  # noqa: E402

SCHEMA_PATH = os.path.join(REPO, "publishing", "schemas", "screening.schema.json")
GOOD_MD = "# Weir flow\n\nA broad-crested weir passes critical flow.\n\n## What This Does NOT Show\n\nSubmerged flow.\n"

RECORD = {
    "schema": "floodlean-screening/1",
    "commit": "0123456789abcdef0123456789abcdef01234567",
    "model_family": "claude",
    "decision": "POST",
    "on_topic": True,
    "claims": [{"claim": "Critical flow at the crest", "evidence": "manuscript.md:3", "supported": "yes"}],
    "findings": [{"severity": "SUGGESTION", "rule": "clarity", "file": "manuscript.md", "line": 3,
                  "problem": "Units are implicit.", "fix": "State SI units."}],
    "lean_in_words": [],
    "does_not_show": "Submerged flow.",
    "not_checked": ["figures"],
}


def rec(**changes):
    r = copy.deepcopy(RECORD)
    for k, v in changes.items():
        if v is None:
            r.pop(k, None)
        else:
            r[k] = v
    return r


BLOCKER = {"severity": "BLOCKER", "rule": "unsupported-claim", "problem": "No evidence.", "fix": "Cite the run log."}


class Schema(unittest.TestCase):
    def setUp(self):
        with open(SCHEMA_PATH, encoding="utf-8") as fh:
            self.schema = json.load(fh)

    def test_frozen_id_and_required_fields(self):
        self.assertEqual(self.schema["properties"]["schema"]["const"], "floodlean-screening/1")
        self.assertEqual(set(self.schema["required"]), {
            "schema", "commit", "model_family", "decision", "on_topic", "claims", "findings",
            "lean_in_words", "does_not_show", "not_checked"})
        self.assertEqual(self.schema["properties"]["commit"]["pattern"], "^[0-9a-f]{40}$")
        self.assertEqual(self.schema["properties"]["decision"]["enum"], ["POST", "FIX", "DECLINE"])
        self.assertEqual(self.schema["properties"]["findings"]["items"]["properties"]["severity"]["enum"],
                         ["BLOCKER", "SUGGESTION"])
        self.assertFalse(self.schema["additionalProperties"])

    def test_schema_encodes_post_means_no_blocker(self):
        rule = self.schema["allOf"][0]
        self.assertEqual(rule["if"]["properties"]["decision"]["const"], "POST")
        self.assertIn("not", rule["then"]["properties"]["findings"])

    def test_policy_points_at_schema_and_option_a(self):
        with open(os.path.join(REPO, "publishing", "policy.json"), encoding="utf-8") as fh:
            policy = json.load(fh)
        self.assertEqual(policy["schema"], "floodlean-policy/1")
        self.assertEqual(policy["revision"]["default"], "option_a")
        self.assertIn("FIX", policy["revision"]["when"])
        self.assertEqual(policy["reviewers"]["tie_break"]["on_disputed_blocker"], "third_model_family_if_available_else_human_editor")
        self.assertIn("decide an appeal", policy["human_only"])
        self.assertEqual(policy["screening_records"]["schema"], "publishing/schemas/screening.schema.json")
        self.assertEqual(policy["screening_records"]["schema_id"], "floodlean-screening/1")
        self.assertFalse(policy["auto_post"])


class Validator(unittest.TestCase):
    def test_good_records(self):
        self.assertEqual(vs.validate_record(RECORD), [])
        self.assertEqual(vs.validate_record(rec(decision="FIX", findings=[BLOCKER])), [])
        self.assertEqual(vs.validate_record(rec(decision="DECLINE", on_topic=False, findings=[])), [])

    def test_post_with_a_blocker_is_invalid(self):
        errors = vs.validate_record(rec(findings=[BLOCKER]))
        self.assertTrue(any("POST needs zero BLOCKER" in e for e in errors), errors)

    def test_commit_must_be_full_lowercase_hex(self):
        for bad in ("abc123", "0123456789ABCDEF0123456789ABCDEF01234567", "g" * 40, "0" * 41):
            self.assertTrue(any(e.startswith("commit") for e in vs.validate_record(rec(commit=bad))), bad)
        self.assertTrue(vs.validate_record(rec(commit=None)))

    def test_enums_types_and_unknown_keys(self):
        self.assertTrue(vs.validate_record(rec(decision="MAYBE")))
        self.assertTrue(vs.validate_record(rec(on_topic="yes")))
        self.assertTrue(vs.validate_record(rec(schema="floodlean-screening/2")))
        self.assertTrue(vs.validate_record(rec(model_family="")))
        self.assertTrue(vs.validate_record(rec(claims=[{"claim": "x", "evidence": "y", "supported": "kinda"}])))
        self.assertTrue(vs.validate_record(rec(findings=[dict(BLOCKER, severity="MAJOR")], decision="FIX")))
        self.assertTrue(vs.validate_record(rec(findings=[dict(BLOCKER, line=-1)], decision="FIX")))
        self.assertTrue(vs.validate_record(rec(extra="x")))
        self.assertTrue(vs.validate_record(rec(claims=[RECORD["claims"][0]] * 9)))
        self.assertEqual(vs.validate_record([1, 2]), ["the record must be a JSON object"])
        for key in RECORD:
            self.assertTrue(vs.validate_record(rec(**{key: None})), key)

    def test_blocker_needs_a_concrete_fix(self):
        errors = vs.validate_record(rec(decision="FIX", findings=[dict(BLOCKER, fix="  ")]))
        self.assertTrue(any("concrete fix" in e for e in errors), errors)


class ValidatorCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="floodproofs-screening-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write(self, name, data):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(data if isinstance(data, str) else json.dumps(data))
        return path

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = vs.main(list(args))
        return rc, out.getvalue()

    def test_exit_codes(self):
        good = self.write("1-claude.json", RECORD)
        fix = self.write("1-gpt.json", rec(model_family="gpt", decision="FIX", findings=[BLOCKER]))
        self.assertEqual(self.run_cli(good, fix)[0], 0)
        bad = self.write("2-claude.json", rec(findings=[BLOCKER]))
        rc, out = self.run_cli(good, bad)
        self.assertEqual(rc, 1)
        self.assertIn("INVALID", out)
        self.assertIn("1 invalid", out)

    def test_unreadable_files_and_name_notes(self):
        broken = self.write("1-claude.json", "{not json")
        rc, out = self.run_cli(broken)
        self.assertEqual(rc, 1)
        self.assertIn("not readable JSON", out)
        oddly = self.write("review.json", RECORD)
        rc, out = self.run_cli(oddly)
        self.assertEqual(rc, 0)
        self.assertIn("NOTE", out)
        rc, out = self.run_cli(os.path.join(self.tmp, "missing.json"))
        self.assertEqual(rc, 1)

    def test_needs_arguments(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                vs.main([])
        self.assertEqual(ctx.exception.code, 2)


class CheckSubmissionAcceptsScreening(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="floodproofs-screening-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def folder(self, files, slug="weir-flow"):
        root = os.path.join(self.tmp, "papers", slug)
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root)
        for rel, data in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(data if isinstance(data, str) else json.dumps(data, indent=2))
        return root

    def findings(self, files, level):
        return [f for f in cs.check_folder(self.folder(files)).findings if f["level"] == level]

    def test_valid_records_never_block(self):
        files = {"manuscript.md": GOOD_MD, "screening/1-claude.json": RECORD,
                 "screening/1-gpt.json": rec(model_family="gpt", decision="FIX", findings=[BLOCKER])}
        self.assertEqual(self.findings(files, "BLOCK"), [])
        self.assertEqual([f for f in self.findings(files, "NOTE") if f["rule"] == "screening-record"], [])

    def test_invalid_record_is_a_note_not_a_block(self):
        files = {"manuscript.md": GOOD_MD, "screening/1-claude.json": rec(findings=[BLOCKER])}
        self.assertEqual(self.findings(files, "BLOCK"), [])
        notes = [f for f in self.findings(files, "NOTE") if f["rule"] == "screening-record"]
        self.assertEqual(len(notes), 1)

    def test_no_screening_folder_is_fine(self):
        self.assertEqual(self.findings({"manuscript.md": GOOD_MD}, "BLOCK"), [])

    def test_audit52_screening_semantic_and_recursion_hardening(self):
        # Trailing newline on 40-hex commit rejected
        self.assertTrue(vs.validate_record(rec(commit=("a" * 40) + "\n")))
        # POST with on_topic=False rejected
        self.assertTrue(vs.validate_record(rec(decision="POST", on_topic=False)))
        # FIX with zero blockers rejected
        self.assertTrue(vs.validate_record(rec(decision="FIX", findings=[])))
        # Whitespace-only minLength:1 rejected
        self.assertTrue(vs.validate_record(rec(model_family="   ")))
        # Deeply nested JSON does not crash validate_file or check_submission
        deep = "[" * 20000 + "]" * 20000
        deep_path = os.path.join(self.tmp, "1-deep.json")
        with open(deep_path, "w", encoding="utf-8") as fh:
            fh.write(deep)
        errs, _ = vs.validate_file(deep_path)
        self.assertTrue(any("not readable JSON" in e for e in errs))
        notes = self.findings({"manuscript.md": GOOD_MD, "metadata.json": deep, "screening/odd.json": deep}, "NOTE")
        self.assertTrue(any(f["rule"] == "malformed" for f in notes))
        self.assertTrue(any(f["rule"] == "screening-record" and "file name" in f["message"] for f in notes))

    def test_optional_model_vintage_version_and_rereview_fields(self):
        enriched = rec(
            model_id="claude-sonnet-5-5",
            screened_at="2026-12-13",
            submission_version="v2",
            review_kind="re-review",
        )
        self.assertEqual(vs.validate_record(enriched), [])
        self.assertEqual(vs.validate_record(rec(screened_at="2026-12-13T15:00:00Z", review_kind="version-update")), [])
        # Invalid optional values fail validation (including impossible calendar dates/times)
        self.assertTrue(vs.validate_record(rec(model_id="   ")))
        self.assertTrue(vs.validate_record(rec(screened_at="12/13/2026")))
        self.assertTrue(vs.validate_record(rec(screened_at="2026-02-30")))
        self.assertTrue(vs.validate_record(rec(screened_at="2026-12-13T25:00:00Z")))
        self.assertTrue(vs.validate_record(rec(submission_version="2.0")))
        self.assertTrue(vs.validate_record(rec(review_kind="unknown")))
        # Versioned and re-review filenames produce zero filename notes
        for fname in ("v2-1-claude.json", "rereview-2027-06-01-1-gpt.json", "v2-rereview-2027-06-01-2-gemini.json"):
            files = {"manuscript.md": GOOD_MD, f"screening/{fname}": enriched}
            self.assertEqual(self.findings(files, "BLOCK"), [], fname)
            self.assertEqual([f for f in self.findings(files, "NOTE") if f["rule"] == "screening-record"], [], fname)
        # Impossible calendar date in re-review filename produces a NOTE (never BLOCK)
        bad_date_files = {"manuscript.md": GOOD_MD, "screening/rereview-2026-02-30-1-claude.json": enriched}
        self.assertEqual(self.findings(bad_date_files, "BLOCK"), [])
        self.assertTrue(any(f["rule"] == "screening-record" for f in self.findings(bad_date_files, "NOTE")))


if __name__ == "__main__":
    unittest.main()
