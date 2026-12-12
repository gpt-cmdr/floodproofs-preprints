#!/usr/bin/env python3
"""Rust source inventory used for Section 7.2 of the manuscript.

Usage: python -I -B count_rust_inventory.py <path-to-ras-commander-fast-hdf-checkout>
Prints, per directory: (files, total_lines, source_lines, test_attributes).
"source lines" = non-blank lines that are not comment-only (//, /* ... */).
"test_attributes" = lines matching #[test] (static count; not the executed-test count).
"""
import os,re,sys
root=sys.argv[1]
def sloc(p):
    n=0;t=0
    inblock=False
    for line in open(p,encoding='utf-8',errors='replace'):
        t+=1
        s=line.strip()
        if not s: continue
        if inblock:
            if '*/' in s: inblock=False
            continue
        if s.startswith('//'): continue
        if s.startswith('/*'):
            if '*/' not in s: inblock=True
            continue
        n+=1
    return t,n
def scan(sub, excl=()):
    f=0;L=0;S=0;T=0
    for d,ds,fs in os.walk(os.path.join(root,sub)):
        rel=os.path.relpath(d,root).replace(os.sep,'/')
        if any(rel.startswith(e) for e in excl): continue
        for x in fs:
            if x.endswith('.rs'):
                p=os.path.join(d,x); t,n=sloc(p); f+=1;L+=t;S+=n
                T+=len(re.findall(r'^\s*#\[(?:test|tokio::test|rstest)\b',open(p,encoding='utf-8',errors='replace').read(),re.M))
    return f,L,S,T
for sub,ex in [('src',('src/python','src/exports')),('src/python',()),('src/exports',()),('src',()),('tests',()),('examples',()),('vendor',()),('vendor/freestiler-core',())]:
    print(sub,ex,scan(sub,ex))
