/-!
# Visiting order cannot change a one-pass "distance down" result

`dinfdistdown` (HAND is `-m ave v`) gives each cell a value computed from the final values of the
cells it drains to (its receivers). Stream cells start with a known value. The Rust port visits
every other cell once, after all of its receivers, in whatever order its work queue produces.

This file models that pass with no assumption about the arithmetic: `step c xs` is any function of
the cell and its receivers' current values, so it covers float rounding, nodata contamination,
weights, and the average, maximum and minimum statistics alike.

What is proved:
* `process_eq_step`: in any valid order, each visited cell ends with `step` applied to the
  receivers' final values.
* `order_independent`: any two valid orders of the same cells give exactly the same result for
  every cell.

What is not modelled: how C++ TauDEM splits the grid across MPI ranks, the geometry of D-infinity
flow, or whether `step` matches TauDEM's formulas. Those were tested, not proved.

Core Lean only (no Mathlib).
-/

namespace DistDown

variable {V : Type}

/-- One pass: visit the cells of the list from left to right. A visited cell `c` gets
`step c` applied to the current values of its receivers `recv c`. Unvisited cells keep the value
they started with in `s` (for example, stream cells start at 0). -/
def process (recv : Nat → List Nat) (step : Nat → List V → V) :
    (Nat → V) → List Nat → (Nat → V)
  | s, [] => s
  | s, c :: cs =>
      process recv step (fun x => if x = c then step c ((recv c).map s) else s x) cs

/-- A valid visiting order: every cell is visited at most once, and a visited cell comes after
every one of its receivers that is also visited. (Receivers that are never visited, such as stream
cells, keep their starting value.) -/
def Valid (recv : Nat → List Nat) (L : List Nat) : Prop :=
  L.Nodup ∧ ∀ A c B, L = A ++ c :: B → ∀ r ∈ recv c, r ∈ L → r ∈ A

/-- A cell that is never visited keeps its starting value. -/
theorem process_not_mem (recv : Nat → List Nat) (step : Nat → List V → V) :
    ∀ (L : List Nat) (s : Nat → V) (x : Nat), x ∉ L → process recv step s L x = s x
  | [], _, _, _ => rfl
  | c :: cs, s, x, hx => by
      simp only [List.mem_cons, not_or] at hx
      simp only [process]
      rw [process_not_mem recv step cs _ x hx.2]
      simp [hx.1]

/-- Visiting `A` and then `B` is the same as visiting `A ++ B`. -/
theorem process_append (recv : Nat → List Nat) (step : Nat → List V → V) :
    ∀ (A B : List Nat) (s : Nat → V),
      process recv step s (A ++ B) = process recv step (process recv step s A) B
  | [], _, _ => rfl
  | c :: cs, B, s => by
      simp only [List.cons_append, process]
      exact process_append recv step cs B _

/-- Once `c` is visited after `A`, a cell outside `c :: B` keeps the value it had after `A`. -/
theorem process_after (recv : Nat → List Nat) (step : Nat → List V → V)
    (s : Nat → V) (A B : List Nat) (c r : Nat) (hr : r ∉ c :: B) :
    process recv step s (A ++ c :: B) r = process recv step s A r := by
  simp only [List.mem_cons, not_or] at hr
  rw [process_append]
  simp only [process]
  rw [process_not_mem recv step B _ r hr.2]
  simp [hr.1]

