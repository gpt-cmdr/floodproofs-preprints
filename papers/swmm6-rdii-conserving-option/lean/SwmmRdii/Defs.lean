-- Copyright 2026 Robert Dickinson. MIT licence (this file's Lean code and proofs).
-- The C excerpts quoted in comments below, and the logic `uhOrd` and `uhSum` transcribe, come from
-- EPA SWMM 5.2.4 `rdii.c` (US Environmental Protection Agency), which is in the public domain
-- under 17 USC 105: https://github.com/USEPA/Stormwater-Management-Model . The USEPA does not
-- endorse this work.
/-!
# RTK unit hydrograph of EPA SWMM 5.2.4 (`rdii.c`), transcribed over exact rationals

`uhOrd` is `getUnitHydOrd` (rdii.c 1411-1442). `uhSum` is what the `while (p < pMax)` loop of
`getUnitHydConvol` (rdii.c 1358-1407) adds up for ONE rain interval holding a unit depth of
excess rain, with `r = 1`:

    t = ((double)(p) - 0.5) * (double)rainInterval;
    u = getUnitHydOrd(j, m, k, t) * UnitHyd[j].r[m][k];
    rdii += u * v;

`u` is a rate in depth per hour that the engine holds for one rain interval of `h` seconds, so
each ordinate returns `u * h / 3600` of depth. `uhSum t1 tB h n` is therefore the fraction of
`R * rain` that comes back out after `n` ordinates. Mass is conserved exactly when it equals 1.

Times are in seconds: `t1` is `tPeak`, `tB` is `tBase`, `h` is `rainInterval`.
-/
namespace SwmmRdii

/-- `MAX(f, 0.0)` with the macro from `macros.h`: `(((x)>=(y)) ? (x) : (y))`. -/
def max0 (f : Rat) : Rat := if f ≥ 0 then f else 0

/-- `getUnitHydOrd`, rdii.c 1411-1442, line for line. -/
def uhOrd (t1 tB t : Rat) : Rat :=
  if t ≥ tB then 0                                   -- if ( t >= tBase ) return 0.0;
  else
    max0 (if t ≤ t1 then t / t1                      -- if ( t <= t1 ) f = t / t1;
          else 1 - (t - t1) / (tB - t1))             -- else f = 1.0 - (t - t1) / t2;
      * (2 / tB * 3600)                              -- qPeak = 2. / tBase * 3600.0;

/-- Mid-point time of UH period `p`: `((double)(p) - 0.5) * (double)rainInterval`. -/
def midT (h : Rat) (p : Nat) : Rat := ((p : Rat) - 1 / 2) * h

/-- Depth returned by ordinates `p = 1 .. n` for a unit depth of excess rain and `r = 1`. -/
def uhSum (t1 tB h : Rat) : Nat → Rat
  | 0 => 0
  | n + 1 => uhSum t1 tB h n + uhOrd t1 tB (midT h (n + 1)) * (h / 3600)

end SwmmRdii
