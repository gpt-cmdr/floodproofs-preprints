import SwmmRdii.Sum
/-!
# The same result in the engine's own integers

`rdii.c` stores `tPeak` and `tBase` as `long` seconds and `rainInterval` as `int` seconds, and
for a unit hydrograph set whose parameters are the same in every month it evaluates
`maxPeriods - 1 = tBase / rainInterval` ordinates (integer division, rdii.c 1024 and 1386).
`getRainInterval` (rdii.c 970-1001) guarantees `rainInterval ≤ tPeak` and
`rainInterval ≤ tBase - tPeak` whenever the recession limb exists.
-/
namespace SwmmRdii

theorem mul_self_nonneg (x : Rat) : 0 ≤ x * x := by
  rcases (Rat.le_total (a := 0) (b := x)) with hx | hx
  · exact Rat.mul_nonneg hx hx
  · have hx' : 0 ≤ -x := by grind
    have := Rat.mul_nonneg hx' hx'
    grind

/-- Bound on the over-count: at most `(h/2)² / (t1 · t2)`. -/
theorem uhSum_le (t1 tB h : Rat) (a b : Nat)
    (h1 : 0 < t1) (h12 : t1 < tB) (hh : 0 < h) (hab : a ≤ b)
    (hA1 : (a : Rat) * h - h / 2 ≤ t1) (hA2 : t1 < (a : Rat) * h + h / 2)
    (hB : (b : Rat) * h - h / 2 < tB) :
    uhSum t1 tB h b ≤ 1 + (h / 2) * (h / 2) / (t1 * (tB - t1)) := by
  rw [uhSum_closed t1 tB h a b h1 h12 hh hab hA1 hA2 hB]
  have hq := half_add_half h
  have hB0 : 0 < tB := by grind
  have h20 : 0 < tB - t1 := by grind
  have p3 : 0 < t1 * (tB - t1) := Rat.mul_pos h1 h20
  have p4 : 0 < tB * (tB - t1) := Rat.mul_pos hB0 h20
  have c3 : 0 ≤ (t1 * (tB - t1))⁻¹ := Rat.le_of_lt (Rat.inv_pos.mpr p3)
  have c4 : 0 ≤ (tB * (tB - t1))⁻¹ := Rat.le_of_lt (Rat.inv_pos.mpr p4)
  -- d² ≤ h²/4 because −h/2 ≤ d < h/2
  have hd : 0 ≤ (h / 2 - (t1 - a * h)) * (h / 2 + (t1 - a * h)) :=
    Rat.mul_nonneg (by generalize h / 2 = q at *; grind) (by generalize h / 2 = q at *; grind)
  have hd' : 0 ≤ (h / 2 - (t1 - a * h)) * (h / 2 + (t1 - a * h)) * (t1 * (tB - t1))⁻¹ :=
    Rat.mul_nonneg hd c3
  have he : 0 ≤ (tB - b * h) * (tB - b * h) := mul_self_nonneg _
  have he' : 0 ≤ (tB - b * h) * (tB - b * h) * (tB * (tB - t1))⁻¹ := Rat.mul_nonneg he c4
  have ed : (h / 2 - (t1 - a * h)) * (h / 2 + (t1 - a * h)) * (t1 * (tB - t1))⁻¹
      = (h / 2) * (h / 2) * (t1 * (tB - t1))⁻¹
        - (t1 - a * h) * (t1 - a * h) * (t1 * (tB - t1))⁻¹ := by grind
  rw [ed] at hd'
  simp only [Rat.div_def] at *
  generalize (t1 - a * h) * (t1 - a * h) * (t1 * (tB - t1))⁻¹ = X at *
  generalize (tB - b * h) * (tB - b * h) * (tB * (tB - t1))⁻¹ = Z at *
  generalize h * 2⁻¹ * (h * 2⁻¹) * (t1 * (tB - t1))⁻¹ = Y at *
  grind