/-- In a valid order, a visited cell `c` ends with `step c` applied to the final values of its
receivers. This is the "local equation" that the C++ and Rust engines both compute. -/
theorem process_eq_step (recv : Nat → List Nat) (step : Nat → List V → V) (s : Nat → V)
    (L A B : List Nat) (c : Nat) (hv : Valid recv L) (hL : L = A ++ c :: B) :
    process recv step s L c = step c ((recv c).map (process recv step s L)) := by
  have hnd : (A ++ c :: B).Nodup := hL ▸ hv.1
  have hcB : c ∉ B := by
    have h2 := (List.nodup_append.mp hnd).2.1
    exact (List.nodup_cons.mp h2).1
  -- Receivers of `c` lie outside `c :: B`, so their final value is their value after `A`.
  have hrecv : ∀ r ∈ recv c, r ∉ c :: B := by
    intro r hr hrin
    by_cases hrL : r ∈ L
    · have hrA := hv.2 A c B hL r hr hrL
      exact (List.nodup_append.mp hnd).2.2 r hrA r hrin rfl
    · exact hrL (hL ▸ List.mem_append_right A hrin)
  -- After `A` and then `c`, nothing in `B` touches `c`.
  have hfinal : process recv step s L c = step c ((recv c).map (process recv step s A)) := by
    rw [hL, process_append]
    simp only [process]
    rw [process_not_mem recv step B _ c hcB]
    simp
  rw [hfinal]
  apply congrArg (step c)
  apply List.map_congr_left
  intro r hr
  rw [hL, process_after recv step s A B c r (hrecv r hr)]

/-- Order independence: two valid visiting orders of the same set of cells, from the same
starting values, give exactly the same value in every cell. So the order in which a work queue
releases cells cannot change any output bit. -/
theorem order_independent (recv : Nat → List Nat) (step : Nat → List V → V) (s : Nat → V)
    (L₁ L₂ : List Nat) (h₁ : Valid recv L₁) (h₂ : Valid recv L₂)
    (hsame : ∀ x, x ∈ L₁ ↔ x ∈ L₂) :
    process recv step s L₁ = process recv step s L₂ := by
  -- Strong induction on the position of a cell in `L₁`.
  have key : ∀ n, ∀ A c B, L₁ = A ++ c :: B → A.length < n →
      process recv step s L₁ c = process recv step s L₂ c := by
    intro n
    induction n with
    | zero => intro A c B _ hlen; exact absurd hlen (Nat.not_lt_zero _)
    | succ n ih =>
      intro A c B hL hlen
      have hc2 : c ∈ L₂ := (hsame c).mp (hL ▸ List.mem_append_right A List.mem_cons_self)
      obtain ⟨A₂, B₂, hL₂⟩ := List.append_of_mem hc2
      rw [process_eq_step recv step s L₁ A B c h₁ hL,
        process_eq_step recv step s L₂ A₂ B₂ c h₂ hL₂]
      apply congrArg (step c)
      apply List.map_congr_left
      intro r hr
      by_cases hr1 : r ∈ L₁
      · have hrA := h₁.2 A c B hL r hr hr1
        obtain ⟨A₁, A₃, hA⟩ := List.append_of_mem hrA
        have hL' : L₁ = A₁ ++ r :: (A₃ ++ c :: B) := by
          rw [hL, hA]; simp
        have hlt : A₁.length < n := by
          have : A.length = A₁.length + 1 + A₃.length := by
            rw [hA]; simp; omega
          omega
        exact ih A₁ r (A₃ ++ c :: B) hL' hlt
      · have hr2 : r ∉ L₂ := fun h => hr1 ((hsame r).mpr h)
        rw [process_not_mem recv step L₁ s r hr1, process_not_mem recv step L₂ s r hr2]
  funext c
  by_cases hc : c ∈ L₁
  · obtain ⟨A, B, hL⟩ := List.append_of_mem hc
    exact key (A.length + 1) A c B hL (Nat.lt_succ_self _)
  · have hc2 : c ∉ L₂ := fun h => hc ((hsame c).mpr h)
    rw [process_not_mem recv step L₁ s c hc, process_not_mem recv step L₂ s c hc2]

/-- The conditions can be met. Cells 1 and 2 both drain only to stream cell 0, which is never
visited. Both orders [1, 2] and [2, 1] are valid, so they give the same result. -/
example (step : Nat → List V → V) (s : Nat → V) :
    process (fun _ => [0]) step s [1, 2] = process (fun _ => [0]) step s [2, 1] := by
  apply order_independent
  · refine ⟨by simp, ?_⟩
    intro A c B _ r hr hrL
    simp at hr
    subst hr
    simp at hrL
  · refine ⟨by simp, ?_⟩
    intro A c B _ r hr hrL
    simp at hr
    subst hr
    simp at hrL
  · intro x
    simp
    omega

end DistDown
