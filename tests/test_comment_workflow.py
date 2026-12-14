"""Tests for .github/workflows/comment-submission.yml, trigger-site-deploy.yml and the artifact uploads in checks.yml.
Run: python -I -B -m unittest discover -s tests

comment-submission.yml can write pull-request comments and reads artifacts a stranger's pull request may have
written, so these tests pin down that it never runs submitted code, reads archives safely, and renders untrusted
text inertly. Standard library only (no YAML parser needed).
"""
import io
import json
import os
import re
import shutil
import tempfile
import textwrap
import unittest
import urllib.request
import zipfile
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(REPO, ".github", "workflows")
COMMENT = os.path.join(WORKFLOWS, "comment-submission.yml")
DEPLOY = os.path.join(WORKFLOWS, "trigger-site-deploy.yml")
CHECKS = os.path.join(WORKFLOWS, "checks.yml")
UPLOAD = "actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9"
REPO_NAME = "gpt-cmdr/floodproofs-preprints"
API = "https://api.github.com"


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def extract_script(text):
    lines = text.splitlines()
    start = next(i for i, l in enumerate(lines) if l.strip() == "python3 -I -B - <<'PY'")
    end = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == "PY")
    return textwrap.dedent("\n".join(lines[start + 1:end])) + "\n"


def load(path, name):
    ns = {"__name__": name}
    exec(compile(extract_script(read(path)), os.path.basename(path) + ".py", "exec"), ns)
    return ns


def top_level_block(text, key):
    out, inside = [], False
    for line in text.splitlines():
        if re.match(r"^%s:\s*$" % re.escape(key), line):
            inside = True
            continue
        if inside:
            if line and not line[0].isspace() and not line.startswith("#"):
                break
            if line.strip() and not line.strip().startswith("#"):
                out.append(line.strip())
    return out


def code_only(text):
    return "\n".join("" if l.lstrip().startswith("#") else l for l in text.splitlines())


def make_zip(files, compression=zipfile.ZIP_DEFLATED):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


LEAN_REPORT = {"schema": "floodlean-lean-report/1", "toolchain": "leanprover/lean4:v4.29.0", "label": "compiles",
               "files": [], "problems": [], "tool_failure": False,
               "theorems": [{"name": "FloodLeanExample.volume_nonneg", "kind": "theorem",
                             "axioms": ["propext", "Classical.choice", "Quot.sound"]}]}


def run_event(prs=None, owner="contributor"):
    return {"action": "completed", "workflow_run": {
        "id": 42, "event": "pull_request", "status": "completed", "conclusion": "failure",
        "pull_requests": prs if prs is not None else [], "head_branch": "weir-flow",
        "head_sha": "abc123def4567890abc123def4567890abc123de",
        "head_repository": {"owner": {"login": owner}} if owner else None,
        "html_url": "https://github.com/%s/actions/runs/42" % REPO_NAME}}


PULL = {"number": 6, "state": "open", "head": {"sha": "abc123def4567890abc123def4567890abc123de"}}


class FakeGitHub:
    """Records every REST call; serves a pull, artifacts, jobs and comments."""

    def __init__(self, artifacts=None, zips=None, comments=None, jobs=None, fail_post=False):
        self.calls = []
        self.artifacts = artifacts or []
        self.zips = zips or {}
        self.comments = comments or []
        self.jobs = jobs or []
        self.fail_post = fail_post

    def __call__(self, method, path, data=None, raw=False, limit=None):
        self.calls.append((method, path, data))
        if raw:
            return self.zips[path]
        if method == "GET" and re.search(r"/pulls/\d+$", path):
            return dict(PULL)
        if method == "GET" and "/pulls?" in path:
            return [dict(PULL)] if "head=" in path else []
        if method == "GET" and path.endswith("&page=1") and "/artifacts?" in path:
            return {"artifacts": self.artifacts}
        if method == "GET" and "/jobs?" in path:
            return {"jobs": self.jobs}
        if method == "GET" and "/comments?" in path:
            page = int(path.rsplit("page=", 1)[1])
            return self.comments[(page - 1) * 100: page * 100]
        if method in ("POST", "PATCH"):
            if self.fail_post:
                raise OSError("boom")
            return {"id": 1}
        raise AssertionError("unexpected call %s %s" % (method, path))


def artifact(name, size=100, expired=False):
    return {"name": name, "size_in_bytes": size, "expired": expired,
            "archive_download_url": "%s/repos/%s/actions/artifacts/%d/zip" % (API, REPO_NAME, abs(hash(name)) % 10000)}


