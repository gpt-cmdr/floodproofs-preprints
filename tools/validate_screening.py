#!/usr/bin/env python3
"""Validate Review Panel screening records. Standard library only.

  python -I -B tools/validate_screening.py papers/<slug>/screening/*.json
  python -I -B tools/validate_screening.py --all          every papers/*/screening/*.json

Each record is one reviewer's answer to prompts/screening-v1.md, saved as
papers/<slug>/screening/<round>-<family>.json. It must match
publishing/schemas/screening.schema.json (`floodlean-screening/1`). Beyond the schema shape this checks:
  - `commit` is a full 40-hex commit;
  - `POST` has zero BLOCKER findings;
  - every BLOCKER has a concrete, non-empty `fix`;
  - the file name follows <round>-<family>.json (a NOTE otherwise; never an error).

Exit code 0 iff every file is valid. Nothing in a record is ever executed.
"""

from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA_PATH = os.path.join(REPO, "publishing", "schemas", "screening.schema.json")
COMMIT_RE = re.compile(r"[0-9a-f]{40}\Z")
NAME_RE = re.compile(r"(?:v[1-9][0-9]*-)?(?:rereview-([0-9]{4}-[0-9]{2}-[0-9]{2})-)?[1-9][0-9]{0,2}-[a-z0-9][a-z0-9._-]{0,62}\.json\Z")
NAME_NOTE = "file name should be <round>-<family>.json, v<N>-<round>-<family>.json, rereview-YYYY-MM-DD-<round>-<family>.json, or v<N>-rereview-YYYY-MM-DD-<round>-<family>.json (e.g. 1-claude.json)"
MAX_BYTES = 512 * 1024


def valid_calendar_date(value: str) -> bool:
    try:
        dt.date.fromisoformat(value)
        return True
    except ValueError:
        return False


def valid_screened_at(value: str) -> bool:
    if len(value) == 10:
        return valid_calendar_date(value)
    if len(value) == 20 and value.endswith("Z"):
        try:
            dt.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
            return True
        except ValueError:
            return False
    return False


def name_ok(filename: str) -> bool:
    m = NAME_RE.match(filename)
    if not m:
        return False
    date_part = m.group(1)
    if date_part and not valid_calendar_date(date_part):
        return False
    return True


def load_schema(path: str = SCHEMA_PATH) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _type_ok(value, kind: str) -> bool:
    if kind == "string":
        return isinstance(value, str)
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "array":
        return isinstance(value, list)
    if kind == "object":
        return isinstance(value, dict)
    return True


def _check_object(obj, spec: dict, where: str, errors: list) -> None:
    """The subset of JSON Schema that screening.schema.json uses: type, required, properties,
    additionalProperties false, const, enum, pattern, minLength, maxLength, minimum, maxItems, items."""
    if "type" in spec and not _type_ok(obj, spec["type"]):
        errors.append("%s: expected %s" % (where, spec["type"]))
        return
    if "const" in spec and obj != spec["const"]:
        errors.append("%s: must be %s" % (where, json.dumps(spec["const"])))
    if "enum" in spec and obj not in spec["enum"]:
        errors.append("%s: must be one of %s" % (where, ", ".join(json.dumps(e) for e in spec["enum"])))
    if isinstance(obj, str):
        if "pattern" in spec:
            pat = spec["pattern"]
            if pat.startswith("^") and pat.endswith("$"):
                matched = re.fullmatch(pat[1:-1], obj) is not None
            else:
                matched = re.search(pat, obj) is not None
            if not matched:
                errors.append("%s: does not match %s" % (where, pat))
        min_len = spec.get("minLength", 0)
        if len(obj) < min_len or (min_len >= 1 and not obj.strip()):
            errors.append("%s: must not be empty" % where)
        if "maxLength" in spec and len(obj) > spec["maxLength"]:
            errors.append("%s: longer than %d characters" % (where, spec["maxLength"]))
    if isinstance(obj, int) and not isinstance(obj, bool) and "minimum" in spec and obj < spec["minimum"]:
        errors.append("%s: must be at least %s" % (where, spec["minimum"]))
    if isinstance(obj, list):
        if "maxItems" in spec and len(obj) > spec["maxItems"]:
            errors.append("%s: at most %d items" % (where, spec["maxItems"]))
        for i, item in enumerate(obj):
            if "items" in spec:
                _check_object(item, spec["items"], "%s[%d]" % (where, i), errors)
    if isinstance(obj, dict):
        for key in spec.get("required", []):
            if key not in obj:
                errors.append("%s: missing required key %r" % (where, key))
        props = spec.get("properties", {})
        if spec.get("additionalProperties") is False:
            for key in obj:
                if key not in props:
                    errors.append("%s: unknown key %r" % (where, key))
        for key, sub in props.items():
            if key in obj:
                _check_object(obj[key], sub, "%s.%s" % (where, key) if where else key, errors)