/-- Bound on the under-count: less than `h² / (tB · t2)` when the left-over `e` is in `[0, h)`. -/
theorem uhSum_gt (t1 tB h : Rat) (a b : Nat)
    (h1 : 0 < t1) (h12 : t1 < tB) (hh : 0 < h) (hab : a ≤ b)
    (hA1 : (a : Rat) * h - h / 2 ≤ t1) (hA2 : t1 < (a : Rat) * h + h / 2)
    (hB : (b : Rat) * h - h / 2 < tB)
    (he0 : 0 ≤ tB - b * h) (he1 : tB - b * h < h) :
    1 - h * h / (tB * (tB - t1)) < uhSum t1 tB h b := by
  rw [uhSum_closed t1 tB h a b h1 h12 hh hab hA1 hA2 hB]
  have hB0 : 0 < tB := by grind
  have h20 : 0 < tB - t1 := by grind
  have p3 : 0 < t1 * (tB - t1) := Rat.mul_pos h1 h20
  have p4 : 0 < tB * (tB - t1) := Rat.mul_pos hB0 h20
  have c3 : 0 ≤ (t1 * (tB - t1))⁻¹ := Rat.le_of_lt (Rat.inv_pos.mpr p3)
  have c4 : 0 < (tB * (tB - t1))⁻¹ := Rat.inv_pos.mpr p4
  have hd : 0 ≤ (t1 - a * h) * (t1 - a * h) := mul_self_nonneg _
  have hd' : 0 ≤ (t1 - a * h) * (t1 - a * h) * (t1 * (tB - t1))⁻¹ := Rat.mul_nonneg hd c3
  -- e² < h² because 0 ≤ e < h
  have he : 0 < (h - (tB - b * h)) * (h + (tB - b * h)) := Rat.mul_pos (by grind) (by grind)
  have he' : 0 < (h - (tB - b * h)) * (h + (tB - b * h)) * (tB * (tB - t1))⁻¹ := Rat.mul_pos he c4
  have ee : (h - (tB - b * h)) * (h + (tB - b * h)) * (tB * (tB - t1))⁻¹
      = h * h * (tB * (tB - t1))⁻¹ - (tB - b * h) * (tB - b * h) * (tB * (tB - t1))⁻¹ := by grind
  rw [ee] at he'
  simp only [Rat.div_def] at *
  generalize (t1 - a * h) * (t1 - a * h) * (t1 * (tB - t1))⁻¹ = X at *
  generalize (tB - b * h) * (tB - b * h) * (tB * (tB - t1))⁻¹ = Z at *
  generalize h * h * (tB * (tB - t1))⁻¹ = Y at *
  grind

/-- Number of mid-point ordinates on the rising limb: `t1 / h` rounded to nearest (half up). -/
def nRise (t1 h : Nat) : Nat := (2 * t1 + h) / (2 * h)

/-- Hypotheses of `uhSum_closed`, discharged for the engine's integer seconds. -/
theorem engine_hyps (t1 tB h : Nat) (hh : 0 < h) (h1 : h ≤ t1) (h2 : t1 + h ≤ tB) :
    (0 : Rat) < (t1 : Rat) ∧ (t1 : Rat) < (tB : Rat) ∧ (0 : Rat) < (h : Rat)
    ∧ nRise t1 h ≤ tB / h
    ∧ ((nRise t1 h : Nat) : Rat) * (h : Rat) - (h : Rat) / 2 ≤ (t1 : Rat)
    ∧ (t1 : Rat) < ((nRise t1 h : Nat) : Rat) * (h : Rat) + (h : Rat) / 2
    ∧ ((tB / h : Nat) : Rat) * (h : Rat) - (h : Rat) / 2 < (tB : Rat)
    ∧ (tB : Rat) - ((tB / h : Nat) : Rat) * (h : Rat) = ((tB % h : Nat) : Rat) := by
  have hhR : (0 : Rat) < (h : Rat) := Rat.natCast_pos.mpr hh
  have h1R : (0 : Rat) < (t1 : Rat) := Rat.natCast_pos.mpr (by omega)
  have h12R : (t1 : Rat) < (tB : Rat) := Rat.natCast_lt_natCast.mpr (by omega)
  have h2pos : 0 < 2 * h := by omega
  -- a = (2 t1 + h) / (2 h):  2h·a ≤ 2 t1 + h < 2h·(a+1)
  have ea := Nat.div_add_mod (2 * t1 + h) (2 * h)
  have ra := Nat.mod_lt (2 * t1 + h) h2pos
  -- b = tB / h:  h·b + r = tB, r < h
  have eb := Nat.div_add_mod tB h
  have rb := Nat.mod_lt tB hh
  have hab : nRise t1 h ≤ tB / h := by
    unfold nRise
    calc (2 * t1 + h) / (2 * h) ≤ (2 * tB) / (2 * h) := Nat.div_le_div_right (by omega)
      _ = tB / h := Nat.mul_div_mul_left tB h (by omega)
  have eaR : (2 : Rat) * (h : Rat) * ((nRise t1 h : Nat) : Rat)
      + (((2 * t1 + h) % (2 * h) : Nat) : Rat) = 2 * (t1 : Rat) + (h : Rat) := by
    have := congrArg (fun n : Nat => (n : Rat)) ea
    simp only [Rat.natCast_add, Rat.natCast_mul] at this
    exact this
  have raR : (((2 * t1 + h) % (2 * h) : Nat) : Rat) < 2 * (h : Rat) := by
    have := Rat.natCast_lt_natCast.mpr ra
    simp only [Rat.natCast_mul] at this
    exact this
  have ra0 : (0 : Rat) ≤ (((2 * t1 + h) % (2 * h) : Nat) : Rat) := Rat.natCast_nonneg
  have ebR : (h : Rat) * ((tB / h : Nat) : Rat) + ((tB % h : Nat) : Rat) = (tB : Rat) := by
    have := congrArg (fun n : Nat => (n : Rat)) eb
    simp only [Rat.natCast_add, Rat.natCast_mul] at this
    exact this
  have rb0 : (0 : Rat) ≤ ((tB % h : Nat) : Rat) := Rat.natCast_nonneg
  have hq := half_add_half (h : Rat)
  refine ⟨h1R, h12R, hhR, hab, ?_, ?_, ?_, ?_⟩
  · generalize (h : Rat) / 2 = q at *; grind
  · generalize (h : Rat) / 2 = q at *; grind
  · generalize (h : Rat) / 2 = q at *; grind
  · grind

