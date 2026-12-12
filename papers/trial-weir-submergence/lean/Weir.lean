import Mathlib

/-!
Trial of the submission path: a small but real statement about a free-flowing weir.
-/

/-- Weir equation `Q = C * L * H^(3/2)`: with non-negative coefficient and length, flow never falls as head rises. -/
theorem weir_flow_monotone (C L : ℝ) (hC : 0 ≤ C) (hL : 0 ≤ L) {H₁ H₂ : ℝ} (h₁ : 0 ≤ H₁) (h : H₁ ≤ H₂) :
    C * L * H₁ ^ (3 / 2 : ℝ) ≤ C * L * H₂ ^ (3 / 2 : ℝ) :=
  mul_le_mul_of_nonneg_left (Real.rpow_le_rpow h₁ h (by norm_num)) (mul_nonneg hC hL)
