#!/usr/bin/env python3
"""Corpus statistics quoted in Section 6 of the manuscript.

Usage: python -I -B corpus_stats.py <manifest.json> [<expected-dir containing */oracle.json>]
Reads only; verifies nothing about file bytes (use the corpus's own fetch_corpus.py for that).
"""
import collections
import glob
import json
import os
import sys

m = json.load(open(sys.argv[1], encoding="utf-8"))
e = m["entries"]
print("manifest version", m["version"], "entries", len(e), "distinct sha256", len({x["sha256"] for x in e}))
print("total bytes", sum(x["bytes"] for x in e))
print("extensions", dict(collections.Counter(os.path.splitext(x["path"])[1] for x in e)))
print("mode", dict(collections.Counter(x.get("mode") for x in e)))
prof = collections.Counter(p for x in e for p in x["profiles"])
print("profile membership", dict(prof), "profile sizes", {k: v for k, v in m["profiles"].items()})
print("kinds", dict(collections.Counter(x.get("detection", {}).get("expected_kind") for x in e)))
print("not_published", len(m["not_published"]))
if len(sys.argv) > 2:
    paths = [p for pat in ("*/oracle.json", "*/*/oracle.json", "*/*/*/oracle.json") for p in glob.glob(os.path.join(sys.argv[2], pat))]
    groups, gens, errs, cases = collections.Counter(), collections.Counter(), 0, 0
    for p in paths:
        o = json.load(open(p, encoding="utf-8"))
        gens[json.dumps(o["generator"], sort_keys=True)] += 1
        for c in o["cases"]:
            cases += 1
            groups[c.get("group")] += 1
            errs += "error" in c
    print("oracle files", len(paths), "cases", cases, "error-cases", errs)
    print("case groups", dict(groups))
    for g, n in gens.items():
        print("generator x%d: %s" % (n, g))