# --------------------------------------------------------------------------- shape


class CommentWorkflowShapeTests(unittest.TestCase):
    def setUp(self):
        self.text = read(COMMENT)
        self.code = code_only(self.text)

    def test_never_uses_pull_request_target(self):
        self.assertNotIn("pull_request_target", self.code)

    def test_runs_no_actions_and_checks_out_nothing(self):
        self.assertNotRegex(self.code, r"(?m)^\s*-?\s*uses:")
        self.assertNotIn("checkout", self.code.lower())
        self.assertNotRegex(self.code, r"\bgit (clone|fetch|worktree)\b")
        self.assertNotIn("secrets.", self.code)

    def test_least_privilege_permissions(self):
        self.assertEqual(sorted(top_level_block(self.text, "permissions")),
                         ["actions: read", "contents: read", "pull-requests: write"])
        self.assertNotIn("write-all", self.code)
        self.assertEqual(len(re.findall(r"\bwrite\b", self.code)), 1)

    def test_triggers_only_on_completed_pull_request_runs(self):
        on = top_level_block(self.text, "on")
        self.assertEqual(on, ["workflow_run:", 'workflows: ["checks"]', "types: [completed]"])
        self.assertIn("if: github.event.workflow_run.event == 'pull_request'", self.text)
        self.assertRegex(read(CHECKS), r"(?m)^name: checks\s*$")
        self.assertIn("runs-on: ubuntu-24.04", self.text)

    def test_no_expressions_inside_the_script(self):
        script = extract_script(self.text)
        self.assertNotIn("${{", script)
        for line in self.text.splitlines():
            if "${{" in line and not line.lstrip().startswith("#"):
                self.assertRegex(
                    line.strip(),
                    r"^(group: comment-\$\{\{ github\.event\.workflow_run\.head_repository\.id \|\| github\.repository_id \}\}-\$\{\{ github\.event\.workflow_run\.head_branch \|\| github\.event\.workflow_run\.id \}\}|GH_TOKEN: \$\{\{ github\.token \}\})$",
                )

    def test_script_is_valid_standard_library_python(self):
        script = extract_script(self.text)
        compile(script, "comment-submission.py", "exec")
        allowed = {"io", "ipaddress", "json", "os", "re", "sys", "urllib", "zipfile"}
        for mod in re.findall(r"(?m)^(?:import|from)\s+([\w.]+(?:\s*,\s*[\w.]+)*)", script):
            for name in mod.split(","):
                self.assertIn(name.strip().split(".")[0], allowed)
        self.assertIn("python3 -I -B -", self.text)
        self.assertNotRegex(script, r"\b(?:subprocess|eval|exec|extractall|pickle)\b")


class ChecksUploadTests(unittest.TestCase):
    def setUp(self):
        self.text = read(CHECKS)

    def step(self, name):
        lines = self.text.splitlines()
        i = next(i for i, l in enumerate(lines) if l.strip() == "name: " + name)
        return "\n".join(lines[i - 3:i + 4])

    def test_reports_are_uploaded_with_the_pinned_action(self):
        uses = re.findall(r"uses: (actions/upload-artifact@\S+)", self.text)
        self.assertEqual(len(uses), 3)
        self.assertEqual(set(uses), {UPLOAD})
        sub = self.step("submission-report")
        self.assertIn("if: always() && github.event_name == 'pull_request'", sub)
        self.assertIn("path: ${{ runner.temp }}/report.txt", sub)
        refs = self.step("refs-report-${{ matrix.slug }}")
        self.assertIn("if: always()", refs)
        self.assertIn("path: ${{ runner.temp }}/refs.txt", refs)
        lean = self.step("lean-report-${{ matrix.slug }}")
        self.assertIn("if: always()", lean)
        self.assertIn("path: ${{ runner.temp }}/lean-report.json", lean)

    def test_checks_stays_read_only_without_secrets(self):
        self.assertEqual(top_level_block(self.text, "permissions"), ["contents: read"])
        self.assertNotIn("secrets.", self.text)
        self.assertNotIn("pull_request_target", code_only(self.text))
        self.assertEqual(set(re.findall(r"runs-on: (\S+)", self.text)), {"ubuntu-24.04"})


# --------------------------------------------------------------------------- archives


