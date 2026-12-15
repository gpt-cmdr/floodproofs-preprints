"""Run each deck through EPA SWMM 5.2.4, read the saved RDII interface file at full REAL4
precision, and compare (RDII volume)/(R x rain volume) with the exact value from model.py."""
import subprocess, struct, sys, os, re, hashlib, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fractions import Fraction as F
from model import S_loop
from gen_decks import CASES, R
EXE = sys.argv[1]
# optional second argument CONSERVING: the decks were written with RDII_UH_METHOD CONSERVING,
# so the expected value is 1 wherever tBase >= tPeak, and the report must echo the method
METHOD = sys.argv[2].upper() if len(sys.argv) > 2 else "MIDPOINT"
AREA_M2 = 1000 * 10000.0
RAIN_M  = 0.010                      # 10 mm/h for 1 h
RAINVOL = AREA_M2 * RAIN_M           # m3

def secs(T, K):                      # rdii.c 376-378, same double arithmetic
    tBase = T * (1.0 + K)
    return int(T * 3600.), int(tBase * 3600.)
def wet_s(w):
    h, m, s = w.split(":"); return int(h) * 3600 + int(m) * 60 + int(s)

def read_rdii(path):
    b = open(path, "rb").read()
    assert b[:10] == b"SWMM5-RDII"
    step, n = struct.unpack_from("<ii", b, 10)
    off = 18 + 4 * n
    rec = 8 + 4 * n
    vol = 0.0; nrec = 0; first = last = None
    while off + rec <= len(b):
        d, = struct.unpack_from("<d", b, off)
        q = struct.unpack_from("<%df" % n, b, off + 8)
        vol += sum(q) * step * 0.3048**3         # file holds CFS (rdii.c 1467-1472) -> m3
        first = d if first is None else first; last = d; nrec += 1
        off += rec
    return step, vol, nrec, first, last

rows = []
for name, (T, K, wet, note) in CASES.items():
    for f in (name + ".rpt", name + ".out", name + ".rdii"):
        if os.path.exists(f): os.remove(f)
    p = subprocess.run([EXE, name + ".inp", name + ".rpt", name + ".out"], capture_output=True, text=True)
    rpt = open(name + ".rpt").read()
    err = re.findall(r"ERROR \d+.*", rpt)
    row = dict(case=name, T=T, K=K, wet=wet, errors=err)
    if not err:
        step, vol, nrec, first, last = read_rdii(name + ".rdii")
        m = re.search(r"Sewershed Rainfall \.+\s+([\d.]+)\s+([\d.]+)", rpt)
        m2 = re.search(r"RDII Produced \.+\s+([\d.]+)\s+([\d.]+)", rpt)
        m3 = re.search(r"RDII Ratio \.+\s+([\d.]+)", rpt)
        m4 = re.search(r"RDII Inflow \.+\s+([\d.]+)\s+([\d.]+)", rpt)
        m5 = re.findall(r"Continuity Error \(%\) \.+\s+(-?[\d.]+)", rpt)
        t1, tB = secs(T, K); w = wet_s(wet)
        h = w
        if t1 > 0: h = min(h, t1)
        if t1 > 0 and tB - t1 > 0: h = min(h, tB - t1)
        exact = S_loop(t1, tB, h) if tB > 0 else None
        if METHOD == "CONSERVING" and tB >= t1 > 0:
            exact = F(1)
        echo = re.search(r"RDII UH Method \.+ (\w+)", rpt)
        # rpt_method_echo was added after the 2026-12-08 runs; data/results.json and
        # data/results_v6.json were written before it and do not carry this field.
        row["rpt_method_echo"] = echo.group(1) if echo else None
        row.update(tPeak=t1, tBase=tB, interval=h, engine_S=vol / (R * RAINVOL),
                   exact_S=(float(exact) if exact is not None else None),
                   exact_frac=str(exact), rpt_rain_ML=float(m.group(2)), rpt_rdii_ML=float(m2.group(2)),
                   rpt_ratio=float(m3.group(1)), routing_rdii_ML=float(m4.group(2)) if m4 else None,
                   records=nrec, routing_continuity_pct=float(m5[-1]) if m5 else None, out_sha=hashlib.sha256(open(name + ".out", "rb").read()).hexdigest()[:16])
    rows.append(row)

print(f"{'case':15s} {'tPeak':>6s} {'tBase':>6s} {'h':>5s} {'exact S (Lean/model)':>22s} {'engine S':>11s} {'diff':>10s} {'rpt ratio':>9s} {'rpt rain':>9s} {'rpt RDII':>9s} {'routed':>8s} {'cont %':>7s}")
for r in rows:
    if r["errors"]: print(f"{r['case']:15s} ENGINE ERROR: {r['errors']}"); continue
    ex = r["exact_S"]
    print(f"{r['case']:15s} {r['tPeak']:6d} {r['tBase']:6d} {r['interval']:5d} {r['exact_frac']:>12s} {ex if ex is not None else float('nan'):9.6f} {r['engine_S']:11.7f} {(r['engine_S']-ex) if ex is not None else float('nan'):+10.2e} {r['rpt_ratio']:9.3f} {r['rpt_rain_ML']:9.3f} {r['rpt_rdii_ML']:9.3f} {r['routing_rdii_ML']:8.3f} {r['routing_continuity_pct']:7.3f}")
want_echo = "CONSERVING" if METHOD == "CONSERVING" else None
bad_echo = [r["case"] for r in rows if not r["errors"] and r.get("rpt_method_echo") != want_echo]
print("report echo of RDII_UH_METHOD:", "as expected (%s) in every deck" % want_echo if not bad_echo
      else "WRONG in %s" % bad_echo)
worst = max(abs(r["engine_S"] - r["exact_S"]) for r in rows if not r["errors"] and r["exact_S"] is not None)
print("largest |engine S - expected S|: %.2e" % worst)
# null control: the same deck run twice must give byte-identical .out and .rdii
import shutil
shutil.copy("A_aligned.inp", "A_repeat.inp")
open("A_repeat.inp","w").write(open("A_aligned.inp").read().replace("A_aligned.rdii","A_repeat.rdii"))
subprocess.run([EXE, "A_repeat.inp", "A_repeat.rpt", "A_repeat.out"], capture_output=True)
h = lambda f: hashlib.sha256(open(f,"rb").read()).hexdigest()[:16]
ctrl = dict(out_A=h("A_aligned.out"), out_repeat=h("A_repeat.out"), rdii_A=h("A_aligned.rdii"), rdii_repeat=h("A_repeat.rdii"))
ctrl["identical"] = ctrl["out_A"] == ctrl["out_repeat"] and ctrl["rdii_A"] == ctrl["rdii_repeat"]
print("null control (A run twice):", ctrl)
json.dump(dict(rows=rows, null_control=ctrl), open("results.json", "w"), indent=1)
