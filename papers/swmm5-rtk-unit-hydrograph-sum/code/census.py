"""Grid census (inputs, not real models): what fraction of (T, K) pairs lose or gain RDII volume
at each wet step, using the engine's own double arithmetic for the seconds (rdii.c 376-378)."""
from fractions import Fraction as F
from model import S_loop, ord_
import json, statistics

def secs(T, K):
    tBase = T * (1.0 + K)
    return int(T * 3600.), int(tBase * 3600.)

def S_fix(t1, tB, h):                      # proposed form: period p gets cum(p h) - cum((p-1) h), ceil(tB/h) periods
    def cum(t):
        if t >= tB: return F(1)
        if t <= t1: return F(t * t, t1 * tB)
        return 1 - F((tB - t) ** 2, (tB - t1) * tB)
    n = -(-tB // h)
    return sum(cum(p * h) - cum((p - 1) * h) for p in range(1, n + 1)), [cum(p * h) - cum((p - 1) * h) for p in range(1, n + 1)]

Ts = [round(0.25 + 0.05 * i, 2) for i in range(0, 116)]      # 0.25 .. 6.00 h
Ks = [round(0.5 + 0.1 * i, 1) for i in range(0, 56)]         # 0.5 .. 6.0
out = {}
for wet in (60, 300, 900, 3600):
    dev = []; trunc = 0; nfix_bad = 0; aligned = 0; aligned_same = 0
    for T in Ts:
        for K in Ks:
            t1, tB = secs(T, K)
            if tB != round(T * (1 + K) * 3600): trunc += 1
            h = min(wet, t1, tB - t1)
            s = S_loop(t1, tB, h)
            dev.append(float(s) - 1)
            sf, per = S_fix(t1, tB, h)
            if sf != 1: nfix_bad += 1
            if t1 % h == 0 and tB % h == 0:
                aligned += 1
                cur = [ord_(t1, tB, (F(p) - F(1, 2)) * h) * F(h, 3600) for p in range(1, tB // h + 1)]
                if cur == per: aligned_same += 1
    n = len(dev); a = [abs(x) for x in dev]
    out[wet] = dict(pairs=n, aligned=aligned, aligned_fix_identical=aligned_same, tBase_truncated=trunc,
        over_0p1pct=sum(x > 1e-3 for x in a), over_1pct=sum(x > 1e-2 for x in a), over_5pct=sum(x > 5e-2 for x in a),
        min_pct=round(min(dev) * 100, 3), max_pct=round(max(dev) * 100, 3), median_abs_pct=round(statistics.median(a) * 100, 4),
        fix_not_one=nfix_bad)
    print(f"wet {wet:5d}s", out[wet])
json.dump(out, open("census.json", "w"), indent=1)