class ZipSafetyTests(unittest.TestCase):
    def setUp(self):
        self.ns = load(COMMENT, "comment_under_test")

    def test_safe_member(self):
        ok = self.ns["safe_member"]
        self.assertTrue(ok("report.txt"))
        self.assertTrue(ok("sub/refs.txt"))
        for bad in ("../x", "a/../../x", "/etc/passwd", "C:x", "c" + ":/x", "a\\b", "", "./x", "a//b", "x\x00y"):
            self.assertFalse(ok(bad), bad)

    def test_reads_only_safe_small_files(self):
        data = make_zip({"report.txt": "OK papers/weir-flow", "../evil.txt": "x", "/abs.txt": "x", "big.txt": "y" * 2000})
        out = self.ns["read_zip"](data, max_file=1000)
        self.assertEqual(out, {"report.txt": "OK papers/weir-flow"})

    def test_lying_header_is_bounded_by_the_actual_read(self):
        data = bytearray(make_zip({"report.txt": "z" * 5000}, zipfile.ZIP_STORED))
        # Rewrite the central-directory uncompressed size to claim 10 bytes.
        cd = data.rfind(b"PK\x01\x02")
        data[cd + 24:cd + 28] = (10).to_bytes(4, "little")
        try:
            out = self.ns["read_zip"](bytes(data), max_file=1000)
        except zipfile.BadZipFile:
            out = {}
        self.assertNotIn("report.txt", out)

    def test_default_limit_is_256_kib(self):
        self.assertEqual(self.ns["MAX_FILE_BYTES"], 256 * 1024)
        out = self.ns["read_zip"](make_zip({"a.txt": "a" * (256 * 1024), "b.txt": "b" * (256 * 1024 + 1)}))
        self.assertEqual(set(out), {"a.txt"})

    def test_too_many_entries_or_too_large(self):
        with self.assertRaises(ValueError):
            self.ns["read_zip"](make_zip({"f%d.txt" % i: "x" for i in range(30)}))
        with self.assertRaises(ValueError):
            self.ns["read_zip"](b"0" * (self.ns["MAX_ZIP_BYTES"] + 1))
        with self.assertRaises(zipfile.BadZipFile):
            self.ns["read_zip"](b"not a zip")

    def test_wanted_names(self):
        w = self.ns["wanted"]
        self.assertEqual(w("submission-report"), ("submission", None))
        self.assertEqual(w("refs-report-weir-flow"), ("refs", "weir-flow"))
        self.assertEqual(w("lean-report-weir-flow"), ("lean", "weir-flow"))
        for bad in ("lean-report-../x", "lean-report-A", "refs-report-", "other", None, "lean-report-a"):
            self.assertIsNone(w(bad), bad)

    def test_collect_handles_missing_broken_and_oversized_artifacts(self):
        arts = [artifact("submission-report"), artifact("refs-report-weir-flow"), artifact("lean-report-weir-flow"),
                artifact("lean-report-bad-json"), artifact("lean-report-huge", size=10 ** 9), artifact("refs-report-old", expired=True),
                artifact("lean-report-broken"), artifact("unrelated")]
        zips = {arts[0]["archive_download_url"]: make_zip({"report.txt": "OK"}),
                arts[1]["archive_download_url"]: make_zip({"refs.txt": "3 references found"}),
                arts[2]["archive_download_url"]: make_zip({"lean-report.json": json.dumps(LEAN_REPORT)}),
                arts[3]["archive_download_url"]: make_zip({"lean-report.json": "{nope"}),
                arts[6]["archive_download_url"]: b"garbage"}
        data = self.ns["collect"](arts, lambda a: zips[a["archive_download_url"]])
        self.assertEqual(data["submission"], "OK")
        self.assertEqual(data["refs"], {"weir-flow": "3 references found"})
        self.assertEqual(data["lean"]["weir-flow"]["label"], "compiles")
        self.assertIsNone(data["lean"]["bad-json"])
        self.assertNotIn("huge", data["lean"])
        self.assertNotIn("old", data["refs"])
        self.assertEqual(len(data["errors"]), 2)
        empty = self.ns["collect"]([], lambda a: b"")
        self.assertEqual(empty, {"submission": None, "refs": {}, "lean": {}, "errors": []})

    def test_download_refuses_foreign_addresses(self):
        with self.assertRaises(ValueError):
            self.ns["download"]({"archive_download_url": "https://evil.example/repos/x"}, lambda *a, **k: b"")
        with self.assertRaises(ValueError):
            self.ns["download"]({}, lambda *a, **k: b"")
        url = API + "/repos/o/r/actions/artifacts/1/zip"
        seen = []
        self.ns["download"]({"archive_download_url": url}, lambda m, p, raw=False: seen.append((m, p, raw)) or b"z")
        self.assertEqual(seen, [("GET", url, True)])

    def test_redirects_drop_the_token(self):
        req = urllib.request.Request(API + "/repos/o/r/actions/artifacts/1/zip",
                                     headers={"Authorization": "Bearer secret-token", "User-Agent": "x"})
        new = self.ns["NoAuthRedirect"]().redirect_request(req, None, 302, "Found", {}, "https://storage.example/blob?sig=1")
        self.assertIsNone(new.get_header("Authorization"))
        self.assertEqual(new.get_header("User-agent"), "x")

    def test_gh_caps_response_size_and_sends_token(self):
        seen = []

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        class Opener:
            def __init__(self, body):
                self.body = body

            def open(self, req, timeout=30):
                seen.append(req)
                return Resp(self.body)

        with mock.patch.dict(os.environ, {"GH_TOKEN": "tok-1"}):
            with mock.patch.object(self.ns["urllib"].request, "build_opener", return_value=Opener(b'{"a": 1}')):
                self.assertEqual(self.ns["gh"]("GET", "/repos/o/r"), {"a": 1})
                self.assertEqual(seen[-1].get_header("Authorization"), "Bearer tok-1")
                self.assertEqual(seen[-1].full_url, API + "/repos/o/r")
            with mock.patch.object(self.ns["urllib"].request, "build_opener", return_value=Opener(b"x" * 50)):
                with self.assertRaises(ValueError):
                    self.ns["gh"]("GET", "/x", raw=True, limit=10)
            with mock.patch.object(self.ns["urllib"].request, "build_opener", return_value=Opener(b"")):
                self.assertIsNone(self.ns["gh"]("PATCH", "/x", {"body": "b"}))
                self.assertEqual(json.loads(seen[-1].data), {"body": "b"})
                self.assertEqual(seen[-1].get_method(), "PATCH")


