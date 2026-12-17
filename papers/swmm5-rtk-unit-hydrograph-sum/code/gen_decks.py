"""Write the RDII test decks: gen_decks.py OUTDIR [MIDPOINT|CONSERVING].  SI units (LPS, mm/h, ha).  One rain gage, one junction with RDII,
one outfall.  One hour of rain at 10 mm/h, three days of simulation so every response finishes.
Only the SHORT unit hydrograph is used, R = 0.1, no initial abstraction."""
import sys, os
R = 0.1
CASES = {   # name: (T hours, K, wet step "h:mm:ss", note)
 "A_aligned":     (1.0,     2.0,    "0:05:00", "control: tPeak 3600, tBase 10800, interval 300"),
 "A2_aligned_1h": (1.0,     2.0,    "1:00:00", "control at an hourly step: tPeak 3600, tBase 10800, interval 3600"),
 "B_over_5min":   (0.125,   1.0,    "0:05:00", "tPeak 450, tBase 900, interval 300"),
 "C_over_1h_K1":  (1.5,     1.0,    "1:00:00", "tPeak 5400, tBase 10800, interval 3600"),
 "D_over_1h_K2":  (1.5,     2.0,    "1:00:00", "tPeak 5400, tBase 16200, interval 3600"),
 "E_under_1h":    (1.0,     1.9,    "1:00:00", "tPeak 3600, tBase 10440, interval 3600"),
 "F_under_worst": (0.65834, 0.5064, "0:20:00", "tPeak 2370, tBase 3570, interval 1200"),
 "G_typical":     (1.2,     2.0,    "0:05:00", "tPeak 4320, tBase (long)(12959.99..) = 12959, interval 300"),
 "H_trunc":       (0.15,    2.0,    "0:03:00", "tPeak 540, tBase (long)(1619.99..) = 1619, interval 180"),
 "I_K0":          (0.15,    0.0,    "0:05:00", "K = 0: tPeak = tBase = 540, interval 300"),
 "J_sub_divides": (0.5,     2.0,    "1:00:00", "interval 1800 < wet step 3600, divides it"),
 "K_sub_ragged":  (0.125,   1.0,    "0:10:00", "interval 450 < wet step 600, does not divide it"),
 "L_negK":        (1.0,    -0.5,    "0:05:00", "K < 0 is not rejected by validateRdii"),
}
TEMPLATE = """[TITLE]
RDII unit hydrograph sum test: {name}  ({note})

[OPTIONS]
FLOW_UNITS           LPS
INFILTRATION         HORTON
FLOW_ROUTING         KINWAVE
START_DATE           01/01/2026
START_TIME           00:00:00
REPORT_START_DATE    01/01/2026
REPORT_START_TIME    00:00:00
END_DATE             01/04/2026
END_TIME             00:00:00
DRY_DAYS             0
REPORT_STEP          00:05:00
WET_STEP             {wet}
{method_line}DRY_STEP             {wet}
ROUTING_STEP         30

[FILES]
SAVE RDII            {name}.rdii

[RAINGAGES]
RG1   INTENSITY   1:00   1.0   TIMESERIES   TS1

[JUNCTIONS]
J1    10.0   3.0   0   0   0

[OUTFALLS]
O1    9.0    FREE

[CONDUITS]
C1    J1   O1   200   0.013   0   0   0   0

[XSECTIONS]
C1    CIRCULAR   2.0   0   0   0   1

[HYDROGRAPHS]
UH1   RG1
UH1   ALL   SHORT   {R}   {T}   {K}

[RDII]
J1    UH1   1000

[TIMESERIES]
TS1   0:00   0
TS1   1:00   10
TS1   2:00   0

[REPORT]
INPUT      NO
CONTROLS   NO
NODES      ALL
LINKS      ALL
"""
if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    # optional second argument: MIDPOINT or CONSERVING writes the OpenSWMM 6 option
    # RDII_UH_METHOD into every deck (EPA SWMM 5.2.4 refuses that key with ERROR 205)
    method = sys.argv[2].upper() if len(sys.argv) > 2 else ""
    method_line = "RDII_UH_METHOD       %s\n" % method if method else ""
    for name, (T, K, wet, note) in CASES.items():
        open(os.path.join(out, name + ".inp"), "w").write(
            TEMPLATE.format(name=name, note=note, wet=wet, R=R, T=T, K=K, method_line=method_line))
    print(len(CASES), "decks written", ("with RDII_UH_METHOD " + method) if method else "")
