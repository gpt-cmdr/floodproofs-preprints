import SwmmRdii.Fix
import SwmmRdii.V6
-- `uhPeriod` below and the C++ quoted in the comment are adapted from the patch in
-- `code/rdii-uh-method-conserving.patch` (Robert Dickinson, with Claude), which modifies
-- `src/engine/hydrology/RDII.cpp` of the OpenSWMM Engine (branch swmm6_rel, commit 03becde):
--   Copyright 2026 Caleb Buahin. OpenSWMM Engine, Copyright 2026 HydroCouple Developers.
--   Licensed under the Apache License, Version 2.0 (see lean/LICENSE-APACHE-2.0.txt in this
--   submission, or http://www.apache.org/licenses/LICENSE-2.0). The upstream NOTICE is
--   reproduced in lean/THIRD_PARTY_NOTICES.md. Modified 2026-12-08 by Robert Dickinson (with
--   Claude): the added C++ function `RDIISolver::uhPeriodOrdinate` was transcribed into Lean 4
--   over exact rationals. These adapted portions remain under Apache-2.0.
-- Everything else in this file (the theorems and proofs): Copyright 2026 Robert Dickinson, MIT.
-- Portions of OpenSWMM derive from EPA SWMM, which is in the public domain (17 USC 105).
/-!
# `RDII_UH_METHOD CONSERVING` as patched into OpenSWMM 6

`uhPeriod` is `RDIISolver::uhPeriodOrdinate` (the function the patch adds to
`src/engine/hydrology/RDII.cpp`) for a triangle with `0 < tPeak ≤ tBase`, times the `h/3600`
by which the engine turns an ordinate held for one rain interval into depth:

    const double t0 = (period - 1) * ri;   const double t1 = period * ri;
    if (t0 >= tBase) return 0.0;
    if (t1 <= tp || (t0 >= tp && t1 <= tBase)) return uhOrdinate(uh, month, response, tMid);
    return (area(t1) - area(t0)) * 3600.0 / ri;

with `area` the same three branches as `uhCum`. Period `n + 1` covers `[n·h, (n+1)·h]`.

`uhPeriod_eq` proves each period returns the triangle's area over its interval, and
`v6_conserving_exact` that the `⌈tBase / h⌉` periods the patched `getMaxPeriods` keeps sum to
exactly 1 in the engine's integer seconds. Exact rationals; the engine's doubles are measured.
-/
namespace SwmmRdii

/-- Depth returned by period `n + 1` under CONSERVING, for unit excess rain and `r = 1`. -/
def uhPeriod (t1 tB h : Rat) (n : Nat) : Rat :=
  if (n : Rat) * h ≥ tB then 0                                           -- if (t0 >= tBase) return 0.0;
  else if ((n + 1 : Nat) : Rat) * h ≤ t1
        ∨ ((n : Rat) * h ≥ t1 ∧ ((n + 1 : Nat) : Rat) * h ≤ tB) then     -- one limb: mid-point
    uhOrd6 t1 tB (midT h (n + 1)) * (h / 3600)
  else                                                                   -- holds the peak or the end
    (uhCum t1 tB (((n + 1 : Nat) : Rat) * h) - uhCum t1 tB ((n : Rat) * h)) * 3600 / h * (h / 3600)

/-- Each period returns exactly the area of the unit triangle over its interval. -/
theorem uhPeriod_eq (t1 tB h : Rat) (n : Nat) (h1 : 0 < t1) (h12 : t1 ≤ tB) (hh : 0 < h) :
    uhPeriod t1 tB h n
      = uhCum t1 tB (((n + 1 : Nat) : Rat) * h) - uhCum t1 tB ((n : Rat) * h) := by
  have hB0 : 0 < tB := by grind
  have hs : ((n + 1 : Nat) : Rat) * h = (n : Rat) * h + h := by rw [natCast_succ]; grind
  unfold uhPeriod
  by_cases c0 : (n : Rat) * h ≥ tB
  · -- past the base: both running areas are 1
    have c1 : ((n + 1 : Nat) : Rat) * h ≥ tB := by rw [hs]; grind
    rw [if_pos c0]
    unfold uhCum
    rw [if_pos c1, if_pos c0]; grind
  · rw [if_neg c0]
    by_cases c1 : ((n + 1 : Nat) : Rat) * h ≤ t1
                  ∨ ((n : Rat) * h ≥ t1 ∧ ((n + 1 : Nat) : Rat) * h ≤ tB)
    · rw [if_pos c1, uhOrd6_eq t1 tB _ h1 hB0]
      rcases c1 with hr | ⟨hf0, hf1⟩
      · exact (cons_eq_mid_rise t1 tB h n h1 h12 hh hr).symm
      · have h12' : t1 < tB := by grind
        exact (cons_eq_mid_fall t1 tB h n h1 h12' hh hf0 hf1).symm
    · rw [if_neg c1]
      have hne : h ≠ 0 := by grind
      grind

/-- Sum of the first `n` CONSERVING periods. -/
def uhSumPeriod (t1 tB h : Rat) : Nat → Rat
  | 0 => 0
  | n + 1 => uhSumPeriod t1 tB h n + uhPeriod t1 tB h n

theorem uhSumPeriod_eq (t1 tB h : Rat) (h1 : 0 < t1) (h12 : t1 ≤ tB) (hh : 0 < h) (n : Nat) :
    uhSumPeriod t1 tB h n = uhSumCum t1 tB h n := by
  induction n with
  | zero => rfl
  | succ n ih =>
    show uhSumPeriod t1 tB h n + uhPeriod t1 tB h n
       = uhSumCum t1 tB h n + (uhCum t1 tB (((n + 1 : Nat) : Rat) * h) - uhCum t1 tB ((n : Rat) * h))
    rw [ih, uhPeriod_eq t1 tB h n h1 h12 hh]

/-- **The patched code conserves.** For any `0 < tPeak ≤ tBase` and any interval, once the
periods reach the base their sum is exactly 1. -/
theorem uhSumPeriod_exact (t1 tB h : Rat) (n : Nat) (h1 : 0 < t1) (h12 : t1 ≤ tB) (hh : 0 < h)
    (hn : tB ≤ (n : Rat) * h) : uhSumPeriod t1 tB h n = 1 := by
  rw [uhSumPeriod_eq t1 tB h h1 h12 hh, uhSumCum_exact t1 tB h n h1 h12 hn]

/-- The same in the engine's integer seconds, with the `⌈tBase / h⌉` periods that the patched
`getMaxPeriods` keeps. Covers misaligned peaks, base remainders, truncated bases and `K = 0`. -/
theorem v6_conserving_exact (t1 tB h : Nat) (hh : 0 < h) (h1 : 0 < t1) (h12 : t1 ≤ tB) :
    uhSumPeriod (t1 : Rat) (tB : Rat) (h : Rat) ((tB + h - 1) / h) = 1 := by
  rw [uhSumPeriod_eq _ _ _ (Rat.natCast_pos.mpr h1) (Rat.natCast_le_natCast.mpr h12)
    (Rat.natCast_pos.mpr hh)]
  exact engine_cum_exact t1 tB h hh h1 h12

/-! Kernel-computed values of the patched loop for the decks that MIDPOINT gets wrong. -/
theorem v6c_ex_over_5min    : uhSumPeriod 450 900 300 3 = 1 := by decide +kernel
theorem v6c_ex_over_hourly  : uhSumPeriod 5400 10800 3600 3 = 1 := by decide +kernel
theorem v6c_ex_under_hourly : uhSumPeriod 3600 10440 3600 3 = 1 := by decide +kernel
theorem v6c_ex_under_worst  : uhSumPeriod 2370 3570 1200 3 = 1 := by decide +kernel
theorem v6c_ex_trunc        : uhSumPeriod 540 1619 180 9 = 1 := by decide +kernel
theorem v6c_ex_K0           : uhSumPeriod 540 540 300 2 = 1 := by decide +kernel

end SwmmRdii