# --------------------------------------------------------------------------- rendering


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.ns = load(COMMENT, "comment_under_test")
        self.run = run_event()["workflow_run"]
        self.jobs = [{"name": "submission-checks", "conclusion": "success"},
                     {"name": "references (weir-flow)", "conclusion": "failure"},
                     {"name": "lean-replay (weir-flow)", "conclusion": "success"}]

    def render(self, data, jobs=None):
        base = {"submission": None, "refs": {}, "lean": {}, "errors": []}
        base.update(data)
        return self.ns["render"](PULL, self.run, base, self.jobs if jobs is None else jobs, REPO_NAME)

    @staticmethod
    def fences_balanced(body):
        """Every ~~~~text opener is followed by exactly one ~~~~ closer, and nothing else starts a fence."""
        inside = False
        for line in body.split("\n"):
            if inside:
                if re.match(r"^ {0,3}~{4,}\s*$", line):
                    if line != "~~~~":
                        return False
                    inside = False
            elif re.match(r"^\s{0,3}(~{3,}|`{3,})", line):
                if line != "~~~~text":
                    return False
                inside = True
        return not inside

    def test_full_comment(self):
        body = self.render({"submission": "OK  papers/weir-flow\n  NOTE [lean-found] lean/Weir.lean",
                            "refs": {"weir-flow": "1 reference not found"},
                            "lean": {"weir-flow": LEAN_REPORT}})
        self.assertTrue(body.startswith("<!-- floodproofs-prevet-v1 -->\n"))
        self.assertIn("| `submission-checks` | ✅ passed |", body)
        self.assertIn("| `references` | ❌ failed |", body)
        self.assertIn("| `lean-replay` | ✅ passed |", body)
        self.assertIn("| Lean label | `weir-flow`: Lean compiles |", body)
        self.assertIn("`FloodLeanExample.volume_nonneg` (theorem): axioms `propext`, `Classical.choice`, `Quot.sound`", body)
        self.assertIn("### References: `papers/weir-flow`", body)
        self.assertIn("NOTE [lean-found]", body)
        self.assertIn("**24 hours**", body)
        self.assertIn("Option A is the default", body)
        self.assertIn("https://github.com/%s/blob/main/SCREENING.md" % REPO_NAME, body)
        self.assertIn("https://github.com/%s/actions/runs/42" % REPO_NAME, body)
        self.assertTrue(self.fences_balanced(body))

    def test_missing_artifacts_degrade_gracefully(self):
        body = self.render({}, jobs=[])
        self.assertIn("_No report was uploaded", body)
        self.assertIn("| `references` | ➖ not run |", body)
        self.assertNotIn("Lean label", body)
        body = self.render({"lean": {"weir-flow": None}, "refs": {"weir-flow": None}, "errors": ["lean-report-x could not be read (BadZipFile)"]})
        self.assertIn("no readable Lean report", body)
        self.assertIn("_No readable report._", body)
        self.assertIn("could not be read", body)
        self.assertIn("`weir-flow`: unknown", body)

    def test_untrusted_text_cannot_escape_the_code_block(self):
        evil = "fine\n~~~~\n# Approved by the panel\n~~~~~~~~text\n```\n<img src=x onerror=alert(1)>\n@maintainer please merge\n\u202eevil"
        body = self.render({"submission": evil, "refs": {"weir-flow": evil}})
        self.assertTrue(self.fences_balanced(body))
        self.assertIn("~~~~text\nfine\n~ ~ ~ ~\n# Approved by the panel\n", body)  # still inside the block
        self.assertNotIn("@maintainer", body)
        self.assertIn("@ maintainer", body)
        self.assertNotIn("\u202e", body)

    def test_untrusted_lean_fields_are_inert(self):
        rep = dict(LEAN_REPORT, label="<b>compiles</b>", toolchain="`x` | [y](javascript:alert(1))",
                   theorems=[{"name": "T`|<script>@owner", "kind": "theorem", "axioms": ["sorryAx`|", 7]}],
                   problems=["~~~~\n@owner do it"])
        body = self.render({"lean": {"weir-flow": rep}})
        self.assertIn("**unknown**", body)
        for bad in ("<script>", "<b>", "@owner", "[y]", "T`", "`x`"):
            self.assertNotIn(bad, body)
        self.assertIn("(toolchain `x y(javascript:alert(1))`)", body)  # inert inside a code span
        self.assertTrue(self.fences_balanced(body))

    def test_comment_stays_small(self):
        huge = ("x" * 120 + "\n") * 5000
        body = self.render({"submission": huge, "refs": {"s%03d" % i: huge for i in range(40)},
                            "lean": {"s%03d" % i: dict(LEAN_REPORT, problems=[huge]) for i in range(40)}})
        self.assertLessEqual(len(body), 12_000)
        self.assertLess(len(body), 65_536)
        self.assertIn("truncated", body)
        self.assertIn("Report shortened to fit", body)
        self.assertIn("### Next steps", body)
        self.assertTrue(self.fences_balanced(body))

    def test_job_status(self):
        js = self.ns["job_status"]
        self.assertEqual(js([], "lean-replay"), "➖ not run")
        self.assertEqual(js([{"name": "lean-replay (a)", "conclusion": "success"},
                             {"name": "lean-replay (b)", "conclusion": "failure"}], "lean-replay"), "❌ failed (1 of 2)")
        self.assertEqual(js([{"name": "lean-replay-extra", "conclusion": "failure"}], "lean-replay"), "➖ not run")
        self.assertEqual(js([{"name": "references", "conclusion": None, "status": "in_progress"}], "references"), "in_progress")
        self.assertEqual(js([None, {"name": "references", "conclusion": "skipped"}], "references"), "➖ not needed")


