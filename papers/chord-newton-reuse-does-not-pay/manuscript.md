# Reusing a Cholesky factor inside the inner Newton loop does not pay in a 2D diffusion-wave solver

## Summary

Each inner iteration of a semi-implicit 2D diffusion-wave solver factors a sparse matrix, which is expensive. A natural idea is to reuse the previous factor when the iteration is converging well. This is the chord-Newton method. We built it, and it did not pay. With the default setting, all six logged cases ran slower than full Newton, at 0.74× to 0.97× of its speed. The answers were not the problem: water surfaces agreed to within 3.6e-13 ft. The cost was. Reuse saved few factorizations and added many inner iterations.

## Hypothesis

The solver freezes the off-diagonal terms within an outer iteration and runs a short inner Newton loop on the nonlinear storage term, after Casulli (2009). Only the diagonal changes between inner iterations, so the previous factor should still be a good one.

An internal design note, written before the test, predicted 65% to 72% fewer factorizations at a cost of at most 0.2 to 0.5 extra inner iterations. It also said to drop the method if inner iterations grew by more than 1.4×. That note is not public, so readers have only our word for what it said and when.

## Setup

- **Solver:** the 2D diffusion-wave solver in [`ras-commander-fast-unsteady`](https://github.com/gpt-cmdr/ras-commander-fast-unsteady), starting from public commit [`30b0549`](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/commit/30b0549bcb731029b0a2709cf08bed12d15b047f), with `faer` 0.24.401 (the `faer-fast` build) as the sparse Cholesky library. Everything runs on one thread.
- **Unreleased change in both methods:** the test build also picks the matrix ordering by size: minimum degree up to 30,000 cells, nested dissection above. Full Newton and chord-Newton both used it, so the comparison is fair, but absolute times will differ from the public commit.
- **Reuse rule:** solve with the old factor when the depth residual fell to at most `rho_max` times its previous value. The default `rho_max` is 0.35. The first solve of every outer iteration always uses a fresh factor.
- **Guard:** once a reused factor fails to reduce the residual, the rest of that outer iteration is full Newton.
- **Same stopping test:** both methods stop at the same residual limit.
- **Counting:** one inner iteration is one linear solve, made with either a fresh factor or a reused one. So inner iterations = `factored` + `reused` in the logs. The logs also give a `solves` total. In the `wet` cases it is 2 higher for both methods, because it includes small local corrections done by a separate solver.
- **Problem:** the repository's synthetic channel with nonlinear storage, scaled to 10,000 to 250,000 cells and run for 12 steps. In `wet` cases, water advances into a mostly dry grid. In `rain` cases, every cell is wet from the first step.
- **Timing:** 5 runs of each method, interleaved. Each time is the total for all 12 steps, and medians are reported. The log fields are named `newton_s` and `chord_s`. The machine was one 8-core Intel desktop running Windows 11, with other programs using about 25 to 35% of the processor.

## What failed

### Default setting, `rho_max` = 0.35

| Case | Cells | Factorizations | Inner iterations | Median time for 12 steps, s | Speed vs Newton |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 100×100 wet | 10,000 | 45 → 52 (+16%) | 45 → 66 (1.47×) | 0.0516 → 0.0660 | 0.78× |
| 224×224 wet | 50,176 | 45 → 55 (+22%) | 45 → 69 (1.53×) | 0.3054 → 0.4131 | 0.74× |
| 100×100 rain | 10,000 | 45 → 41 (-9%) | 45 → 64 (1.42×) | 0.2114 → 0.2177 | 0.97× |
| 224×224 rain | 50,176 | 44 → 39 (-11%) | 44 → 68 (1.55×) | 1.4663 → 1.5259 | 0.96× |
| 316×316 rain | 99,856 | 44 → 39 (-11%) | 44 → 68 (1.55×) | 3.0646 → 3.5341 | 0.87× |
| 500×500 rain | 250,000 | 43 → 40 (-7%) | 43 → 69 (1.60×) | 8.5550 → 9.3506 | 0.91× |

Arrows read from full Newton to chord-Newton. A speed below 1.00× means chord-Newton was slower.

On the advancing wet front, reuse led to more factorizations, not fewer: up to 22% more. With rain on every cell it saved 7% to 11%. Inner iterations grew by 1.42× to 1.60× in all six cases, which is past the 1.4× limit set for dropping the method. A seventh case, on a small 30 × 30 grid, stayed under that limit but was also slower; its log was not kept, so it is reported separately under Evidence.

### Other settings

| Case | Cells | Reuse limit | Factorizations | Inner iterations | Median time for 12 steps, s | Speed vs Newton |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 100×100 wet | 10,000 | 0.10 | 45 → 45 (+0%) | 45 → 46 (1.02×) | 0.0469 → 0.0458 | 1.02× |
| 224×224 rain | 50,176 | 0.10 | 44 → 41 (-7%) | 44 → 48 (1.09×) | 1.3946 → 1.4040 | 0.99× |
| 316×316 rain | 99,856 | 0.10 | 44 → 42 (-5%) | 44 → 48 (1.09×) | 2.8336 → 2.9202 | 0.97× |
| 100×100 wet | 10,000 | 0.20 | 45 → 45 (+0%) | 45 → 47 (1.04×) | 0.0762 → 0.0715 | 1.07× |
| 224×224 rain | 50,176 | 0.20 | 44 → 43 (-2%) | 44 → 55 (1.25×) | 1.2973 → 1.3620 | 0.95× |
| 316×316 rain | 99,856 | 0.20 | 44 → 44 (+0%) | 44 → 58 (1.32×) | 2.8428 → 3.1467 | 0.90× |
| 100×100 wet | 10,000 | 0.50 | 45 → 54 (+20%) | 45 → 65 (1.44×) | 0.0606 → 0.0834 | 0.73× |
| 224×224 rain | 50,176 | 0.50 | 44 → 37 (-16%) | 44 → 69 (1.57×) | 1.3017 → 1.4215 | 0.92× |
| 316×316 rain | 99,856 | 0.50 | 44 → 37 (-16%) | 44 → 69 (1.57×) | 2.8753 → 3.0425 | 0.95× |

Over all 15 logged runs, chord-Newton ran at 0.73× to 1.07× the speed of full Newton. Only two runs beat full Newton, and in those the old factor was reused just once or twice, so there was almost no reuse to credit. Those gains, 2% and 7%, are no larger than the spread between repeated runs. The best saving in factorizations was 16%, at `rho_max` = 0.50, and those runs were still slower.

### Accuracy was never the problem

The largest difference in water surface was 3.6e-13 ft, and stored volume agreed to within 1e-14 of its value. Repeating a run five times gave identical water surfaces at every step.

These are measurements, not a proved bound. Related work in Lean, [`two_iterate_root_distance_bound`](https://github.com/gpt-cmdr/floodproofs/blob/main/domains/faer_direct_accel/FloodLeanFaerDirectAccel/Proof/ChordNewtonRootEquivalence.lean), shows that two answers passing the same residual test must be close **if** the residual grows at least in proportion to the error in water level. We have not shown that these runs meet that condition, so the theorem does not cover them. It also says nothing about cost, and cost is what failed.

## Why we think it fails

This part is our explanation, not a measurement.

1. Newton already needs fewer than four inner iterations per step on average here, and the first solve of each outer iteration must be fresh. Little is left to reuse.
2. A chord step converges more slowly than a Newton step. One extra iteration also pays for assembly, the residual and a triangular solve.
3. Where dry cells become wet, the storage diagonal jumps. The old factor is then a poor guide, and its solve is wasted.

## Evidence

- `logs/chord_kill_test_rho035.csv`: the six default runs.
- `logs/chord_kill_test_rho_sweep.csv`: the nine runs at other settings.

Both are the raw output of the test. The tables above are computed from them.

**Reported without a log.** Two results come from our notes only, because the raw output was not kept. Neither is counted above.

- *30 × 30 wet case, 900 cells, default setting:* factorizations 46 → 47, inner iterations 46 → 61 (1.33×), speed 0.88×. This is the one default case that stayed under the 1.4× limit.
- *Reuse without the guard:* on the repository's 30 × 30 wetting test, the run failed to converge. It jumped between the same two states until it hit the limit of 20 inner iterations.

**Code.** The starting solver is public. The ordering change and the chord-Newton change are not yet public, so this result cannot be repeated exactly today.

## What This Does NOT Show

- That chord-Newton fails in general. Only this solver, on one synthetic problem, was tested.
- Anything about real HEC-RAS models. None were run.
- Anything about full shallow-water solvers, meshes above 250,000 cells, several threads, or a solver where factoring costs much more compared with solving.
- Exact timings for another computer. This was one shared machine.
