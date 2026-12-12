#!/usr/bin/env python3
"""Bounded exhaustive differential check of the integer segment-contact predicate.

Mirrors `intersects` / `orient` in `src/python/tile_repair.rs` (ras-commander-fast-hdf @ 3ec9ea4,
lines 16-36) using Python's unbounded integers, and compares it with an independent
closed-segment intersection oracle built from exact rational arithmetic (fractions.Fraction).

SCOPE: every (a, b, c, d) with coordinates in {0..N}^2 (N=5 by default: 36^4 = 1,679,616 quadruples,
including every collinear, overlapping, touching and zero-length-segment case on that grid).
This is a BOUNDED TEST, not a proof over Z^2 and not a Lean theorem.

Run: python -I -B exhaustive_intersects_check.py [N]
"""
import sys
from fractions import Fraction
from itertools import product


def orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def rust_intersects(a, b, c, d):
    if (max(a[0], b[0]) < min(c[0], d[0]) or max(c[0], d[0]) < min(a[0], b[0])
            or max(a[1], b[1]) < min(c[1], d[1]) or max(c[1], d[1]) < min(a[1], b[1])):
        return False
    ab_c, ab_d, cd_a, cd_b = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return ((ab_c == 0 or ab_d == 0 or (ab_c < 0) != (ab_d < 0))
            and (cd_a == 0 or cd_b == 0 or (cd_a < 0) != (cd_b < 0)))


def on_segment(p, a, b):
    """Exact: p lies on the closed segment a-b (a == b allowed)."""
    if orient(a, b, p) != 0:
        return False
    return min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])


def oracle(a, b, c, d):
    """Independent exact oracle: closed segments share a point (rational parametric solve)."""
    r = (b[0] - a[0], b[1] - a[1])
    s = (d[0] - c[0], d[1] - c[1])
    if r == (0, 0):
        return on_segment(a, c, d)
    if s == (0, 0):
        return on_segment(c, a, b)
    den = r[0] * s[1] - r[1] * s[0]
    if den != 0:  # non-parallel: unique line intersection, test both parameters in [0, 1]
        t = Fraction((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0], den)
        u = Fraction((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0], den)
        return 0 <= t <= 1 and 0 <= u <= 1
    # parallel: intersect only if collinear and the closed intervals overlap
    if orient(a, b, c) != 0:
        return False
    return on_segment(a, c, d) or on_segment(b, c, d) or on_segment(c, a, b) or on_segment(d, a, b)


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    pts = list(product(range(n + 1), repeat=2))
    total = mismatches = true_cnt = degenerate = 0
    for a, b, c, d in product(pts, repeat=4):
        total += 1
        got, want = rust_intersects(a, b, c, d), oracle(a, b, c, d)
        true_cnt += want
        degenerate += (a == b) or (c == d)
        if got != want:
            mismatches += 1
            if mismatches <= 5:
                print("MISMATCH", a, b, c, d, "rust=", got, "oracle=", want)
    print("grid={0}..{1}^2 quadruples={2} intersecting={3} with_zero_length_segment={4} mismatches={5}".format(
        0, n, total, true_cnt, degenerate, mismatches))
    sys.exit(1 if mismatches else 0)


if __name__ == "__main__":
    main()