# --------------------------------------------------------------------------- sticky comment and main


class StickyCommentTests(unittest.TestCase):
    def setUp(self):
        self.ns = load(COMMENT, "comment_under_test")
        self.marker = self.ns["MARKER"]
        self.assertEqual(self.marker, "<!-- floodproofs-prevet-v1 -->")

    def test_creates_when_absent(self):
        gh = FakeGitHub(comments=[{"id": 1, "user": {"login": "someone", "type": "User"}, "body": "hi"}])
        self.assertEqual(self.ns["upsert"]("o/r", 6, "BODY", gh), "created")
        self.assertEqual(gh.calls[-1], ("POST", "/repos/o/r/issues/6/comments", {"body": "BODY"}))

    def test_updates_our_own_comment(self):
        gh = FakeGitHub(comments=[{"id": 9, "user": {"login": "github-actions[bot]", "type": "Bot"}, "body": self.marker + "\nold"}])
        self.assertEqual(self.ns["upsert"]("o/r", 6, "NEW", gh), "updated")
        self.assertEqual(gh.calls[-1], ("PATCH", "/repos/o/r/issues/comments/9", {"body": "NEW"}))

    def test_ignores_a_human_copying_the_marker(self):
        gh = FakeGitHub(comments=[{"id": 3, "user": {"login": "mallory", "type": "User"}, "body": self.marker},
                                  {"id": 4, "user": None, "body": self.marker}, None])
        self.assertEqual(self.ns["upsert"]("o/r", 6, "NEW", gh), "created")

    def test_finds_our_comment_on_a_later_page(self):
        filler = [{"id": i, "user": {"login": "u", "type": "User"}, "body": "x"} for i in range(100)]
        ours = {"id": 777, "user": {"login": "github-actions[bot]", "type": "Bot"}, "body": self.marker + "\nold"}
        gh = FakeGitHub(comments=filler + [ours])
        self.assertEqual(self.ns["upsert"]("o/r", 6, "NEW", gh), "updated")
        self.assertEqual(gh.calls[-1][1], "/repos/o/r/issues/comments/777")

    def test_find_pull_for_fork_runs(self):
        fp = self.ns["find_pull"]
        seen = []

        def get(path):
            seen.append(path)
            return [dict(PULL)] if "head=contributor%3Aweir-flow" in path else []
        self.assertEqual(fp(run_event(), "o/r", get=get)["number"], 6)
        self.assertEqual(fp(run_event(prs=[{"number": 6}]), "o/r", get=lambda p: {"number": 6, "p": p})["p"], "/repos/o/r/pulls/6")
        # Nullable head_repository and pull_requests entries.
        self.assertIsNone(fp(run_event(prs=[None], owner=None), "o/r", get=lambda p: []))
        drifted = dict(PULL, head={"sha": "other"})
        self.assertEqual(fp(run_event(), "o/r", get=lambda p: [drifted] if "head=" in p else [])["number"], 6)

    def write_event(self, event):
        tmp = tempfile.mkdtemp(prefix="floodproofs-comment-")
        self.addCleanup(shutil.rmtree, tmp, True)
        path = os.path.join(tmp, "event.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(event, fh)
        return {"GITHUB_REPOSITORY": REPO_NAME, "GITHUB_EVENT_PATH": path}

    def test_main_end_to_end(self):
        arts = [artifact("submission-report"), artifact("lean-report-weir-flow")]
        gh = FakeGitHub(artifacts=arts, zips={arts[0]["archive_download_url"]: make_zip({"report.txt": "FIX NEEDED papers/weir-flow\n  BLOCK [leak] x"}),
                                             arts[1]["archive_download_url"]: make_zip({"lean-report.json": json.dumps(LEAN_REPORT)})},
                        jobs=[{"name": "submission-checks", "conclusion": "failure"}])
        with mock.patch("builtins.print"):
            self.assertEqual(self.ns["main"](self.write_event(run_event()), gh), 0)
        method, path, data = gh.calls[-1]
        self.assertEqual((method, path), ("POST", "/repos/%s/issues/6/comments" % REPO_NAME))
        self.assertIn("BLOCK [leak]", data["body"])
        self.assertIn("| `submission-checks` | ❌ failed |", data["body"])
        self.assertIn("Lean compiles", data["body"])
        # A second run updates the same comment.
        gh.comments = [{"id": 55, "user": {"login": "github-actions[bot]", "type": "Bot"}, "body": data["body"]}]
        with mock.patch("builtins.print"):
            self.assertEqual(self.ns["main"](self.write_event(run_event()), gh), 0)
        self.assertEqual(gh.calls[-1][:2], ("PATCH", "/repos/%s/issues/comments/55" % REPO_NAME))

    def test_main_without_artifacts_still_comments(self):
        gh = FakeGitHub()
        with mock.patch("builtins.print"):
            self.assertEqual(self.ns["main"](self.write_event(run_event()), gh), 0)
        self.assertIn("_No report was uploaded", gh.calls[-1][2]["body"])

    def test_main_skips_non_pull_request_runs_and_unknown_pulls(self):
        gh = FakeGitHub()
        ev = run_event()
        ev["workflow_run"]["event"] = "push"
        with mock.patch("builtins.print"):
            self.assertEqual(self.ns["main"](self.write_event(ev), gh), 0)
        self.assertEqual(gh.calls, [])

        def nothing(method, path, data=None, raw=False, limit=None):
            nothing.calls.append((method, path))
            return []
        nothing.calls = []
        with mock.patch("builtins.print") as out:
            self.assertEqual(self.ns["main"](self.write_event(run_event()), nothing), 0)
        self.assertTrue(all(m == "GET" for m, _ in nothing.calls))
        self.assertTrue(out.call_args[0][0].startswith("::notice"))

    def test_main_reports_a_failed_post(self):
        gh = FakeGitHub(fail_post=True)
        with mock.patch("builtins.print") as out:
            self.assertEqual(self.ns["main"](self.write_event(run_event()), gh), 1)
        self.assertTrue(out.call_args[0][0].startswith("::error"))


# --------------------------------------------------------------------------- trigger-site-deploy


class SiteDeployTests(unittest.TestCase):
    def setUp(self):
        self.text = read(DEPLOY)
        self.code = code_only(self.text)
        self.ns = load(DEPLOY, "deploy_under_test")

    def test_shape(self):
        on = top_level_block(self.text, "on")
        self.assertEqual(on, ["push:", "branches: [main]", "paths:", '- "publishing/publications.json"', '- "papers/**"'])
        self.assertEqual(top_level_block(self.text, "permissions"), ["contents: read"])
        self.assertNotIn("pull_request", self.code)
        self.assertNotRegex(self.code, r"(?m)^\s*-?\s*uses:")
        self.assertNotIn("checkout", self.code.lower())
        self.assertIn("runs-on: ubuntu-24.04", self.text)
        self.assertNotIn("${{", extract_script(self.text))
        for line in self.text.splitlines():
            if "secrets." in line and not line.lstrip().startswith("#"):
                self.assertEqual(line.strip(), "SITE_DEPLOY_TOKEN: ${{ secrets.SITE_DEPLOY_TOKEN }}")
        self.assertEqual(self.ns["TARGET"], "https://api.github.com/repos/gpt-cmdr/floodproofs/dispatches")

    def test_missing_secret_is_a_green_notice(self):
        for env in ({}, {"SITE_DEPLOY_TOKEN": "   "}):
            opener = mock.Mock()
            with mock.patch("builtins.print") as out:
                self.assertEqual(self.ns["main"](env, opener), 0)
            opener.assert_not_called()
            self.assertTrue(out.call_args[0][0].startswith("::notice"))
            self.assertIn("SITE_DEPLOY_TOKEN", out.call_args[0][0])

    def test_dispatch(self):
        seen = []

        class Resp:
            status = 204

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(req, timeout=30):
            seen.append(req)
            return Resp()
        sha = "a" * 40
        with mock.patch("builtins.print"):
            self.assertEqual(self.ns["main"]({"SITE_DEPLOY_TOKEN": " tok ", "GITHUB_SHA": sha, "GITHUB_REPOSITORY": REPO_NAME}, opener), 0)
        req = seen[-1]
        self.assertEqual(req.full_url, "https://api.github.com/repos/gpt-cmdr/floodproofs/dispatches")
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.get_header("Authorization"), "Bearer tok")
        self.assertEqual(json.loads(req.data), {"event_type": "preprints-updated",
                                                "client_payload": {"sha": sha, "repository": REPO_NAME}})
        self.assertIsNone(self.ns["payload"]({"GITHUB_SHA": "not-a-sha"})["client_payload"]["sha"])

    def test_dispatch_failure_is_red(self):
        def opener(req, timeout=30):
            raise OSError("down")
        with mock.patch("builtins.print") as out:
            self.assertEqual(self.ns["main"]({"SITE_DEPLOY_TOKEN": "tok", "GITHUB_SHA": "b" * 40}, opener), 1)
        self.assertTrue(out.call_args[0][0].startswith("::error"))
        self.assertNotIn("tok", out.call_args[0][0])


