import SwmmRdii.Engine
/-!
# Worked values, computed by the Lean kernel from the transcribed loop

Each line runs `uhSum` itself (not the closed form) on integer seconds `tPeak tBase rainInterval`
with the engine's ordinate count `tBase / rainInterval`. The same cases are run through the
compiled EPA SWMM 5.2.4 engine in `engine/`.
-/
namespace SwmmRdii

/-- Control. T = 1 h, K = 2, 5-minute interval: aligned, returns exactly 1. -/
theorem ex_aligned : uhSum 3600 10800 300 36 = 1 := by decide +kernel

/-- T = 0.125 h, K = 1, 5-minute interval: returns 10/9 (+11.1%). -/
theorem ex_over_5min : uhSum 450 900 300 3 = 10 / 9 := by decide +kernel

/-- T = 1.5 h, K = 1, 1-hour interval: returns 10/9 (+11.1%). -/
theorem ex_over_hourly : uhSum 5400 10800 3600 3 = 10 / 9 := by decide +kernel

/-- T = 1.5 h, K = 2, 1-hour interval: returns 28/27 (+3.7%). -/
theorem ex_over_hourly_K2 : uhSum 5400 16200 3600 4 = 28 / 27 := by decide +kernel

/-- T = 1 h, K = 1.9, 1-hour interval: returns 470/551 (−14.7%). -/
theorem ex_under_hourly : uhSum 3600 10440 3600 2 = 470 / 551 := by decide +kernel

/-- tPeak = 2370 s, tBase = 3570 s, 20-minute interval: returns 6400/9401 (−31.9%). -/
theorem ex_under_worst : uhSum 2370 3570 1200 2 = 6400 / 9401 := by decide +kernel

/-- T = 1.2 h, K = 2, 5-minute interval. The engine stores tBase as 12959 s, not 12960
(see the truncation finding): returns 335977550/335858403 (+0.035%). -/
theorem ex_typical : uhSum 4320 12959 300 43 = 335977550 / 335858403 := by decide +kernel

/-- Control at an hourly interval. T = 1 h, K = 2: aligned, returns exactly 1. -/
theorem ex_aligned_hourly : uhSum 3600 10800 3600 3 = 1 := by decide +kernel

/-- T = 0.15 h, K = 2, 3-minute interval, with tBase as the engine stores it (1619 s, one second
short of 1620): returns 1714860/1746901 (−1.83%). With 1620 it would be aligned and exact. -/
theorem ex_trunc : uhSum 540 1619 180 8 = 1714860 / 1746901 := by decide +kernel
theorem ex_trunc_intended : uhSum 540 1620 180 9 = 1 := by decide +kernel

/-- K = 0 (tBase = tPeak = 540 s), 5-minute interval: returns 25/81 (−69%). -/
theorem ex_K0 : uhSum 540 540 300 1 = 25 / 81 := by decide +kernel

/-- K = −0.5 (tBase = 1800 s is before tPeak = 3600 s), 5-minute interval: returns 1/2. -/
theorem ex_negK : uhSum 3600 1800 300 6 = 1 / 2 := by decide +kernel

/-- Interval shorter than the wet step, T = 0.5 h, K = 2: aligned at 1800 s, returns 1. -/
theorem ex_sub_divides : uhSum 1800 5400 1800 3 = 1 := by decide +kernel

/-- Interval 450 s, T = 0.125 h, K = 1: aligned at 450 s, returns 1. -/
theorem ex_sub_ragged : uhSum 450 900 450 2 = 1 := by decide +kernel

/-- Misaligned yet exact: alignment is sufficient, not necessary (`d²·tB = e²·t1`: 1·20 = 4·5). -/
theorem ex_exact_misaligned : uhSum 5 20 3 6 = 1 := by decide +kernel

/-- The conjecture "the ordinates sum to R for any T, K and time step" is false. -/
theorem not_always_one : ¬ ∀ (t1 tB h : Nat), 0 < h → h ≤ t1 → t1 + h ≤ tB →
    uhSum (t1 : Rat) (tB : Rat) (h : Rat) (tB / h) = 1 := by
  intro hall
  have := hall 450 900 300 (by decide) (by decide) (by decide)
  have h2 : uhSum 450 900 300 3 = 10 / 9 := ex_over_5min
  have h3 : uhSum ((450 : Nat) : Rat) ((900 : Nat) : Rat) ((300 : Nat) : Rat) (900 / 300)
      = uhSum 450 900 300 3 := rfl
  rw [h3, h2] at this
  exact absurd this (by decide +kernel)

end SwmmRdii
