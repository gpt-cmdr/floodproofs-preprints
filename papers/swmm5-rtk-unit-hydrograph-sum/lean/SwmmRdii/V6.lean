import SwmmRdii.Engine
-- `uhOrd6` and the C++ quoted in comments below are adapted from OpenSWMM Engine
-- `src/engine/hydrology/RDII.cpp` (branch swmm6_rel, commit 03becde):
--   Copyright 2026 Caleb Buahin. OpenSWMM Engine, Copyright 2026 HydroCouple Developers.
--   Licensed under the Apache License, Version 2.0 (see lean/LICENSE-APACHE-2.0.txt in this
--   submission, or http://www.apache.org/licenses/LICENSE-2.0). The upstream NOTICE is
--   reproduced in lean/THIRD_PARTY_NOTICES.md. Modified 2026-12-08 by Robert Dickinson (with Claude):
--   the C++ function `RDIISolver::uhOrdinate` was transcribed into Lean 4 over exact rationals.
--   These adapted portions remain under Apache-2.0.
-- Everything else in this file (the theorems and proofs): Copyright 2026 Robert Dickinson, MIT.
-- Portions of OpenSWMM derive from EPA SWMM, which is in the public domain (17 USC 105).
/-!
# OpenSWMM 6: the same ordinates, so the same sum

`uhOrd6` is `RDIISolver::uhOrdinate` from OpenSWMM 6.0.0-alpha.4
(`src/engine/hydrology/RDII.cpp` 63-84, branch `swmm6_rel`, commit 03becde), line for line.
It differs from 5.2.4's `getUnitHydOrd` in three places: an early return when `tPeak ≤ 0` or
`tBase ≤ 0`, a guard `t2 > 0` on the falling limb, and `std::max` in place of the `MAX` macro.
`uhOrd6_eq` proves none of the three changes the value when `tPeak > 0` and `tBase > 0`, so
every theorem about `uhSum` holds for SWMM6 as well.

The convolution loop (RDII.cpp 705-718), the ordinate count (RDII.cpp 131) and the truncation
to whole seconds (RDII.cpp 232-234) are the same expressions as in 5.2.4.
-/
namespace SwmmRdii

/-- `std::max(f, 0.0)`: `(f < 0.0) ? 0.0 : f`. -/
def max0s (f : Rat) : Rat := if f < 0 then 0 else f

theorem max0s_eq (f : Rat) : max0s f = max0 f := by
  unfold max0s max0
  by_cases h : f < 0
  · rw [if_pos h, if_neg (by grind)]
  · rw [if_neg h, if_pos (by grind)]

/-- `RDIISolver::uhOrdinate`, RDII.cpp 63-84. -/
def uhOrd6 (t1 tB t : Rat) : Rat :=
  if t1 ≤ 0 ∨ tB ≤ 0 then 0                          -- if (tp <= 0.0 || tBase <= 0.0) return 0.0;
  else if t ≥ tB then 0                              -- if (t >= tBase) return 0.0;
  else
    max0s (if t ≤ t1 then t / t1                     -- if (t <= tp) f = t / tp;
           else (if tB - t1 > 0 then 1 - (t - t1) / (tB - t1) else 0))
                                                     -- else f = (t2 > 0.0) ? 1.0 - (t - tp) / t2 : 0.0;
      * (2 / tB * 3600)                              -- qPeak = 2.0 / tBase * 3600.0;

/-- **SWMM6's ordinate equals 5.2.4's** for every time `t`, whenever `tPeak > 0` and `tBase > 0`.
No assumption on their order, so it covers `K = 0` and `K < 0` too. -/
theorem uhOrd6_eq (t1 tB t : Rat) (h1 : 0 < t1) (hB : 0 < tB) :
    uhOrd6 t1 tB t = uhOrd t1 tB t := by
  have hn : ¬ (t1 ≤ 0 ∨ tB ≤ 0) := by
    intro h; rcases h with h | h <;> grind
  unfold uhOrd6 uhOrd
  rw [if_neg hn]
  by_cases hb : t ≥ tB
  · rw [if_pos hb, if_pos hb]
  · rw [if_neg hb, if_neg hb, max0s_eq]
    by_cases hp : t ≤ t1
    · rw [if_pos hp, if_pos hp]
    · have hg : tB - t1 > 0 := by grind
      rw [if_neg hp, if_neg hp, if_pos hg]

/-- The SWMM6 loop (RDII.cpp 705-718) for one unit of excess rain, `r = 1`. -/
def uhSum6 (t1 tB h : Rat) : Nat → Rat
  | 0 => 0
  | n + 1 => uhSum6 t1 tB h n + uhOrd6 t1 tB (midT h (n + 1)) * (h / 3600)

theorem uhSum6_eq (t1 tB h : Rat) (h1 : 0 < t1) (hB : 0 < tB) (n : Nat) :
    uhSum6 t1 tB h n = uhSum t1 tB h n := by
  induction n with
  | zero => rfl
  | succ n ih =>
    show uhSum6 t1 tB h n + uhOrd6 t1 tB (midT h (n + 1)) * (h / 3600)
       = uhSum t1 tB h n + uhOrd t1 tB (midT h (n + 1)) * (h / 3600)
    rw [ih, uhOrd6_eq t1 tB _ h1 hB]

/-- **SWMM6's sum**, in integer seconds with its ordinate count `tBase / interval`:
the same `1 + d²/(t1·t2) − e²/(tB·t2)`. -/
theorem v6_engine_sum (t1 tB h : Nat) (hh : 0 < h) (h1 : h ≤ t1) (h2 : t1 + h ≤ tB) :
    uhSum6 (t1 : Rat) (tB : Rat) (h : Rat) (tB / h)
      = 1 + ((t1 : Rat) - (nRise t1 h : Nat) * (h : Rat)) * ((t1 : Rat) - (nRise t1 h : Nat) * (h : Rat))
              / ((t1 : Rat) * ((tB : Rat) - (t1 : Rat)))
          - ((tB % h : Nat) : Rat) * ((tB % h : Nat) : Rat) / ((tB : Rat) * ((tB : Rat) - (t1 : Rat))) := by
  rw [uhSum6_eq _ _ _ (Rat.natCast_pos.mpr (by omega)) (Rat.natCast_pos.mpr (by omega))]
  exact engine_sum t1 tB h hh h1 h2

/-- SWMM6 is exact when the interval divides `tPeak` and `tBase`. -/
theorem v6_exact_of_dvd (t1 tB h : Nat) (hh : 0 < h) (h1 : h ≤ t1) (h2 : t1 + h ≤ tB)
    (d1 : h ∣ t1) (dB : h ∣ tB) :
    uhSum6 (t1 : Rat) (tB : Rat) (h : Rat) (tB / h) = 1 := by
  rw [uhSum6_eq _ _ _ (Rat.natCast_pos.mpr (by omega)) (Rat.natCast_pos.mpr (by omega))]
  exact engine_exact_of_dvd t1 tB h hh h1 h2 d1 dB

/-- SWMM6 bounds: the same interval as 5.2.4. -/
theorem v6_bounds (t1 tB h : Nat) (hh : 0 < h) (h1 : h ≤ t1) (h2 : t1 + h ≤ tB) :
    1 - (h : Rat) * h / ((tB : Rat) * ((tB : Rat) - t1)) < uhSum6 (t1 : Rat) (tB : Rat) (h : Rat) (tB / h)
    ∧ uhSum6 (t1 : Rat) (tB : Rat) (h : Rat) (tB / h)
        ≤ 1 + ((h : Rat) / 2) * ((h : Rat) / 2) / ((t1 : Rat) * ((tB : Rat) - t1)) := by
  rw [uhSum6_eq _ _ _ (Rat.natCast_pos.mpr (by omega)) (Rat.natCast_pos.mpr (by omega))]
  exact engine_bounds t1 tB h hh h1 h2

/-! Kernel-computed values of the SWMM6 loop itself, for decks run through the SWMM6 engine. -/
theorem v6_ex_aligned      : uhSum6 3600 10800 300 36 = 1 := by decide +kernel
theorem v6_ex_over_5min    : uhSum6 450 900 300 3 = 10 / 9 := by decide +kernel
theorem v6_ex_over_hourly  : uhSum6 5400 10800 3600 3 = 10 / 9 := by decide +kernel
theorem v6_ex_under_hourly : uhSum6 3600 10440 3600 2 = 470 / 551 := by decide +kernel
theorem v6_ex_under_worst  : uhSum6 2370 3570 1200 2 = 6400 / 9401 := by decide +kernel
theorem v6_ex_trunc        : uhSum6 540 1619 180 8 = 1714860 / 1746901 := by decide +kernel
theorem v6_ex_K0           : uhSum6 540 540 300 1 = 25 / 81 := by decide +kernel
theorem v6_ex_negK         : uhSum6 3600 1800 300 6 = 1 / 2 := by decide +kernel

end SwmmRdii