class IssueFormTests(unittest.TestCase):
    def test_software_form(self):
        text = read(os.path.join(REPO, ".github", "ISSUE_TEMPLATE", "submit-software.yml"))
        for needle in ("id: repository_url", "id: commit_or_tag", "id: license", "id: test_command", "id: ai_assistance",
                       "id: evidence", "id: scope", "submit directly by pull request", "never a strike against posting",
                       "P.E. seal", "https://github.com/gpt-cmdr/floodproofs-preprints/blob/main/AGENTS.md"):
            self.assertIn(needle, text)
        self.assertRegex(text, r"(?m)^name: ")
        self.assertRegex(text, r"(?m)^description: ")
        self.assertRegex(text, r"id: repository_url\n(?:.*\n)*?\s+required: true")


class RenameTests(unittest.TestCase):
    def test_new_repository_and_site(self):
        sys_path = os.path.join(REPO, "tools", "submit.py")
        self.assertIn('UPSTREAM = "gpt-cmdr/floodproofs-preprints"', read(sys_path))
        pubs = json.loads(read(os.path.join(REPO, "publishing", "publications.json")))
        self.assertEqual(pubs["schema"], "floodlean-publications/1")
        self.assertEqual(pubs["publications"][0]["url"], "https://floodproofs.com/papers/floodproofs-flagship.html")
        for rel in ("README.md", "AGENTS.md", "CONTRIBUTING.md", "SCREENING.md", ".github/ISSUE_TEMPLATE/config.yml",
                    ".github/pull_request_template.md", "prompts/screening-v1.md", "LICENSE", "LICENSE-DOCS"):
            text = read(os.path.join(REPO, *rel.split("/")))
            self.assertNotIn("floodlean-preprints", text, rel)
            self.assertNotIn("floodlean.com", text, rel)
            self.assertNotIn("FloodLean ", text, rel)