/-- **The engine's sum.** For integer seconds with `h ≤ t1` and `h ≤ tB − t1`, the
`tB / h` ordinates the loop evaluates return `1 + d²/(t1·t2) − e²/(tB·t2)` with
`d = t1 − nRise·h` and `e = tB mod h`. -/
theorem engine_sum (t1 tB h : Nat) (hh : 0 < h) (h1 : h ≤ t1) (h2 : t1 + h ≤ tB) :
    uhSum (t1 : Rat) (tB : Rat) (h : Rat) (tB / h)
      = 1 + ((t1 : Rat) - (nRise t1 h : Nat) * (h : Rat)) * ((t1 : Rat) - (nRise t1 h : Nat) * (h : Rat))
              / ((t1 : Rat) * ((tB : Rat) - (t1 : Rat)))
          - ((tB % h : Nat) : Rat) * ((tB % h : Nat) : Rat) / ((tB : Rat) * ((tB : Rat) - (t1 : Rat))) := by
  obtain ⟨p1, p12, ph, pab, pA1, pA2, pB, pe⟩ := engine_hyps t1 tB h hh h1 h2
  rw [uhSum_closed _ _ _ _ _ p1 p12 ph pab pA1 pA2 pB, pe]

/-- **Exact when aligned.** If the rain interval divides both `tPeak` and `tBase`, the engine's
ordinates return exactly 1. -/
theorem engine_exact_of_dvd (t1 tB h : Nat) (hh : 0 < h) (h1 : h ≤ t1) (h2 : t1 + h ≤ tB)
    (d1 : h ∣ t1) (dB : h ∣ tB) :
    uhSum (t1 : Rat) (tB : Rat) (h : Rat) (tB / h) = 1 := by
  obtain ⟨a, rfl⟩ := d1
  obtain ⟨b, rfl⟩ := dB
  have ha : 1 ≤ a := by
    rcases Nat.eq_zero_or_pos a with h0 | h0
    · subst h0; omega
    · exact h0
  have hab : a < b := by
    have : h * a < h * b := by omega
    exact Nat.lt_of_mul_lt_mul_left this
  have hb : h * b / h = b := Nat.mul_div_cancel_left b hh
  rw [hb, Rat.natCast_mul, Rat.natCast_mul, Rat.mul_comm (h : Rat) (a : Rat),
    Rat.mul_comm (h : Rat) (b : Rat)]
  exact uhSum_aligned (h : Rat) a b (Rat.natCast_pos.mpr hh) ha hab

/-- **Engine bounds.** Under the engine's own guarantee the returned fraction lies in
`(1 − h²/(tB·t2), 1 + (h/2)²/(t1·t2)]`. -/
theorem engine_bounds (t1 tB h : Nat) (hh : 0 < h) (h1 : h ≤ t1) (h2 : t1 + h ≤ tB) :
    1 - (h : Rat) * h / ((tB : Rat) * ((tB : Rat) - t1)) < uhSum (t1 : Rat) (tB : Rat) (h : Rat) (tB / h)
    ∧ uhSum (t1 : Rat) (tB : Rat) (h : Rat) (tB / h) ≤ 1 + ((h : Rat) / 2) * ((h : Rat) / 2) / ((t1 : Rat) * ((tB : Rat) - t1)) := by
  obtain ⟨p1, p12, ph, pab, pA1, pA2, pB, pe⟩ := engine_hyps t1 tB h hh h1 h2
  have rb := Rat.natCast_lt_natCast.mpr (Nat.mod_lt tB hh)
  have rb0 : (0 : Rat) ≤ ((tB % h : Nat) : Rat) := Rat.natCast_nonneg
  exact ⟨uhSum_gt _ _ _ _ _ p1 p12 ph pab pA1 pA2 pB (by rw [pe]; exact rb0) (by rw [pe]; exact rb),
         uhSum_le _ _ _ _ _ p1 p12 ph pab pA1 pA2 pB⟩

end SwmmRdii
