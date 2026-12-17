"""Exact-rational transcription of rdii.c getUnitHydOrd + the getUnitHydConvol loop
for one unit pulse of rain, EPA SWMM 5.2.4.  Returns S = (RDII depth out)/(R * rain depth in)."""
from fractions import Fraction as F
import itertools, sys

def ord_(t1, tB, t):
    # rdii.c 1411-1442
    if t >= tB: return F(0)
    qPeak = F(2) / tB * 3600
    t2 = tB - t1
    if t <= t1: f = F(t) / t1
    else:       f = 1 - F(t - t1) / t2
    return max(f, F(0)) * qPeak

def S_loop(t1, tB, h, pMax=None):
    # rdii.c 1005-1030 (single month): maxPeriods = tBase/rainInterval + 1 ; loop p = 1 .. pMax-1
    if pMax is None: pMax = tB // h + 1
    s = F(0)
    for p in range(1, pMax):
        t = (F(p) - F(1, 2)) * h
        s += ord_(t1, tB, t) * F(h, 3600)       # in/hr held for h seconds
    return s

def S_closed(t1, tB, h, b=None):
    t2 = tB - t1
    if b is None: b = tB // h
    # a' = number of mid-points on the rising limb = round-half-up... (p-1/2)h <= t1
    a = (2 * t1 + h) // (2 * h)
    a = min(a, b)
    d = t1 - a * h
    e = tB - b * h
    return 1 + F(d * d, t1 * t2) - F(e * e, tB * t2)

if __name__ == "__main__":
    bad = 0; n = 0
    for h in range(1, 41):
        for t1 in range(h, 6 * h + 1):
            for t2 in range(h, 6 * h + 1):
                tB = t1 + t2
                n += 1
                if S_loop(t1, tB, h) != S_closed(t1, tB, h):
                    bad += 1
                    if bad < 5: print("MISMATCH", h, t1, tB, S_loop(t1, tB, h), S_closed(t1, tB, h))
    print("triples checked", n, "mismatches", bad)
    # extremes under the engine's own guarantee h <= t1, h <= t2
    best = max(((S_loop(t1, t1 + t2, h), h, t1, t2) for h in range(1, 41)
                for t1 in range(h, 6*h+1) for t2 in range(h, 6*h+1)))
    worst = min(((S_loop(t1, t1 + t2, h), h, t1, t2) for h in range(1, 41)
                for t1 in range(h, 6*h+1) for t2 in range(h, 6*h+1)))
    print("max S", best, float(best[0])); print("min S", worst, float(worst[0]))
    exact_misaligned = [(h,t1,t2) for h in range(1, 41) for t1 in range(h, 6*h+1) for t2 in range(h, 6*h+1)
                        if S_loop(t1,t1+t2,h)==1 and (t1%h or (t1+t2)%h)]
    print("exact but misaligned:", len(exact_misaligned), exact_misaligned[:5])