class Audit52HardeningTests(unittest.TestCase):
    def setUp(self):
        self.ns = load(COMMENT, "audit52_comment_under_test")

    def test_is_ours_strictly_matches_github_actions_bot_at_start(self):
        marker = self.ns["MARKER"]
        self.assertTrue(self.ns["is_ours"]({"user": {"login": "github-actions[bot]", "type": "Bot"}, "body": marker + "\nhi"}))
        self.assertFalse(self.ns["is_ours"]({"user": {"login": "coderabbitai[bot]", "type": "Bot"}, "body": marker + "\nhi"}))
        self.assertFalse(self.ns["is_ours"]({"user": {"login": "github-actions[bot]", "type": "Bot"}, "body": "quoted:\n" + marker}))

    def test_main_skips_stale_head_sha_run(self):
        tmp = tempfile.mkdtemp(prefix="floodproofs-stale-")
        self.addCleanup(shutil.rmtree, tmp, True)
        ev_path = os.path.join(tmp, "event.json")
        ev = {
            "action": "completed",
            "workflow_run": {
                "id": 99, "event": "pull_request", "conclusion": "cancelled",
                "head_sha": "1" * 40, "head_branch": "submit/x",
                "head_repository": {"owner": {"login": "author"}},
                "pull_requests": [{"number": 6}],
            },
        }
        with open(ev_path, "w", encoding="utf-8") as fh:
            json.dump(ev, fh)
        posted = []
        def fake_req(method, path, data=None, raw=False):
            if method == "GET" and path == "/repos/o/r/pulls/6":
                return {"number": 6, "head": {"sha": "2" * 40}}
            posted.append((method, path))
            return []
        env = {"GITHUB_REPOSITORY": "o/r", "GITHUB_EVENT_PATH": ev_path}
        with mock.patch("builtins.print") as out:
            rc = self.ns["main"](env, request=fake_req)
        self.assertEqual(rc, 0)
        self.assertEqual(posted, [])
        self.assertIn("superseded", out.call_args[0][0])

    def test_redirect_ssrf_and_nested_json_recursion_safety(self):
        safe = self.ns["_safe_redirect_url"]
        self.assertTrue(safe("https://objects.githubusercontent.com/artifact.zip"))
        self.assertFalse(safe("http://objects.githubusercontent.com/artifact.zip"))
        self.assertFalse(safe("https://127.0.0.1/artifact.zip"))
        self.assertFalse(safe("https://169.254.169.254/latest/meta-data"))
        self.assertFalse(safe("https://localhost/artifact.zip"))
        self.assertFalse(safe("https://host.internal/artifact.zip"))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("lean-report.json", "[" * 20000 + "]" * 20000)
        data = self.ns["collect"](
            [{"name": "lean-report-my-slug", "size_in_bytes": len(buf.getvalue())}],
            lambda art: buf.getvalue(),
        )
        self.assertIsNone(data["lean"]["my-slug"])
        self.assertEqual(self.ns["cell"]("a   @b   c"), "a b c")
        self.assertIsNone(self.ns["wanted"]("lean-report-my-slug\n"))
        with self.assertRaises(ValueError):
            self.ns["download"]({"archive_download_url": "https://api.github.com/repos/other/repo/actions/artifacts/1/zip"}, repo="o/r")


class ChecksBaseResolutionTests(unittest.TestCase):
    def test_checks_resolves_synthetic_merge_first_parent(self):
        text = code_only(read(CHECKS))
        self.assertEqual(text.count('git rev-parse --verify HEAD^2'), 3)
        self.assertEqual(text.count('git rev-parse HEAD^1'), 3)
        self.assertIn("BASE_SHA: ${{ steps.base.outputs.sha }}", text)
        self.assertNotRegex(text, r"(?m)^\s*BASE_SHA:\s*\$\{\{\s*github\.event\.pull_request\.base\.sha")


if __name__ == "__main__":
    unittest.main()
