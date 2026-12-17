import SwmmRdii.Defs
/-!
# What the ordinates add up to

Main result, `uhSum_closed`: for rational `0 < t1 < tB`, `h > 0`, and natural numbers `a ≤ b`
satisfying the three placement hypotheses (`a·h − h/2 ≤ t1`, `t1 < a·h + h/2`, `b·h − h/2 < tB`),

    uhSum = 1 + d² / (t1 · t2) − e² / (tB · t2),      t2 = tB − t1

where `d = t1 − a·h` is the offset of the peak from the interval boundary nearest to it and
`e = tB − b·h` is the part of the base left over after the `b` ordinates the loop evaluates.
Everything is over the rationals and holds for all values satisfying those hypotheses, not for a sample.
-/
namespace SwmmRdii

theorem natCast_succ (n : Nat) : ((n + 1 : Nat) : Rat) = (n : Rat) + 1 := by
  rw [Rat.natCast_add]; rfl

theorem half_add_half (h : Rat) : h / 2 + h / 2 = h := by grind

theorem midT_eq (h : Rat) (p : Nat) : midT h p = (p : Rat) * h - h / 2 := by
  unfold midT; grind

/-- Ordinate on the rising limb. -/
theorem uhOrd_rise (t1 tB t : Rat) (h1 : 0 < t1) (ht0 : 0 ≤ t) (htp : t ≤ t1) (htb : t < tB) :
    uhOrd t1 tB t = t / t1 * (2 / tB * 3600) := by
  have hf : t / t1 ≥ 0 := by
    rw [Rat.div_def]; exact Rat.mul_nonneg ht0 (Rat.le_of_lt (Rat.inv_pos.mpr h1))
  have hnb : ¬ t ≥ tB := Rat.not_le.mpr htb
  unfold uhOrd max0
  rw [if_neg hnb, if_pos htp, if_pos hf]

/-- Ordinate on the falling limb: `1 − (t − t1)/t2 = (tB − t)/t2`. -/
theorem uhOrd_fall (t1 tB t : Rat) (h12 : t1 < tB) (htp : t1 < t) (htb : t < tB) :
    uhOrd t1 tB t = (tB - t) / (tB - t1) * (2 / tB * 3600) := by
  have h2 : 0 < tB - t1 := by grind
  have hne : tB - t1 ≠ 0 := by grind
  have hrw : 1 - (t - t1) / (tB - t1) = (tB - t) / (tB - t1) := by grind
  have hf : 1 - (t - t1) / (tB - t1) ≥ 0 := by
    rw [hrw, Rat.div_def]
    exact Rat.mul_nonneg (by grind) (Rat.le_of_lt (Rat.inv_pos.mpr h2))
  have hnb : ¬ t ≥ tB := Rat.not_le.mpr htb
  have hnp : ¬ t ≤ t1 := Rat.not_le.mpr htp
  unfold uhOrd max0
  rw [if_neg hnb, if_neg hnp, if_pos hf, hrw]

/-- Past the base the ordinate is zero. -/
theorem uhOrd_past (t1 tB t : Rat) (htb : tB ≤ t) : uhOrd t1 tB t = 0 := by
  unfold uhOrd; rw [if_pos htb]