def validate_record(record, schema: dict | None = None) -> list[str]:
    """Return a list of problems; empty means valid."""
    schema = schema or load_schema()
    errors: list[str] = []
    if not isinstance(record, dict):
        return ["the record must be a JSON object"]
    _check_object(record, schema, "", errors)
    errors = [e[2:] if e.startswith(": ") else e for e in errors]
    commit = record.get("commit")
    if isinstance(commit, str) and not COMMIT_RE.match(commit):
        if not any(e.startswith("commit:") for e in errors):
            errors.append("commit: must be a full 40-character lower-case hex commit")
    screened_at = record.get("screened_at")
    if isinstance(screened_at, str) and not any(e.startswith("screened_at:") for e in errors):
        if not valid_screened_at(screened_at):
            errors.append("screened_at: must be a valid calendar YYYY-MM-DD date or UTC YYYY-MM-DDTHH:MM:SSZ timestamp")
    findings = record.get("findings") if isinstance(record.get("findings"), list) else []
    blockers = [f for f in findings if isinstance(f, dict) and f.get("severity") == "BLOCKER"]
    decision = record.get("decision")
    if decision == "POST" and blockers:
        errors.append("decision: POST needs zero BLOCKER findings (found %d)" % len(blockers))
    if decision == "POST" and record.get("on_topic") is False:
        errors.append("on_topic: POST requires on_topic to be true")
    if decision == "FIX" and not blockers:
        errors.append("decision: FIX requires at least one BLOCKER finding")
    for i, f in enumerate(findings):
        if isinstance(f, dict) and f.get("severity") == "BLOCKER" and not str(f.get("fix") or "").strip():
            errors.append("findings[%d].fix: every BLOCKER needs a concrete fix an agent can carry out" % i)
    return errors


def validate_file(path: str, schema: dict | None = None) -> tuple[list[str], list[str]]:
    """(errors, notes) for one file."""
    notes = []
    if not name_ok(os.path.basename(path)):
        notes.append(NAME_NOTE)
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return ["file is larger than %d bytes" % MAX_BYTES], notes
        with open(path, encoding="utf-8") as fh:
            record = json.load(fh)
    except (OSError, UnicodeDecodeError, ValueError, RecursionError) as exc:
        return ["not readable JSON (%s)" % type(exc).__name__], notes
    return validate_record(record, schema), notes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("files", nargs="*", help="screening JSON files")
    ap.add_argument("--all", action="store_true", help="every papers/*/screening/*.json under the current folder")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    files = list(args.files)
    if args.all:
        files += sorted(glob.glob(os.path.join("papers", "*", "screening", "*.json")))
    if not files and not args.all:
        ap.error("name one or more files, or use --all")
    schema = load_schema()
    bad = 0
    for path in dict.fromkeys(files):
        errors, notes = validate_file(path, schema)
        print("%s  %s" % ("INVALID" if errors else "OK", path.replace(os.sep, "/")))
        for e in errors:
            print("  ERROR " + e)
        for n in notes:
            print("  NOTE  " + n)
        bad += bool(errors)
    print("%d file(s) checked, %d invalid." % (len(dict.fromkeys(files)), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
