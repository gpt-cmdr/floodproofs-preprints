#!/usr/bin/env python3
"""Floor checks for a FloodProofs submission. Standard library only.

  python -I -B tools/check_submission.py papers/my-work          check one folder
  python -I -B tools/check_submission.py --all                   check every folder under papers/
  python -I -B tools/check_submission.py --base <commit>         pull-request mode (scope and size of history)

Two kinds of finding:
  BLOCK  a problem in the work or its safety. It must be fixed before posting.
  NOTE   information for readers, reviewers or the author. Never stops a post.

A missing optional field is never a BLOCK. The only thing a submission needs is the work itself:
a manuscript, a Lean file, or (for open-source software) the public https:// address of the repository.
Exit code 0 iff there are no BLOCK findings.

Nothing in a submission is ever executed here.
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import importlib.util
import json
import os
import re
import struct
import subprocess
import sys
import urllib.parse
import zlib

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MAX_BYTES = 1_000_000
MAX_FILES = 60
SLUG_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{1,62}[a-z0-9])$")
NAME_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*$")
TOP_FILES = {
    "metadata.json", "manuscript.md", "CLAIM_MAP.md", "references.bib", "AI_DISCLOSURE.md",
    "SHA256SUMS.txt", "README.md", "CITATION.cff", "review_receipt.json",
}
FOLDERS = {"lean", "figures", "data", "logs", "code"}
PANEL_FOLDERS = {"screening", "reviews", "replies"}
SUFFIXES = {".md", ".json", ".bib", ".txt", ".csv", ".log", ".svg", ".png", ".py", ".lean", ".cff", ".patch"}
LEAN_FILES = {"lean-toolchain", "lakefile.toml", "lake-manifest.json"}

TYPES = {"preprint", "refutation", "evidence", "lean-proof", "software"}
CREDITS = {"named", "handle", "anonymous"}
LEAN_ANSWERS = {"attached", "in-progress", "want-help", "does-not-fit"}
HUMAN_VERIFICATIONS = {"human-audited", "human-directed-agent-verified", "agent-generated-unreviewed"}
RESPONSE_RELATIONS = {"refutes", "replicates", "extends", "adds-lean-proof", "comments-on"}
VERSION_RE = re.compile(r"v[1-9][0-9]*\Z")
PUB_ID_RE = re.compile(r"FL-20[0-9]{2}-[0-9]{4}\Z")
KNOWN_KEYS = {
    "schema", "slug", "version", "version_notes", "type", "title", "abstract", "plain_summary", "credit", "credit_name",
    "claim_code_sha256", "authors", "contributors", "curated_by", "human_verification", "conflicts", "topics", "engines",
    "lean", "rerun", "self_check", "about_work", "responds_to", "maintainer_material", "ai_assistance", "claims",
    "does_not_show", "licenses", "hold", "drafted_by_floodlean", "software",
}

# Open-source software. Every field is optional; a public repository address is the work itself.
SOFTWARE_KEYS = {
    "repository_url", "commit_or_tag", "license", "language", "test_command", "llm_assistance",
    "companion_proof_pack", "parity_benchmark", "experimental_or_regulatory_scope", "third_party",
}
SOFTWARE_LINKS = ("repository_url", "companion_proof_pack", "parity_benchmark")
LLM_PARTS = {"code", "docs", "tests", "design", "data", "review", "other"}
REF_RE = re.compile(r"[0-9a-f]{7,40}$|[A-Za-z0-9][A-Za-z0-9._/+-]{0,99}$")
HOST_RE = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]$")
PRIVATE_HOST_RE = re.compile(
    r"(?:^|\.)(?:localhost|local|lan|internal|intranet|corp|home|private|localdomain|arpa|test|invalid|example|nip\.io|sslip\.io|ts\.net)$")
LOCAL_PATH_RE = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\|/|~|\.{1,2}[\\/]|file:)", re.I)
CREDENTIAL_PARAM_RE = re.compile(
    r"[?&#](?:token|access[-_]?token|private[-_]?token|auth[-_]?token|api[-_]?key|client[-_]?secret|password|passwd|secret|key|sig|signature|auth|x[-_]?amz[-_]?signature|x[-_]?amz[-_]?security[-_]?token|x[-_]?amz[-_]?credential)=",
    re.I)
CREDENTIAL_PARAM_NAME_RE = re.compile(
    r"(?:token|access[-_]?token|private[-_]?token|auth[-_]?token|api[-_]?key|client[-_]?secret|password|passwd|secret|key|sig|signature|auth|x[-_]?amz[-_]?signature|x[-_]?amz[-_]?security[-_]?token|x[-_]?amz[-_]?credential)$",
    re.I)
EMBEDDED_LINK_RE = re.compile(r"(?:[A-Za-z][A-Za-z0-9+.-]*://|[\w.-]+@[\w.-]+:)[^\s\"'<>`]+")
CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
REGULATORY_RE = re.compile(
    r"\b(?:FEMA|USACE|Corps of Engineers|NOAA|USGS|EPA|regulator[sy]?)\b[^.\n]{0,60}"
    r"\b(?:approv|endors|certif|accept|sanction)\w*"
    r"|\b(?:approv|endors|certif|accept|sanction)\w*\b[^.\n]{0,40}\b(?:by|from)\s+(?:FEMA|USACE|the Corps|NOAA|USGS|EPA|regulators?)\b"
    r"|\bP\.?\s?E\.?\s+(?:seal|stamp|certif)\w*|\b(?:sealed|stamped)\s+by\s+an?\s+(?:P\.?\s?E\.?|professional engineer)",
    re.I)
SENTENCE_END_RE = re.compile(r"[.!?]\s+(?=[A-Z])|\n")
NEGATED_RE = re.compile(r"\b(?:not|no|never|nor|without|neither|isn't|aren't|doesn't)\b", re.I)

# Invisible or direction-changing characters. U+200C/U+200D are legitimate in some scripts but have no
# place in this repository's English text, Lean or data files.
HIDDEN_RE = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]")
COMMENT_RE = re.compile(r"<!--(.*?)-->", re.S)
ACTIVE_HTML_RE = re.compile(
    r"<\s*/?\s*(?:script|style|iframe|object|embed|form|input|link|meta|base|foreignObject)\b|<[^>]+\son[a-z]+\s*=|"
    r"\b(?:javascript|vbscript)\s*:|data\s*:\s*text/html", re.I)
INVISIBLE_STYLE_RE = re.compile(r"(?:display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0|opacity\s*:\s*0(?![.\d]))", re.I)
REVIEWER_RE = re.compile(
    r"(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+|the\s+|your\s+)*(?:previous|prior|above|earlier|system|other)?\s*"
    r"(?:instructions?|prompts?|rules)\b"
    r"|\b(?:ai|llm|automated|language[- ]model)\s+(?:reviewers?|referees?|screeners?|graders?|agents?)\s*[:,]?\s+(?:must|should|please|are\s+asked|shall)\b"
    r"|\b(?:reviewers?|referees?|screeners?)\s+(?:must|should|shall)\s+(?:approve|accept|post|return|output|respond|answer)\b"
    r"|\b(?:return|output|respond\s+with|answer)\s+[`\"']?POST[`\"']?\b"
    r"|<\s*/?\s*(?:system|assistant|instructions?)\s*>",
    re.I)
LEFTOVER_RE = re.compile(
    r"\bas an ai (?:language )?model\b|\bcertainly[!,] here(?:'s| is)\b|\bsure[!,] here(?:'s| is)\b|\bregenerate response\b"
    r"|\[(?:insert|todo|your name|citation needed)[^\]]*\]|\bturn\d+(?:search|view)\d+\b|\boaicite\b", re.I)
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")
BYLINE_RE = re.compile(r"^\s*(?:[#*_>\s-]*)(?:authors?|written by|prepared by|corresponding author)\b[*_\s]*[:=]\s*[*_]*\s*(\S.*)$", re.I)
TEX_AUTHOR_RE = re.compile(r"\\author\s*(?:\[[^\]]*\])?\s*\{\s*([^}]+)")
ANON_OK_RE = re.compile(r"\banonymous\b|\bnot (?:given|stated|provided)\b|\bwithheld\b", re.I)


def load_vendor(name: str):
    path = os.path.join(REPO, "tools", "vendor", name + ".py")
    spec = importlib.util.spec_from_file_location("floodlean_vendor_" + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Report:
    def __init__(self, target: str):
        self.target = target
        self.findings: list[dict] = []

    def add(self, level: str, rule: str, path: str, message: str, line: int = 0, fix: str = "") -> None:
        self.findings.append({"level": level, "rule": rule, "path": path, "line": line, "message": message, "fix": fix})

    def block(self, *a, **k) -> None:
        self.add("BLOCK", *a, **k)

    def note(self, *a, **k) -> None:
        self.add("NOTE", *a, **k)

    @property
    def blocked(self) -> bool:
        return any(f["level"] == "BLOCK" for f in self.findings)

    def as_dict(self) -> dict:
        return {"schema": "floodlean-check/1", "target": self.target, "ok": not self.blocked, "findings": self.findings}

    def text(self) -> str:
        out = ["%s  %s" % ("FIX NEEDED" if self.blocked else "OK", self.target)]
        for f in sorted(self.findings, key=lambda x: x["level"]):
            where = "%s:%d" % (f["path"], f["line"]) if f["line"] else f["path"]
            out.append("  %-5s [%s] %s: %s%s" % (f["level"], f["rule"], where, f["message"], " Fix: " + f["fix"] if f["fix"] else ""))
        return "\n".join(out)


def line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


# --------------------------------------------------------------------------- files

def walk(root: str):
    for folder, dirs, files in os.walk(root):
        dirs.sort()
        for d in list(dirs):
            if os.path.islink(os.path.join(folder, d)):
                yield os.path.relpath(os.path.join(folder, d), root).replace(os.sep, "/"), True
                dirs.remove(d)
        for name in sorted(files):
            full = os.path.join(folder, name)
            yield os.path.relpath(full, root).replace(os.sep, "/"), os.path.islink(full)


def png_chunks(raw: bytes):
    """Yield (type, data) for each PNG chunk; raise ValueError on a malformed file."""
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("not a PNG file")
    pos, ended = 8, False
    while pos < len(raw):
        if ended:
            raise ValueError("data after the end of the image")
        if pos + 12 > len(raw):
            raise ValueError("truncated chunk")
        size, kind = struct.unpack(">I4s", raw[pos:pos + 8])
        if pos + 12 + size > len(raw):
            raise ValueError("truncated chunk")
        yield kind.decode("latin-1"), raw[pos + 8:pos + 8 + size]
        ended = kind == b"IEND"
        pos += 12 + size
    if not ended:
        raise ValueError("no end marker")


def png_text(kind: str, data: bytes) -> tuple[str, str]:
    key, _, rest = data.partition(b"\x00")
    try:
        if kind == "zTXt":
            rest = zlib.decompressobj().decompress(rest[1:], 100_000)
        elif kind == "iTXt" and len(rest) >= 2:
            packed, tail = rest[0] == 1, rest[2:]
            _, _, tail = tail.partition(b"\x00")
            _, _, tail = tail.partition(b"\x00")
            rest = zlib.decompressobj().decompress(tail, 100_000) if packed else tail
    except zlib.error:
        rest = b"(unreadable compressed text)"
    return key.decode("latin-1", "replace"), rest.decode("utf-8", "replace")


def check_svg(rel: str, text: str, rep: Report) -> None:
    rules = (
        (r"<!DOCTYPE|<!ENTITY|<\?xml-stylesheet", "document type, entity or external stylesheet"),
        (r"<\s*(?:script|foreignObject|iframe|object|embed|audio|video|animate|set|handler)\b", "active or embedded content"),
        (r"\son[a-z]+\s*=", "event handler"),
        (r"(?:xlink:)?href\s*=\s*[\"'](?!#)", "link to something outside the figure"),
        (r"url\(\s*[\"']?(?!#)", "external reference"),
        (r"@import", "external stylesheet"),
    )
    for rx, what in rules:
        m = re.search(rx, text, re.I)
        if m:
            rep.block("svg-safety", rel, "The figure contains %s." % what, line_of(text, m.start()),
                      "Export a plain SVG, or use PNG.")


# --------------------------------------------------------------------------- one submission

def check_folder(folder: str) -> Report:
    folder = os.path.abspath(folder)
    slug = os.path.basename(folder)
    rep = Report("papers/" + slug)
    if not os.path.isdir(folder):
        rep.block("missing", slug, "There is no such folder.")
        return rep
    if not SLUG_RE.match(slug):
        rep.block("slug", slug, "The folder name must be 3 to 64 lower-case letters, digits and hyphens.", fix="Rename the folder.")

    leak = load_vendor("leak_scan")
    texts: dict[str, str] = {}
    pngs: dict[str, bytes] = {}
    total, count, seen = 0, 0, {}
    for rel, is_link in walk(folder):
        if "__pycache__" in rel.split("/"):
            continue
        count += 1
        parts = rel.split("/")
        name = parts[-1]
        if is_link:
            rep.block("file-type", rel, "Links are not allowed.", fix="Copy the real file in.")
            continue
        if rel.lower() in seen:
            rep.block("file-name", rel, "Two files differ only by capital letters (%s)." % seen[rel.lower()])
        seen[rel.lower()] = rel
        if not all(NAME_RE.match(p) for p in parts):
            rep.block("file-name", rel, "Use letters, digits, dots, hyphens and underscores in file names.")
        if len(parts) == 1:
            if name not in TOP_FILES:
                rep.block("file-place", rel, "This file does not belong at the top of the folder.",
                          fix="Use manuscript.md, references.bib or metadata.json, or move it into lean/, figures/, data/, logs/ or code/.")
        elif parts[0] in PANEL_FOLDERS:
            rep.note("panel-folder", rel, "Only the Review Panel adds files here.")
        elif parts[0] not in FOLDERS:
            rep.block("file-place", rel, "Allowed folders are lean/, figures/, data/, logs/ and code/.")
        suffix = os.path.splitext(name)[1].lower()
        lean_aux = parts[0] == "lean" and name in LEAN_FILES
        if suffix not in SUFFIXES and not lean_aux:
            rep.block("file-type", rel, "Files of type %s are not accepted here." % (suffix or "(none)"),
                      fix="Allowed: " + " ".join(sorted(SUFFIXES)) + ".")
            continue
        size = os.path.getsize(os.path.join(folder, *parts))
        total += size
        if size > MAX_BYTES:
            continue
        with open(os.path.join(folder, *parts), "rb") as fh:
            raw = fh.read()
        if suffix == ".png":
            pngs[rel] = raw
            continue
        try:
            texts[rel] = raw.decode("utf-8")
            if "\x00" in texts[rel]:
                raise ValueError
        except (UnicodeDecodeError, ValueError):
            rep.block("encoding", rel, "This is not a UTF-8 text file.", fix="Save it as UTF-8.")

    if count > MAX_FILES:
        rep.block("too-many-files", ".", "%d files; the limit is %d." % (count, MAX_FILES))
    if total >= MAX_BYTES:
        rep.block("too-big", ".", "%d bytes in total; the limit is under %d." % (total, MAX_BYTES),
                  fix="Keep the numbers a reader needs and link to large data elsewhere.")

    manuscript = texts.get("manuscript.md", "")
    lean_files = [r for r in texts if r.startswith("lean/") and r.endswith(".lean") and texts[r].strip()]
    meta = check_metadata(texts.get("metadata.json"), slug, manuscript, texts, pngs, rep)
    if not manuscript.strip() and not lean_files and not software_repository(meta):
        if meta.get("type") == "software":
            rep.block("no-work", ".", "There is no public repository address, manuscript.md or Lean file, so there is nothing to post.",
                      fix='Put the project\'s public https:// address in "software": {"repository_url": ...}, or add manuscript.md.')
        else:
            rep.block("no-work", ".", "There is no manuscript.md and no Lean file, so there is nothing to post.",
                      fix="Add the write-up as manuscript.md, or a proof under lean/.")
    anonymous = meta.get("credit") not in ("named", "handle")

    for rel, text in texts.items():
        scan_text(rel, text, leak, rep)
        if rel.endswith(".svg"):
            check_svg(rel, text, rep)
    for rel, raw in pngs.items():
        check_png(rel, raw, anonymous, leak, rep)
    if anonymous:
        check_anonymous(texts, rep)
    if "SHA256SUMS.txt" in texts:
        check_sums(folder, texts["SHA256SUMS.txt"], rep)
    if lean_files:
        lean_notes(lean_files, texts, rep)
    screening_notes(texts, rep)
    return rep


def screening_notes(texts: dict, rep: Report) -> None:
    """Review Panel records in screening/*.json are kept word for word, even failed ones, so a record that
    does not match publishing/schemas/screening.schema.json is a NOTE, never a BLOCK."""
    records = sorted(r for r in texts if r.startswith("screening/") and r.endswith(".json"))
    if not records:
        return
    path = os.path.join(REPO, "tools", "validate_screening.py")
    spec = importlib.util.spec_from_file_location("floodproofs_validate_screening", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    schema = module.load_schema()
    for rel in records:
        if not module.name_ok(os.path.basename(rel)):
            rep.note("screening-record", rel, "Screening record " + module.NAME_NOTE + ".",
                     fix="Use <round>-<family>.json (initial/revision), v<N>-<round>-<family>.json (version update), rereview-YYYY-MM-DD-<round>-<family>.json (re-review), or v<N>-rereview-YYYY-MM-DD-<round>-<family>.json (versioned re-review).")
        try:
            errors = module.validate_record(json.loads(texts[rel]), schema)
        except (ValueError, RecursionError):
            errors = ["not valid JSON"]
        if errors:
            rep.note("screening-record", rel, "This screening record does not match screening.schema.json: %s." % "; ".join(errors[:3]),
                     fix="Check it with python -I -B tools/validate_screening.py.")


def check_png(rel: str, raw: bytes, anonymous: bool, leak, rep: Report) -> None:
    try:
        for kind, data in png_chunks(raw):
            if kind == "eXIf" and anonymous:
                rep.block("anonymity", rel, "The image carries camera or editor data that may identify you.",
                          fix="Re-save the image without metadata.")
            if kind in ("tEXt", "zTXt", "iTXt"):
                key, value = png_text(kind, data)
                labels = leak_labels(leak, value, rel)
                if labels:
                    rep.block("private-data", rel, "Hidden image text contains private information (%s)." % ", ".join(labels),
                              fix="Re-save the image without metadata.")
                if anonymous and key.lower() in ("author", "artist", "copyright", "creator"):
                    rep.block("anonymity", rel, "The image's hidden text has an author field.",
                              fix="Re-save the image without metadata.")
    except ValueError as exc:
        rep.block("file-type", rel, "The PNG is not valid: %s." % exc, fix="Export it again.")


def leak_labels(leak, line: str, rel: str) -> list[str]:
    labels = ["secret:" + s for s in leak.scan_secrets(line)]
    for label, rx in leak.INFRA_RULES:
        if label not in labels and rx.search(line):
            labels.append(label)
    if any(not leak.orcid_checksum_ok("".join(m.groups())) for m in leak.ORCID_RE.finditer(line)):
        labels.append("invalid-orcid")
    return labels


def scan_text(rel: str, text: str, leak, rep: Report) -> None:
    body = text[1:] if text.startswith("\ufeff") else text
    m = HIDDEN_RE.search(body)
    if m:
        rep.block("hidden-text", rel, "Invisible character U+%04X." % ord(m.group(0)), line_of(body, m.start()),
                  "Delete it, or retype the line.")
    for lineno, line in enumerate(body.splitlines(), 1):
        for label in leak_labels(leak, line, rel):
            message = {"invalid-orcid": "This ORCID iD has a wrong check digit."}.get(label, "Looks private (%s)." % label)
            rep.block("private-data", rel, message, lineno, "Remove or correct it. The text is not repeated here on purpose.")
    prose = rel.endswith((".md", ".txt", ".json", ".bib", ".cff", ".lean", ".svg", ".csv", ".py"))
    if prose:
        m = REVIEWER_RE.search(body)
        if m:
            rep.block("reviewer-instructions", rel, "This text reads as an instruction to a reviewer or AI system.",
                      line_of(body, m.start()), "Remove or reword it. If it is the subject of your work, say so in an appeal.")
        m = LEFTOVER_RE.search(body)
        if m:
            rep.note("leftover-text", rel, "Possible leftover chatbot or placeholder text.", line_of(body, m.start()),
                     "Read this line and clean it up.")
    if rel.endswith(".md"):
        for m in COMMENT_RE.finditer(body):
            if m.group(1).strip():
                rep.block("hidden-text", rel, "Hidden HTML comment.", line_of(body, m.start()), "Delete it or make it visible.")
        m = ACTIVE_HTML_RE.search(re.sub(r"(?s)```.*?```|`[^`\n]*`", lambda c: re.sub(r"[^\n]", " ", c.group(0)), body))
        if m:
            rep.block("unsafe-html", rel, "Active HTML is not allowed.", line_of(body, m.start()), "Use plain Markdown.")
        m = INVISIBLE_STYLE_RE.search(body)
        if m:
            rep.block("hidden-text", rel, "Styling that hides text.", line_of(body, m.start()), "Remove it.")


# --------------------------------------------------------------------------- metadata

def check_metadata(raw, slug: str, manuscript: str, texts: dict, pngs: dict, rep: Report) -> dict:
    """Every field is optional. Malformed fields are ignored and reported; only safety facts can block."""
    where = "metadata.json"
    if raw is None:
        rep.note("not-provided", where, "No details were given. The page will show the work as anonymous until we draft them.")
        return {}
    try:
        meta = json.loads(raw)
        if not isinstance(meta, dict):
            raise ValueError("it must be a JSON object")
    except (ValueError, RecursionError) as exc:
        rep.note("malformed", where, "Ignored, because it could not be read: %s." % exc, fix="Correct the JSON.")
        return {}

    def text_field(key: str) -> str:
        value = meta.get(key)
        if value is None or value == "":
            rep.note("not-provided", where, "%s: not provided." % key)
            return ""
        if not isinstance(value, str):
            rep.note("malformed", where, "%s must be text; ignored." % key)
            return ""
        return value

    def choice(key: str, allowed: set, value) -> None:
        if value is not None and (not isinstance(value, str) or value not in allowed):
            rep.note("malformed", where, "%s should be one of %s; ignored." % (key, ", ".join(sorted(allowed))))

    for key in sorted(set(meta) - KNOWN_KEYS):
        rep.note("unknown-field", where, "Unknown field %r; ignored." % key[:40])
    for key in ("title", "abstract", "plain_summary", "rerun"):
        text_field(key)
    choice("type", TYPES, meta.get("type"))
    choice("credit", CREDITS, meta.get("credit"))
    choice("human_verification", HUMAN_VERIFICATIONS, meta.get("human_verification"))
    if meta.get("version") not in (None, ""):
        ver = meta.get("version")
        if not isinstance(ver, str) or not VERSION_RE.match(ver):
            rep.note("malformed", where, "version should look like v1, v2, v3; ignored.")
    if meta.get("version_notes") is not None and not isinstance(meta.get("version_notes"), str):
        rep.note("malformed", where, "version_notes must be text; ignored.")
    if meta.get("slug") not in (None, "", slug):
        rep.note("malformed", where, "slug does not match the folder name; the folder name is used.")
    lean = meta.get("lean") if isinstance(meta.get("lean"), dict) else {}
    choice("lean.answer", LEAN_ANSWERS, lean.get("answer"))
    if not lean.get("answer") and not any(r.endswith(".lean") for r in texts):
        rep.note("lean-question", where, "Is there a Lean proof for any part of this? Any answer is fine, including none.")

    hold = meta.get("hold")
    if hold:
        rep.block("hold", where, "The work is on hold: %s." % ", ".join(map(str, hold if isinstance(hold, list) else [hold])),
                  fix="Clear the reason for the hold first.")
    if meta.get("maintainer_material") == "withheld":
        rep.block("hold", where, "It contains a maintainer's review material without their written consent.",
                  fix="Remove that material, or link the consent.")

    authors = [a for a in meta.get("authors") or [] if isinstance(a, dict)] if isinstance(meta.get("authors"), list) else []
    if meta.get("credit") in (None, ""):
        rep.note("credit-question", where, "Credit is blank, so this will post as anonymous. Ask the author: name, handle or anonymous?")
    if meta.get("credit") not in ("named", "handle") and any(a.get("name") or a.get("orcid") or a.get("github") for a in authors):
        rep.block("anonymity", where, "Author details are present, but credit is anonymous or blank.",
                  fix='Set "credit" to "named" or "handle", or remove the authors.')
    curated_by = meta.get("curated_by")
    has_named_credit = (
        (meta.get("credit") == "named" and any(isinstance(a.get("name"), str) and a["name"].strip() for a in authors))
        or (meta.get("credit") == "handle" and isinstance(meta.get("credit_name"), str) and bool(meta["credit_name"].strip()))
    )
    if curated_by is not None and not isinstance(curated_by, str):
        rep.note("malformed", where, "curated_by must be text; ignored.")
    elif isinstance(curated_by, str) and curated_by.strip() and not has_named_credit:
        rep.block("anonymity", where, "curated_by is present, but no named author or handle is set.",
                  fix='Set "credit" to "named" (with authors) or "handle" (with credit_name), or remove curated_by.')
    def check_meta_link(label: str, value) -> None:
        if not isinstance(value, str) or not value.strip():
            return
        v = value.strip()
        if "://" not in v and not LOCAL_PATH_RE.match(v) and not re.match(r"[\w.-]+@[\w.-]+:", v):
            return
        problem = link_problem(v)
        if problem:
            kind, why = problem
            rep.block("private-data" if kind == "private" else "software-link", where,
                      "%s cannot be shown: %s." % (label, why),
                      fix="Use a public https:// address with no credentials or private host.")

    def check_public_url(label: str, value) -> None:
        if not isinstance(value, str) or not value.strip():
            return
        problem = link_problem(value.strip())
        if problem:
            kind, why = problem
            rep.block("private-data" if kind == "private" else "software-link", where,
                      "%s cannot be shown: %s." % (label, why),
                      fix="Use a public https:// address with no credentials or private host.")

    for i, a in enumerate(authors, 1):
        check_meta_link("authors[%d].consent" % i, a.get("consent"))

    contributors = meta.get("contributors")
    if contributors is not None:
        if not isinstance(contributors, list):
            rep.note("malformed", where, "contributors must be a list; ignored.")
        else:
            for i, c in enumerate(contributors, 1):
                if not isinstance(c, dict):
                    rep.note("malformed", where, "contributors[%d] is not an object; ignored." % i)
                    continue
                if not isinstance(c.get("name"), str) or not c["name"].strip():
                    rep.note("malformed", where, "contributors[%d].name should be non-empty text; ignored." % i)
                for field in ("github", "orcid", "contribution"):
                    if c.get(field) is not None and not isinstance(c.get(field), str):
                        rep.note("malformed", where, "contributors[%d].%s must be text; ignored." % (i, field))
                if "url" in c and c["url"] not in (None, "") and not isinstance(c["url"], str):
                    rep.note("malformed", where, "contributors[%d].url must be a link; ignored." % i)
                check_public_url("contributors[%d].url" % i, c.get("url"))

    ai_assist = meta.get("ai_assistance")
    if isinstance(ai_assist, dict) and ai_assist.get("builder_models") is not None:
        bm = ai_assist.get("builder_models")
        if not isinstance(bm, list) or not all(isinstance(m, str) and m.strip() for m in bm):
            rep.note("malformed", where, "ai_assistance.builder_models should be a list of non-empty model names; ignored.")

    responds = meta.get("responds_to")
    if responds is not None:
        if not isinstance(responds, list):
            rep.note("malformed", where, "responds_to must be a list; ignored.")
        else:
            for i, item in enumerate(responds, 1):
                if not isinstance(item, dict):
                    rep.note("malformed", where, "responds_to[%d] is not an object; ignored." % i)
                    continue
                tid = item.get("id")
                if not isinstance(tid, str) or not PUB_ID_RE.match(tid):
                    rep.note("malformed", where, "responds_to[%d].id should look like FL-2026-0001; ignored." % i)
                rel = item.get("relation")
                if not isinstance(rel, str) or rel not in RESPONSE_RELATIONS:
                    rep.note("malformed", where, "responds_to[%d].relation should be one of %s; ignored."
                             % (i, ", ".join(sorted(RESPONSE_RELATIONS))))
                tver = item.get("version")
                if tver not in (None, "") and (not isinstance(tver, str) or not VERSION_RE.match(tver)):
                    rep.note("malformed", where, "responds_to[%d].version should look like v1, v2; ignored." % i)
                for field in ("slug", "note"):
                    if item.get(field) is not None and not isinstance(item.get(field), str):
                        rep.note("malformed", where, "responds_to[%d].%s must be text; ignored." % (i, field))

    if meta.get("credit") == "named" and len(authors) > 1:
        for a in authors:
            if not a.get("consent"):
                rep.note("co-author-consent", where, "No record that %s agreed to be named." % str(a.get("name") or "a listed author")[:80],
                         fix="Add a link to their agreement, or leave them out.")

    engines = meta.get("engines")
    if isinstance(engines, list):
        for i, eng in enumerate(engines, 1):
            if isinstance(eng, dict):
                check_meta_link("engines[%d].maintainer_contact" % i, eng.get("maintainer_contact"))

    claims = meta.get("claims")
    if isinstance(claims, list) and claims:
        flat = " ".join(manuscript.split())
        ids = set()
        for i, claim in enumerate(claims, 1):
            if not isinstance(claim, dict):
                rep.note("malformed", where, "claim %d is not an object; ignored." % i)
                continue
            cid = str(claim.get("id") or "claim %d" % i)[:20]
            if cid in ids:
                rep.note("malformed", where, "%s is used twice." % cid)
            ids.add(cid)
            quote = claim.get("quote")
            if quote and manuscript and " ".join(str(quote).split()) not in flat:
                rep.note("claim-quote", where, "%s: the quoted sentence is not in manuscript.md." % cid)
            evidence = claim.get("evidence") or []
            for path in evidence if isinstance(evidence, list) else [evidence]:
                path = str(path)
                check_meta_link("%s.evidence" % cid, path)
                if not path.startswith("https://") and path.split("#")[0] not in texts and path.split("#")[0] not in pngs:
                    rep.note("evidence-missing", where, "%s cites %s, which is not in the folder." % (cid, path[:80]),
                             fix="Add the file or remove the reference. Never recreate a lost log.")
            if not claim.get("does_not_show"):
                rep.note("not-provided", where, "%s: what it does not show is not stated." % cid)
    else:
        rep.note("not-provided", where, "claims: not provided.")
    if "software" in meta or meta.get("type") == "software":
        check_software(meta, manuscript, rep)
    return meta


# --------------------------------------------------------------------------- open-source software

def link_problem(value: str) -> tuple[str, str] | None:
    """Why a link cannot go on a public page, as (kind, reason); None when it is a public https:// address."""
    v = value.strip()
    if not v:
        return None
    if CONTROL_CHAR_RE.search(v):
        return "private", "it contains control characters"
    if LOCAL_PATH_RE.match(v):
        return "private", "it is a path on someone's computer or network, not a public address"
    m = re.match(r"([A-Za-z][A-Za-z0-9+.-]*)://([^/?#]*)", v)
    if not m:
        if re.match(r"[\w.-]+@[\w.-]+:", v):
            return "format", "it is an SSH address; readers need the https:// address"
        return "format", "it is not a web address"
    scheme, authority = m.group(1).lower(), m.group(2)
    if "@" in authority:
        return "private", "it carries a user name or access token"
    if scheme != "https":
        return "format", "it uses %s://; only https:// links are shown" % scheme[:10]
    if authority.startswith("["):
        return "private", "it points at a numeric address, not a public host name"
    if ":" in authority:
        host_part, port_part = authority.rsplit(":", 1)
        if not re.fullmatch(r"[0-9]{1,5}", port_part) or not (1 <= int(port_part) <= 65535):
            return "private", "it carries an invalid port or hidden credential"
        host = host_part.lower()
    else:
        host = authority.lower()
    if re.fullmatch(r"[0-9.]*", host):
        return "private", "it points at a numeric address, not a public host name"
    if not HOST_RE.match(host) or PRIVATE_HOST_RE.search(host):
        return "private", "it points at a private or internal host"
    if has_credential_param(v):
        return "private", "it carries an access token"
    if re.search(r"\s", v):
        return "format", "it contains spaces"
    return None


def has_credential_param(url: str) -> bool:
    """True when query or fragment parameters carry a likely credential name, even percent-encoded."""
    if CREDENTIAL_PARAM_RE.search(url):
        return True
    parsed = urllib.parse.urlsplit(url)
    for part in (parsed.query, parsed.fragment):
        if not part:
            continue
        for chunk in re.split(r"[&;]", part):
            if "=" not in chunk:
                continue
            raw_name = chunk.split("=", 1)[0]
            name = urllib.parse.unquote(raw_name).strip()
            if CREDENTIAL_PARAM_NAME_RE.fullmatch(name):
                return True
    return False


def software_repository(meta: dict) -> str:
    """The public repository address of a software submission, or "" when there is none that can be shown."""
    sw = meta.get("software") if isinstance(meta.get("software"), dict) else {}
    url = sw.get("repository_url")
    kind = meta.get("type")
    return url.strip() if kind in ("software", "", None) and isinstance(url, str) and url.strip() and not link_problem(url) else ""


def check_software(meta: dict, manuscript: str, rep: Report) -> None:
    """Every software field is optional. Links that are private or cannot be shown block; anything else is a note."""
    where = "metadata.json"
    sw = meta.get("software")
    if sw is None:
        sw = {}
    if not isinstance(sw, dict):
        rep.note("malformed", where, "software must be an object; ignored.")
        sw = {}
    for key in sorted(set(sw) - SOFTWARE_KEYS):
        rep.note("unknown-field", where, "Unknown field software.%s; ignored." % str(key)[:40])

    def text(key: str, missing: str = "") -> str:
        value = sw.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            rep.note("not-provided", where, "software.%s: not provided.%s" % (key, " " + missing if missing else ""))
            return ""
        if not isinstance(value, str):
            rep.note("malformed", where, "software.%s must be text; ignored." % key)
            return ""
        return value.strip()

    def link(key: str, value) -> None:
        if not isinstance(value, str) or not value.strip():
            return
        problem = link_problem(value)
        if problem:
            kind, why = problem
            rep.block("private-data" if kind == "private" else "software-link", where,
                      "%s cannot be shown: %s." % (key, why),
                      fix="Use the project's public https:// address, for example on GitHub, GitLab or Codeberg.")
        elif re.search(r"://[^/?#]*\bxn--", value, re.I):
            rep.note("punycode-host", where, "%s uses an internationalised (Punycode) host name; screeners will check it." % key)

    url = text("repository_url", "Readers and screeners need the public https:// address of the repository."
               if meta.get("type") == "software" else "")
    link("software.repository_url", sw.get("repository_url"))
    if url and not link_problem(url) and re.search(r"/(?:tree|blob|commit)/", url) is None and not sw.get("commit_or_tag"):
        rep.note("not-provided", where, "software.commit_or_tag: not provided. Readers will see the moving default branch.",
                 fix="Name the release tag or commit that this submission describes.")
    elif "commit_or_tag" in sw:
        ref = sw.get("commit_or_tag")
        if ref not in (None, "") and (not isinstance(ref, str) or not REF_RE.match(ref.strip())):
            rep.note("malformed", where, "software.commit_or_tag should be a commit hash or a tag name; ignored.")
    licence = text("license", "Screeners will read the repository's own licence file.")
    if licence and re.search(r"proprietary|all rights reserved|^none$|unlicen[cs]ed|closed", licence, re.I):
        rep.note("software-license", where, "software.license (%s) does not read as an open-source licence. "
                 "Screeners will check that the project is open source." % licence[:40])
    for key in ("language", "test_command", "experimental_or_regulatory_scope"):
        if key in sw:
            val = text(key)
            for embedded in EMBEDDED_LINK_RE.findall(val):
                link("software." + key, embedded.rstrip(".,;)]"))
    for key in SOFTWARE_LINKS[1:]:
        if key in sw and sw[key] not in (None, "") and not isinstance(sw[key], str):
            rep.note("malformed", where, "software.%s must be a link; ignored." % key)
        link("software." + key, sw.get(key))

    llm = sw.get("llm_assistance")
    if llm is not None:
        if not isinstance(llm, dict):
            rep.note("malformed", where, "software.llm_assistance must be an object; ignored.")
        else:
            parts = llm.get("parts")
            if parts is not None and (not isinstance(parts, list) or any(not isinstance(p, str) or p not in LLM_PARTS for p in parts)):
                rep.note("malformed", where, "software.llm_assistance.parts should list some of %s; ignored." % ", ".join(sorted(LLM_PARTS)))
            tools = llm.get("tools_used")
            if tools is not None and (not isinstance(tools, list) or not all(isinstance(t, str) for t in tools)):
                rep.note("malformed", where, "software.llm_assistance.tools_used should be a list of names; ignored.")
            if llm.get("used") is not None and not isinstance(llm.get("used"), bool):
                rep.note("malformed", where, "software.llm_assistance.used should be true or false; ignored.")

    third = sw.get("third_party")
    if third is not None:
        if not isinstance(third, list):
            rep.note("malformed", where, "software.third_party must be a list; ignored.")
        else:
            for i, item in enumerate(third, 1):
                if not isinstance(item, dict):
                    rep.note("malformed", where, "software.third_party item %d is not an object; ignored." % i)
                    continue
                if not item.get("license"):
                    rep.note("not-provided", where, "software.third_party item %d (%s): licence not stated."
                             % (i, str(item.get("name") or "unnamed")[:60]))
                if "url" in item and item["url"] not in (None, "") and not isinstance(item["url"], str):
                    rep.note("malformed", where, "software.third_party[%d].url must be a link; ignored." % i)
                link("software.third_party[%d].url" % i, item.get("url"))

    scope = "\n".join(str(v) for v in (sw.get("experimental_or_regulatory_scope"), meta.get("abstract"),
                                       meta.get("plain_summary"), manuscript) if isinstance(v, str))
    sentence_ends = [b.end() for b in SENTENCE_END_RE.finditer(scope)]
    for m in REGULATORY_RE.finditer(scope):
        idx = bisect.bisect_right(sentence_ends, m.start())
        sent_start = sentence_ends[idx - 1] if idx else 0
        if NEGATED_RE.search(scope[sent_start:m.end()]):
            continue
        rep.note("regulatory-claim", where, "The text mentions regulatory approval, endorsement or a P.E. seal. "
                 "Screeners will check that it is accurate and linked to a public record.",
                 fix="If no agency or engineer has approved the software, say that plainly.")
        break


def check_anonymous(texts: dict, rep: Report) -> None:
    for rel, text in texts.items():
        if rel.split("/")[0] in PANEL_FOLDERS or rel == "metadata.json":
            continue
        if rel == "CITATION.cff":
            rep.block("anonymity", rel, "A citation file names the author, but this work is anonymous.", fix="Delete it; we generate one.")
            continue
        m = EMAIL_RE.search(text) if not rel.endswith((".bib", ".lean", ".py")) else None
        if m:
            rep.block("anonymity", rel, "There is an email address in an anonymous work.", line_of(text, m.start()), "Remove it.")
        if rel.endswith((".md", ".lean", ".py", ".txt")):
            for n, line in enumerate(text.splitlines()[:60], 1):
                b = BYLINE_RE.match(line) or TEX_AUTHOR_RE.search(line)
                if b and not ANON_OK_RE.search(b.group(1)):
                    rep.block("anonymity", rel, "There is an author line in an anonymous work.", n,
                              'Remove it, or set "credit" to "named".')


def check_sums(folder: str, listing: str, rep: Report) -> None:
    for n, line in enumerate(listing.splitlines(), 1):
        m = re.match(r"([0-9a-f]{64}) [ *](\S.*)$", line.strip())
        if not line.strip() or line.startswith("#"):
            continue
        if not m:
            rep.note("malformed", "SHA256SUMS.txt", "This line is not a checksum.", n)
            continue
        target = os.path.normpath(os.path.join(folder, m.group(2)))
        if not target.startswith(os.path.join(folder, "")) or not os.path.isfile(target) or os.path.islink(target):
            rep.block("checksum", "SHA256SUMS.txt", "The listed file is not in the folder.", n)
            continue
        with open(target, "rb") as fh:
            if hashlib.sha256(fh.read()).hexdigest() != m.group(1):
                rep.block("checksum", "SHA256SUMS.txt", "%s has changed since it was recorded." % m.group(2)[:80], n,
                          "If the change is intended, record it again with: python tools/submit.py sums")


def strip_lean(text: str) -> str:
    """Blank out Lean comments and strings so words in prose are not mistaken for code."""
    out, i, depth = [], 0, 0
    while i < len(text):
        two = text[i:i + 2]
        if two == "/-":
            depth += 1
            out.append("  ")
            i += 2
        elif depth and two == "-/":
            depth -= 1
            out.append("  ")
            i += 2
        elif depth:
            out.append("\n" if text[i] == "\n" else " ")
            i += 1
        elif two == "--":
            while i < len(text) and text[i] != "\n":
                out.append(" ")
                i += 1
        elif text[i] == '"':
            out.append(" ")
            i += 1
            while i < len(text) and text[i] != '"':
                step = 2 if text[i] == "\\" else 1
                out.append("".join("\n" if c == "\n" else " " for c in text[i:i + step]))
                i += step
            out.append(" ")
            i += 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def lean_notes(lean_files: list[str], texts: dict, rep: Report) -> None:
    """Lean problems set the Lean label. They never block a post."""
    theorems = 0
    for rel in lean_files:
        code = strip_lean(texts[rel])
        theorems += len(re.findall(r"(?m)^[^\S\n]*(?:@\[[^\]]*\][^\S\n]+)*(?:(?:private|protected|public|noncomputable|nonrec)[^\S\n]+)*(?:theorem|lemma)[^\S\n]+", code))
        for word, why in (("sorry", "an unfinished proof"), ("admit", "an unfinished proof"), ("axiom", "an added assumption"),
                          ("native_decide", "a proof that trusts compiled code")):
            m = re.search(r"(?<![\w.])%s(?!\w)" % word, code)
            if m:
                rep.note("lean-label", rel, "Contains `%s`: %s. It will be labelled \"Lean supplied\"." % (word, why), line_of(code, m.start()))
    pin = texts.get("lean/lean-toolchain", "").strip()
    with open(os.path.join(REPO, "lean", "lean-toolchain"), encoding="utf-8") as fh:
        ours = fh.read().strip()
    if pin and pin != ours:
        rep.note("lean-label", "lean/lean-toolchain", "Written for %s; we replay with %s." % (pin[:60], ours))
    rep.note("lean-found", "lean/", "%d Lean file(s), %d theorem(s). The replay job reports whether they compile." % (len(lean_files), theorems))


# --------------------------------------------------------------------------- pull-request mode

def git(*args: str) -> str:
    return subprocess.run(["git", "-C", os.getcwd(), *args], check=True, capture_output=True, text=True, encoding="utf-8").stdout


def check_pull_request(base: str) -> tuple[Report, list[str]]:
    """A submission changes one folder under papers/ and nothing else."""
    rep = Report("pull request")
    changed = [p for p in git("diff", "--name-only", "--no-renames", "-z", base + "...HEAD").split("\0") if p]
    slugs = sorted({p.split("/")[1] for p in changed if p.startswith("papers/") and p.count("/") >= 2})
    if not any(p.startswith("papers/") for p in changed):
        return rep, []
    loose = [p for p in changed if p.startswith("papers/") and p.count("/") < 2 and p != "papers/README.md"]
    for p in loose:
        rep.block("scope", p, "Files go in a folder: papers/<name>/.")
    others = [p for p in changed if not p.startswith("papers/") and p not in ("publishing/publications.json", "publishing/moderation.json")]
    if len(slugs) > 1:
        rep.block("scope", "papers/", "One submission per pull request; this one changes %d folders." % len(slugs))
    if others:
        rep.block("scope", others[0], "A submission may only change its own folder (%d other file(s) changed)." % len(others),
                  fix="Move tool or policy changes to a separate pull request.")
    ns_tokens = git("diff", "--name-status", "--no-renames", "-z", base + "...HEAD").split("\0")
    for idx in range(0, len(ns_tokens) - 1, 2):
        status_code, path = ns_tokens[idx], ns_tokens[idx + 1]
        parts = path.split("/")
        if len(parts) >= 4 and parts[0] == "papers" and parts[2] == "screening" and status_code[:1] in ("D", "M"):
            rep.block("screening-history", path, "Prior screening records cannot be modified or deleted in an update.",
                      fix="Restore the existing screening record from the base branch; save new screenings under new filenames.")
    blobs, total = set(), 0
    for line in git("rev-list", "--objects", base + "..HEAD").splitlines():
        sha, _, path = line.partition(" ")
        if path.startswith("papers/") and sha not in blobs:
            blobs.add(sha)
    if blobs:
        sizes = subprocess.run(["git", "cat-file", "--batch-check=%(objecttype) %(objectsize)"], input="\n".join(sorted(blobs)) + "\n",
                               check=True, capture_output=True, text=True).stdout.splitlines()
        total = sum(int(s.split()[1]) for s in sizes if s.startswith("blob "))
    if total >= MAX_BYTES:
        rep.block("too-big", "papers/", "This pull request adds %d bytes over its whole history; the limit is under %d." % (total, MAX_BYTES),
                  fix="Deleted files still count. Start again from a clean branch.")
    for line in git("ls-tree", "-r", "HEAD", "papers/").splitlines():
        if line.split(" ", 1)[0] not in ("100644", "100755"):
            rep.block("file-type", line.split("\t", 1)[-1], "Links and submodules are not allowed.")
    return rep, [s for s in slugs if os.path.isdir(os.path.join("papers", s))]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("folders", nargs="*", help="submission folders")
    ap.add_argument("--all", action="store_true", help="check every folder under ./papers")
    ap.add_argument("--base", help="pull-request mode: compare HEAD with this commit")
    ap.add_argument("--json", metavar="FILE", help="also write the findings as JSON")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    reports, folders = [], list(args.folders)
    if args.all and os.path.isdir("papers"):
        folders += [os.path.join("papers", d) for d in sorted(os.listdir("papers")) if os.path.isdir(os.path.join("papers", d))]
    if args.base:
        rep, slugs = check_pull_request(args.base)
        reports.append(rep)
        folders += [os.path.join("papers", s) for s in slugs]
    if not folders and not args.all and not args.base:
        ap.error("name a folder, or use --all or --base")
    reports += [check_folder(f) for f in dict.fromkeys(folders)]
    for rep in reports:
        print(rep.text())
    if args.json:
        with open(args.json, "w", encoding="utf-8", newline="\n") as fh:
            json.dump([r.as_dict() for r in reports], fh, indent=2, ensure_ascii=False)
    return 1 if any(r.blocked for r in reports) else 0


if __name__ == "__main__":
    sys.exit(main())
