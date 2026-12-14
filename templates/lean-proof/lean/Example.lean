/-!
# Storage routing keeps volumes non-negative

Model: `S (t+1) = S t + I t - O t`, where `S` is stored volume, `I` inflow and `O` release, in whole volume units.

Replace this file with your own proof. Importing Mathlib is fine:
put `import Mathlib` on the first line of the file, above this comment.
-/

namespace FloodLeanExample

/-- Stored volume after `t` steps, from starting volume `s0`. -/
def volume (s0 : Int) (inflow release : Nat → Int) : Nat → Int
  | 0 => s0
  | t + 1 => volume s0 inflow release t + inflow t - release t

/-- If every release is at most the volume available in that step, the stored volume is never negative. -/
theorem volume_nonneg (s0 : Int) (inflow release : Nat → Int) (start : 0 ≤ s0)
    (limit : ∀ t, release t ≤ volume s0 inflow release t + inflow t) :
    ∀ t, 0 ≤ volume s0 inflow release t
  | 0 => start
  | t + 1 => by
    have h := limit t
    simp only [volume]
    omega

/-- The limit is needed: releasing one unit from an empty cell gives a negative volume. -/
theorem limit_is_needed : volume 0 (fun _ => 0) (fun _ => 1) 1 < 0 := by decide

end FloodLeanExample