/-- Rising limb: the first `n` mid-point ordinates return `n² h² / (t1 · tB)`. -/
theorem uhSum_rise (t1 tB h : Rat) (h1 : 0 < t1) (hh : 0 < h) :
    ∀ n : Nat, (n : Rat) * h - h / 2 ≤ t1 → (n : Rat) * h - h / 2 < tB →
      uhSum t1 tB h n = (n : Rat) * n * h * h / (t1 * tB) := by
  intro n
  induction n with
  | zero => intro _ _; simp [uhSum, Rat.div_def]
  | succ n ih =>
    intro hp hb
    rw [natCast_succ] at hp hb
    have hq := half_add_half h
    have hn0 : (0 : Rat) ≤ (n : Rat) := Rat.natCast_nonneg
    have hnh : 0 ≤ (n : Rat) * h := Rat.mul_nonneg hn0 (Rat.le_of_lt hh)
    have ih' := ih (by generalize h / 2 = q at *; grind) (by generalize h / 2 = q at *; grind)
    have hmid : midT h (n + 1) = ((n : Rat) + 1) * h - h / 2 := by
      rw [midT_eq, natCast_succ]
    have hpos : 0 ≤ ((n : Rat) + 1) * h - h / 2 := by generalize h / 2 = q at *; grind
    have hord := uhOrd_rise t1 tB (midT h (n + 1)) h1 (by rw [hmid]; exact hpos)
      (by rw [hmid]; exact hp) (by rw [hmid]; exact hb)
    show uhSum t1 tB h n + uhOrd t1 tB (midT h (n + 1)) * (h / 3600) = _
    rw [ih', hord, hmid, natCast_succ]
    grind

/-- Falling limb: `k` more ordinates after the first `a`. -/
theorem uhSum_fall (t1 tB h : Rat) (h12 : t1 < tB) (hh : 0 < h) (a : Nat)
    (hA2 : t1 < (a : Rat) * h + h / 2) :
    ∀ k : Nat, ((a + k : Nat) : Rat) * h - h / 2 < tB →
      uhSum t1 tB h (a + k) = uhSum t1 tB h a
        + h * (k : Rat) * (2 * tB - h * (2 * (a : Rat) + k)) / ((tB - t1) * tB) := by
  intro k
  induction k with
  | zero => intro _; simp [Rat.div_def]; exact (Rat.add_zero _).symm
  | succ k ih =>
    intro hb
    have hq := half_add_half h
    have hk0 : (0 : Rat) ≤ (k : Rat) := Rat.natCast_nonneg
    have hkh : 0 ≤ (k : Rat) * h := Rat.mul_nonneg hk0 (Rat.le_of_lt hh)
    have hc' : ((a + k : Nat) : Rat) = (a : Rat) + (k : Rat) := Rat.natCast_add a k
    have hc : ((a + (k + 1) : Nat) : Rat) = (a : Rat) + (k : Rat) + 1 := by
      rw [← Nat.add_assoc, natCast_succ, hc']
    rw [hc] at hb
    have ih' := ih (by rw [hc']; generalize h / 2 = q at *; grind)
    have hmid : midT h (a + k + 1) = ((a : Rat) + (k : Rat) + 1) * h - h / 2 := by
      rw [midT_eq, natCast_succ, hc']
    have hpast : t1 < ((a : Rat) + (k : Rat) + 1) * h - h / 2 := by
      generalize h / 2 = q at *; grind
    have hord := uhOrd_fall t1 tB (midT h (a + k + 1)) h12 (by rw [hmid]; exact hpast)
      (by rw [hmid]; exact hb)
    show uhSum t1 tB h (a + k) + uhOrd t1 tB (midT h (a + k + 1)) * (h / 3600) = _
    rw [ih', hord, hmid, natCast_succ]
    have : tB - t1 ≠ 0 := by grind
    grind

/-- **Main theorem.** With `a` ordinates on the rising limb and `b ≥ a` ordinates in all,
the RTK ordinates return `1 + d²/(t1·t2) − e²/(tB·t2)` of `R · rain`, where
`d = t1 − a·h` and `e = tB − b·h`. -/
theorem uhSum_closed (t1 tB h : Rat) (a b : Nat)
    (h1 : 0 < t1) (h12 : t1 < tB) (hh : 0 < h) (hab : a ≤ b)
    (hA1 : (a : Rat) * h - h / 2 ≤ t1)      -- ordinate a is on the rising limb
    (hA2 : t1 < (a : Rat) * h + h / 2)      -- ordinate a+1 is past the peak
    (hB : (b : Rat) * h - h / 2 < tB) :     -- ordinate b is before the base
    uhSum t1 tB h b
      = 1 + (t1 - a * h) * (t1 - a * h) / (t1 * (tB - t1))
          - (tB - b * h) * (tB - b * h) / (tB * (tB - t1)) := by
  obtain ⟨k, rfl⟩ : ∃ k, b = a + k := ⟨b - a, by omega⟩
  have hc : ((a + k : Nat) : Rat) = (a : Rat) + (k : Rat) := Rat.natCast_add a k
  have hrise := uhSum_rise t1 tB h h1 hh a hA1 (by grind)
  have hfall := uhSum_fall t1 tB h h12 hh a hA2 k hB
  rw [hfall, hrise, hc]
  have hB0 : 0 < tB := by grind
  have h20 : 0 < tB - t1 := by grind
  have p1 : 0 < t1 * tB := Rat.mul_pos h1 hB0
  have p2 : 0 < (tB - t1) * tB := Rat.mul_pos h20 hB0
  have p3 : 0 < t1 * (tB - t1) := Rat.mul_pos h1 h20
  have p4 : 0 < tB * (tB - t1) := Rat.mul_pos hB0 h20
  have i1 : (t1 * tB)⁻¹ * (t1 * tB) = 1 := Rat.inv_mul_cancel _ (Rat.ne_of_gt p1)
  have i2 : ((tB - t1) * tB)⁻¹ * ((tB - t1) * tB) = 1 := Rat.inv_mul_cancel _ (Rat.ne_of_gt p2)
  have i3 : (t1 * (tB - t1))⁻¹ * (t1 * (tB - t1)) = 1 := Rat.inv_mul_cancel _ (Rat.ne_of_gt p3)
  have i4 : (tB * (tB - t1))⁻¹ * (tB * (tB - t1)) = 1 := Rat.inv_mul_cancel _ (Rat.ne_of_gt p4)
  grind

/-- **Aligned case: exact.** If the peak and the base both fall on interval boundaries
(`t1 = a·h`, `tB = b·h`), the ordinates return exactly 1, so RDII volume is exactly `R · rain`. -/
theorem uhSum_aligned (h : Rat) (a b : Nat) (hh : 0 < h) (ha : 1 ≤ a) (hab : a < b) :
    uhSum ((a : Rat) * h) ((b : Rat) * h) h b = 1 := by
  have ha' : (0 : Rat) < (a : Rat) := Rat.natCast_pos.mpr (by omega)
  have hab' : (a : Rat) < (b : Rat) := Rat.natCast_lt_natCast.mpr hab
  have h1 : 0 < (a : Rat) * h := Rat.mul_pos ha' hh
  have h12 : (a : Rat) * h < (b : Rat) * h := Rat.mul_lt_mul_of_pos_right hab' hh
  have hq := half_add_half h
  rw [uhSum_closed ((a : Rat) * h) ((b : Rat) * h) h a b h1 h12 hh (Nat.le_of_lt hab)
    (by generalize h / 2 = q at *; grind) (by generalize h / 2 = q at *; grind)
    (by generalize h / 2 = q at *; grind)]
  grind

/-- **When is it exact?** Exactly when `d² · tB = e² · t1`. Alignment (`d = e = 0`) is
sufficient but not necessary. -/
theorem exact_iff (d e t1 tB : Rat) (h1 : 0 < t1) (h12 : t1 < tB) :
    (1 + d * d / (t1 * (tB - t1)) - e * e / (tB * (tB - t1)) = 1) ↔ d * d * tB = e * e * t1 := by
  have : t1 ≠ 0 := by grind
  have : tB ≠ 0 := by grind
  have : tB - t1 ≠ 0 := by grind
  constructor <;> intro hyp <;> grind

/-- **Zero recession (`K = 0`, so `tB = t1`).** Every ordinate is on the rising limb and
the loop returns `(b·h / t1)²`. -/
theorem uhSum_K0 (t1 h : Rat) (b : Nat) (h1 : 0 < t1) (hh : 0 < h)
    (hB : (b : Rat) * h - h / 2 < t1) :
    uhSum t1 t1 h b = ((b : Rat) * h / t1) * ((b : Rat) * h / t1) := by
  rw [uhSum_rise t1 t1 h h1 hh b (Rat.le_of_lt hB) hB]
  have : t1 ≠ 0 := by grind
  grind

end SwmmRdii
