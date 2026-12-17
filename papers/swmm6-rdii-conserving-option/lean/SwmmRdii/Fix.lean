import SwmmRdii.Engine
-- Copyright 2026 Robert Dickinson. MIT licence (this file's Lean code and proofs).
-- Models a conserving form of the RTK ordinate; contains no text copied from OpenSWMM or EPA SWMM.
/-!
# A form that does conserve, for every T, K and interval

Instead of sampling the triangle at each interval's mid-point, give period `p` the area of the
triangle between `(p−1)·h` and `p·h`. With `uhCum` the running area under the unit triangle
(0 at `t = 0`, 1 from `t = tBase` on), the period values telescope, so their sum is `uhCum (n·h)`,
which is exactly 1 once `n·h ≥ tBase`. Nothing here depends on `h` dividing anything.

That `uhCum` is the area under `uhOrd` is hand calculus and is not a Lean theorem; what Lean
checks is that the two branches meet at the peak and that the sum is 1.
-/
namespace SwmmRdii

/-- Running area under the unit triangle with peak at `t1` and base `tB`. -/
def uhCum (t1 tB t : Rat) : Rat :=
  if t ≥ tB then 1
  else if t ≤ t1 then t * t / (t1 * tB)
  else 1 - (tB - t) * (tB - t) / ((tB - t1) * tB)

/-- Depth returned by periods `1 .. n` when period `p` gets `uhCum (p·h) − uhCum ((p−1)·h)`. -/
def uhSumCum (t1 tB h : Rat) : Nat → Rat
  | 0 => 0
  | n + 1 => uhSumCum t1 tB h n
      + (uhCum t1 tB (((n + 1 : Nat) : Rat) * h) - uhCum t1 tB ((n : Rat) * h))

theorem uhSumCum_telescope (t1 tB h : Rat) (n : Nat) :
    uhSumCum t1 tB h n = uhCum t1 tB ((n : Rat) * h) - uhCum t1 tB (((0 : Nat) : Rat) * h) := by
  induction n with
  | zero => simp [uhSumCum]; grind
  | succ n ih =>
    show uhSumCum t1 tB h n + (uhCum t1 tB (((n + 1 : Nat) : Rat) * h) - uhCum t1 tB ((n : Rat) * h)) = _
    rw [ih]; grind

theorem uhCum_zero (t1 tB : Rat) (h1 : 0 < t1) (h12 : t1 ≤ tB) : uhCum t1 tB 0 = 0 := by
  have hnb : ¬ (0 : Rat) ≥ tB := Rat.not_le.mpr (by grind)
  unfold uhCum
  rw [if_neg hnb, if_pos (Rat.le_of_lt h1)]
  grind

/-- The rising and falling branches of `uhCum` meet at the peak. -/
theorem uhCum_knot_peak (t1 tB : Rat) (h1 : 0 < t1) (h12 : t1 < tB) :
    t1 * t1 / (t1 * tB) = 1 - (tB - t1) * (tB - t1) / ((tB - t1) * tB) := by
  have hB0 : 0 < tB := by grind
  have h20 : 0 < tB - t1 := by grind
  have p1 : 0 < t1 * tB := Rat.mul_pos h1 hB0
  have p2 : 0 < (tB - t1) * tB := Rat.mul_pos h20 hB0
  have i1 : (t1 * tB)⁻¹ * (t1 * tB) = 1 := Rat.inv_mul_cancel _ (Rat.ne_of_gt p1)
  have i2 : ((tB - t1) * tB)⁻¹ * ((tB - t1) * tB) = 1 := Rat.inv_mul_cancel _ (Rat.ne_of_gt p2)
  grind

/-- **Conserves for all inputs.** Any peak time, any base time `tB ≥ t1` (so `K ≥ 0`, including
`K = 0`), any interval: once the periods reach the base, the sum is exactly 1. -/
theorem uhSumCum_exact (t1 tB h : Rat) (n : Nat) (h1 : 0 < t1) (h12 : t1 ≤ tB)
    (hn : tB ≤ (n : Rat) * h) : uhSumCum t1 tB h n = 1 := by
  rw [uhSumCum_telescope]
  have h0 : ((0 : Nat) : Rat) * h = 0 := by simp
  rw [h0, uhCum_zero t1 tB h1 h12]
  unfold uhCum
  rw [if_pos hn]
  grind

/-- The same in integer seconds with `⌈tBase / h⌉` periods, written `(tB + h − 1) / h`. -/
theorem engine_cum_exact (t1 tB h : Nat) (hh : 0 < h) (h1 : 0 < t1) (h12 : t1 ≤ tB) :
    uhSumCum (t1 : Rat) (tB : Rat) (h : Rat) ((tB + h - 1) / h) = 1 := by
  have e := Nat.div_add_mod (tB + h - 1) h
  have r := Nat.mod_lt (tB + h - 1) hh
  have hle : tB ≤ h * ((tB + h - 1) / h) := by omega
  have hR : (tB : Rat) ≤ (((tB + h - 1) / h : Nat) : Rat) * (h : Rat) := by
    have := Rat.natCast_le_natCast.mpr hle
    rw [Rat.natCast_mul] at this
    grind
  exact uhSumCum_exact _ _ _ _ (Rat.natCast_pos.mpr h1) (Rat.natCast_le_natCast.mpr h12) hR

/-! ## Where the conserving form and the mid-point form agree

If a whole period `[n·h, (n+1)·h]` lies on one limb of the triangle, the area the conserving form
gives that period equals what the engine's mid-point ordinate returns for it. So the two forms can
differ only in the period that holds the peak and the period that holds the end of the base. -/

theorem uhCum_rise_form (t1 tB t : Rat) (h1 : 0 < t1) (h12 : t1 ≤ tB) (ht : t ≤ t1) :
    uhCum t1 tB t = t * t / (t1 * tB) := by
  unfold uhCum
  by_cases hb : t ≥ tB
  · -- only possible when t = t1 = tB (zero recession): both sides are 1
    have e1 : t = t1 := by grind
    have e2 : tB = t1 := by grind
    rw [if_pos hb, e1, e2]
    have p : 0 < t1 * t1 := Rat.mul_pos h1 h1
    have i : (t1 * t1)⁻¹ * (t1 * t1) = 1 := Rat.inv_mul_cancel _ (Rat.ne_of_gt p)
    grind
  · rw [if_neg hb, if_pos ht]

theorem uhCum_fall_form (t1 tB t : Rat) (h1 : 0 < t1) (h12 : t1 < tB) (ht1 : t1 ≤ t)
    (htb : t ≤ tB) : uhCum t1 tB t = 1 - (tB - t) * (tB - t) / ((tB - t1) * tB) := by
  unfold uhCum
  by_cases hb : t ≥ tB
  · have : t = tB := by grind
    subst this
    rw [if_pos hb]; grind
  · rw [if_neg hb]
    by_cases hp : t ≤ t1
    · have : t = t1 := by grind
      subst this
      rw [if_pos hp]; exact uhCum_knot_peak t tB h1 h12
    · rw [if_neg hp]

/-- A period wholly on the rising limb: conserving value = mid-point ordinate × h/3600.
Holds up to and including a period that ends exactly at `tPeak = tBase` (`K = 0`). -/
theorem cons_eq_mid_rise (t1 tB h : Rat) (n : Nat) (h1 : 0 < t1) (h12 : t1 ≤ tB) (hh : 0 < h)
    (hp : ((n + 1 : Nat) : Rat) * h ≤ t1) :
    uhCum t1 tB (((n + 1 : Nat) : Rat) * h) - uhCum t1 tB ((n : Rat) * h)
      = uhOrd t1 tB (midT h (n + 1)) * (h / 3600) := by
  have hq := half_add_half h
  have hn0 : (0 : Rat) ≤ (n : Rat) := Rat.natCast_nonneg
  have hnh : 0 ≤ (n : Rat) * h := Rat.mul_nonneg hn0 (Rat.le_of_lt hh)
  rw [natCast_succ] at hp
  have hmid : midT h (n + 1) = ((n : Rat) + 1) * h - h / 2 := by rw [midT_eq, natCast_succ]
  have m0 : 0 ≤ ((n : Rat) + 1) * h - h / 2 := by generalize h / 2 = q at *; grind
  have m1 : ((n : Rat) + 1) * h - h / 2 ≤ t1 := by generalize h / 2 = q at *; grind
  have mB : ((n : Rat) + 1) * h - h / 2 < tB := by generalize h / 2 = q at *; grind
  rw [natCast_succ, uhCum_rise_form t1 tB _ h1 h12 hp,
    uhCum_rise_form t1 tB ((n : Rat) * h) h1 h12 (by grind),
    uhOrd_rise t1 tB (midT h (n + 1)) h1 (by rw [hmid]; exact m0) (by rw [hmid]; exact m1)
      (by rw [hmid]; exact mB), hmid]
  grind

/-- A period wholly on the falling limb: conserving value = mid-point ordinate × h/3600. -/
theorem cons_eq_mid_fall (t1 tB h : Rat) (n : Nat) (h1 : 0 < t1) (h12 : t1 < tB) (hh : 0 < h)
    (hp : t1 ≤ (n : Rat) * h) (hb : ((n + 1 : Nat) : Rat) * h ≤ tB) :
    uhCum t1 tB (((n + 1 : Nat) : Rat) * h) - uhCum t1 tB ((n : Rat) * h)
      = uhOrd t1 tB (midT h (n + 1)) * (h / 3600) := by
  have hq := half_add_half h
  rw [natCast_succ] at hb
  have hmid : midT h (n + 1) = ((n : Rat) + 1) * h - h / 2 := by rw [midT_eq, natCast_succ]
  have m1 : t1 < ((n : Rat) + 1) * h - h / 2 := by generalize h / 2 = q at *; grind
  have mB : ((n : Rat) + 1) * h - h / 2 < tB := by generalize h / 2 = q at *; grind
  have h20 : 0 < tB - t1 := by grind
  have hB0 : 0 < tB := by grind
  have p2 : 0 < (tB - t1) * tB := Rat.mul_pos h20 hB0
  have i2 : ((tB - t1) * tB)⁻¹ * ((tB - t1) * tB) = 1 := Rat.inv_mul_cancel _ (Rat.ne_of_gt p2)
  rw [natCast_succ, uhCum_fall_form t1 tB _ h1 h12 (by grind) hb,
    uhCum_fall_form t1 tB ((n : Rat) * h) h1 h12 hp (by grind),
    uhOrd_fall t1 tB (midT h (n + 1)) h12 (by rw [hmid]; exact m1) (by rw [hmid]; exact mB), hmid]
  have : tB - t1 ≠ 0 := by grind
  grind

end SwmmRdii
