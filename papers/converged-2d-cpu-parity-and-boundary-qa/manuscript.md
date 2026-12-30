> **UNANNOUNCED LIVING PREPRINT — REVIEW DRAFT (v1, 2026-12-30)**
>
> **FloodProofs Technical Note · Paper 4**
>
> **Regulatory notice.** `fast-unsteady` is experimental software. It is not HEC-RAS. Neither the software nor this note carries USACE or HEC endorsement, regulatory approval or a P.E. seal. These benchmarks cannot support permitting, flood certification or decisions about the safety of any site.

# When matching water levels hide closed outlets

**CPU parity, step convergence and boundary checks for 2D flood models**

**William M. Katzenmeyer, P.E., C.F.M.** · CLB Engineering Corporation · @gpt-cmdr · ORCID [0009-0009-3288-8204](https://orcid.org/0009-0009-3288-8204)

## Abstract

On a composite flood model, two programs agreed bit for bit on every saved cell stage while omitting 151 of 152 outlets. Opening the outlets preserved CPU stage agreement and changed the apparent speed advantage chiefly through native startup. We reanalyze quiet CPU measurements of `fast-unsteady` v0.7.0 against Linux HEC-RAS 7.0.2. The shipped solver policy finished sooner in 14/14 one-core settings and 22/23 eight-core settings with the outlet edit excluded. Three of those eight-core wins failed the stage test. Across 13 paired comparisons, retrying unconverged steps added 4.70%–21.17% to elapsed time and left zero steps flagged as unconverged. Of 75 saved-stage comparisons, 69 passed the 0.01 ft test. In a separate assessment, 20 of 23 reports met the full L2 criteria. These require a maximum water-surface elevation difference of 0.01 ft or less and passing discharge, volume and wet/dry checks. We give a procedure for auditing boundary routing, solver selection, stopped iterations and output coverage before interpreting a timing ratio.

## Plain-language summary

Two programs can calculate the same water level because both kept the same outlet closed. Check which lines actually carried water, then look at the first cells to get wet and the times when the calculation struggled. Time the whole job as well as the part that advances the flood. Otherwise a long startup can make a modest change in calculation speed look much larger.

## 1. What a CPU comparison measures

### 1.1 Fix the work and read the solver receipt

We use the public Stage C extracts [@stageC] and the corresponding release [@release]. Here **native** means Linux HEC-RAS 7.0.2 and **CPU** means the published Linux `fast-unsteady` v0.7.0 executable. Both ran on quiet OCI VM.Standard.E5.Flex infrastructure (AMD EPYC Genoa, native processor recorded as 9J14). The native baseline (2026-12-28/29 UTC) and CPU runs (2026-12-30 UTC) used separate instances. Each machine ran one solve at a time with physical core pinning. The eight-core CPU jobs shared one L3 cache on a larger instance. Native control runs checked that placement [@ensemble]. The core count is the request. Actual workers appear in `cpu.csv`.

All 144/144 measured CPU processes wrote HDF and HEC-DSS 7 and returned exit code 0. That population includes repeats, forced solvers and comparison controls. Five preliminary threaded oneMKL launches failed to load before installation of `libgomp1` and are outside the timing set [@ensemble]. Successful output says nothing by itself about hydraulic agreement.

For diffusion wave (DW), the shipped comparison uses the `faer` direct solver. For the shallow-water cases (SWE-ELM), the default runs report Jacobi-preconditioned conjugate gradients (Jacobi-PCG). An explicit `--solver auto` request selects direct `faer` on eligible 2D-only builds with fewer than 8,000 physical cells across the areas. Omitting the option can give a different result. On Chippewa at eight cores, `solver_ran` records Jacobi-PCG for the default even though the mesh has only 354 cells. Log the solver that ran, the thread count, the loss convention and the time-step policy [@cli].

**What 0-FMA buys.** A fused multiply-add rounds a product and sum together. Separating the operations removes that source of rounding variation when matching a reference computation. The release CI checks Windows and Linux executables in both oneMKL-only and combined release builds for FMA-family instructions [@gates]. On Linux it disassembles the executable and requires a zero count. The archived CPU run summary also records zero on the measured executable on both machines. This is a concrete constraint on the executable. It cannot establish the instruction stream inside every loaded library or identical reduction order across thread counts. In particular, the CLI warns that threaded Linux oneMKL DW results can differ from a single thread. Deterministic arithmetic still needs a fixed route and a direct output comparison.

### 1.2 Compare like settings

A setting is a case, including its equation, duration and input variant, at a requested core count. For each setting we divide mean native process seconds by mean CPU process seconds. Ratios above unity favor the CPU. Each setting gets one vote regardless of its duration or repeat count. We exclude follow-mode and Linux loss controls from these timings. The edited Guadalupe control remains visible for audit. Its additional native repeat stays outside the baseline [@stageC].

| Requested cores and solver | Faster than native | Slower | Median ratio |
|:--|--:|--:|--:|
| 1, shipped | 14/14 | 0 | 2.58× |
| 8, shipped, unedited inputs | 22/23 | 1 | 2.24× |
| 8, shipped, including outlet edit | 23/24 | 1 | 2.37× |
| 8, faer where measured, including edit | 21/23 | 2 | 2.01× |
| 8, oneMKL where measured, including edit | 10/22 | 12 | 0.97× |

The one-core ratios ran from 1.79× to 5.11×. Among eight-core wins the range was 1.27×–8.74×. BaldEagle p19 was the only eight-core loss at 0.85×, compared with 2.72× on one core. Its 3,439 cells used four DW workers for the eight-core request. CPU wall time fell from 17.94 to 14.76 s while native fell from 48.75 to 12.51 s. Both benefited from the larger allocation. Native gained more.

**Check the grade alongside the time.** Three of the 22 unedited eight-core wins failed the stage test (BaldEagle p01 at 72 h, MIDG02 DW and UPGU3 DW). Only the DW cases for Kalamazoo, Muncie and Tuolumne carried the release accuracy tier `L2`. All other cases were `unqualified`. Only one of the 14 one-core settings had a direct stage comparison, a repeat of BaldEagle p06.

Forcing `--solver mkl` was slower than native in 12/22 eight-core settings. The denominators differ because the long BaldEagle p01 run has only the default solver and unedited Guadalupe lacks an eight-core oneMKL run. On the same Kalamazoo SWE case, native took 346.17 s, default Jacobi-PCG 218.12 s, forced `faer` 445.39 s and oneMKL 706.58 s. A solver substitution alone reversed the ordering. These observations on Genoa do not rank libraries across processor families.

### 1.3 Keep three clocks

Native `init_s` ends at entry to unsteady computation. CPU `setup_s` covers startup, bundle open, admission, geometry read, model build and session. The session includes solver setup, initial state and ramp-up. Compare `time_loop_s` with `loop_s` for the event. The remaining seconds equal wall minus setup and loop, including unallocated I/O, result assembly, teardown and other overhead. The instruments have different boundaries. Treat the remainder as an accounting balance and keep the measured wall intact [@stageC].

| Settings | Faster setup | Faster loop | Faster whole process |
|:--|--:|--:|--:|
| 1 core | 12/14 | 14/14 | 14/14 |
| 8 cores, unedited | 21/23 | 21/23 | 22/23 |
| 8 cores, including outlet edit | 22/24 | 22/24 | 23/24 |

The next table gives mean seconds at eight requested cores. Each pair reads **native / CPU**. Values round independently from the process rows.

| Case | Init / setup | Event loop | Remainder | Wall |
|:--|--:|--:|--:|--:|
| BaldEagle p19 DW | 0.504 / 0.162 | 11.885 / 14.495 | 0.120 / 0.107 | 12.509 / 14.764 |
| Galveston SWE | 38.111 / 1.598 | 118.807 / 40.734 | 0.737 / 0.533 | 157.654 / 42.865 |
| Kalamazoo SWE | 329.169 / 206.027 | 16.815 / 12.006 | 0.189 / 0.088 | 346.173 / 218.122 |
| Guadalupe DW, original | 82.244 / 22.960 | 410.635 / 120.115 | 8.047 / 4.641 | 500.926 / 147.716 |
| Guadalupe DW, edited | 458.067 / 22.968 | 418.570 / 121.571 | 8.281 / 5.001 | 884.918 / 149.540 |

Kalamazoo illustrates the cost of getting to the first event step. Its native record contains 10,800 nominal ramp intervals before a 30 min event. A benchmark that starts at the end of the ramp discards most of the elapsed job on both implementations. On Chippewa, a slightly slower CPU loop still accompanied a faster complete run. Report both clocks even when the ordering agrees.

### 1.4 Where DSS fits

The CLI reads the project's DSS request and hydrograph interval before solving. It prepares series from the in-memory results, writes the results HDF first, then uses the pure-Rust DSS core to store supported records in a temporary file beside the output. The writer preserves unrelated records when updating an existing DSS 7 file. An omitted requested output stays in `omitted_outputs` as `dss_output` and can leave a usable HDF with exit code 4 [@writer]. Check the receipt and the actual series, especially when reusing an output directory.

The native Galveston `strace` spans 158.728 s (about 159 s), with 0.525 s between first and last DSS file activity, or 0.33%. That window includes gaps between calls. It is a separate traced execution from the timing means above. The CPU writer's own timer starts inside `dss_out::write`, after record preparation. The two archived eight-core default CPU receipts average 2.67 ms on that timer, within the 0.533 s mean remainder. The public `cpu.csv` and `dss.csv` omit the CPU writer times. Dividing the native trace span by that writer time would compare different operations. Neither clock isolates the marginal cost of producing the files. A native control still wrote DSS with the write option off [@ensemble]. We deduct no DSS allowance from either wall time.

## 2. When a step hits the iteration limit

### 2.1 Choose which question to answer

A successful exit can hide a large water-surface correction. When the plan's iteration limit is reached with the correction still over tolerance, HEC-RAS 7.0.2 keeps the last iterate. The next step starts from it. A local stage oscillation may persist, and its effect on the water balance requires a separate volume check. Compare `Outer Max Water Surface Correction` in the Computation Block with the plan's `2D Water Surface Tolerance` [@retry].

For an eligible 2D event step, v0.7.0 discards the failed attempt and retries the interval in halves down to 1/16 of its original length. If a later piece fails, the solver subdivides the remaining interval and preserves the pieces already accepted. At the floor it accepts the last iterate and reports any unresolved step. A step that converged on the first attempt is untouched. Warm-up and steps coupled to a 1D reach retain the native acceptance policy.

The Computation Block keeps one row for the interval, representing its worst piece. Extrema and volume accounting include every accepted piece. Inspect `engine_report.converged_steps` for `steps_redone`, `pieces`, `shortest_piece_s`, `steps_not_converged` and `first_not_converged_h`. The HDF also records `Fast Unsteady Redone Steps` when a retry occurs. A retry caps the tier at `unqualified` with reason `steps.redone` unless an earlier opt-in already set that tier. A close match to native does not promote it.

For a differential test of the native acceptance policy, use `--follow-ras-exactly`. This disables halving and retains a stopped iterate, including its errors. On DW, matching the native solve limit can additionally require `--allow-unqualified-feature native_iteration_cap` [@retry]. Check the iteration history and the saved arrays before claiming exact agreement.

### 2.2 Price the policy on matched runs

For each case and solver in `convergence.csv`, pair the first eight-core retry run with its first follow run. Overhead is the percentage increase in wall time relative to follow mode. The count columns apply to each available solver in the row. A dash marks a missing pair.

| SWE case and duration | Native capped | Follow unsettled | Default policy redone | Jacobi-PCG overhead | faer | oneMKL |
|:--|--:|--:|--:|--:|--:|--:|
| BaldEagle p01, 1 h | 7 | 7 | 7 | 8.95% | 9.42% | 12.81% |
| BaldEagle p01, 72 h | 4,895 | 4,818 | 2,823 | 15.93% | — | — |
| Cummins, 10 min | 12 | 12 | 15 | 14.65% | 10.27% | 10.67% |
| MIDG02, 36 min | 36 | 36 | 37 | 21.17% | 18.63% | 16.62% |
| Tuolumne, 60 min | 2 | 2 | 4 | 7.56% | 6.73% | 4.70% |

All 13 retry runs finished with zero unresolved steps, at an overhead of 4.70%–21.17%. The intervals chosen for retry can differ from the ones that stalled in follow mode because each accepted piece changes the next starting state. The long breach also shows why native capped counts and follow-mode counts must be recorded separately.

The release notes describe a different test set [@release] [@retry]. They report 0–11% overhead on benchmark plans, 49% on Spring DW at a 1 min step and about 2× total time on MIDG02 SWE at a 5 s step. Spring ran on four CPU cores with `faer`. The full-momentum tests, including the longer MIDG02 step, ran on a desktop GTX 1660 Ti GPU with `gpu-amg-vram`. On Spring, follow and retry took 171 and 254 s. Reported volume error fell from 60.0 to 11.5 acre-ft. Yet 861 cell peaks still differed by more than 0.1 ft from the shorter 2 s reference. Passing an iteration test leaves the choice of time interval open. Shorten the nominal step and examine the same hydrographs again.

## 3. Where parity ends

### 3.1 Three different records

**Cell stage.** For each populated `stage_grade_vs_oci_compact` in `cpu.csv`, the compact OCI comparison checks saved cell water-surface elevations against the matching native file at 0.01 ft tolerance. In this column, `L2` denotes a stage-only pass. Among 75 graded runs, 69 passed the stage test and 26 were bitwise equal. Those 26 are a subset of the passes. The denominator includes a one-core repeat, eight-core runs and two sixteen-core controls, across solvers and policies. Blank comparisons carry no grade.

| Solver that ran | Stage passes / graded | Bitwise stage passes | Stage misses |
|:--|--:|--:|--:|
| faer | 30/32 | 14 | 2 |
| Jacobi-PCG | 15/17 | 3 | 2 |
| oneMKL | 24/26 | 9 | 2 |

**Full output.** The compact files lack flow series. The separate full check uses eight-core `faer` outputs and complete HEC-RAS reference files from Lambda. No Lambda time enters the CPU speed ratios. Full L2 passed in 20/23 reports, with two `not at parity` verdicts and one `not graded`. The release comparator [@grade] checks water surfaces including boundary series, flow tolerances, cumulative volumes, volume-accounting differences and wet/dry disagreements beyond the stage tolerance. It allows for low-flow series and reports raw wet/dry changes separately. Identical cell stages alone cannot establish full L2 or whole-file identity.

**Qualification.** The release assigns `accuracy_tier` to a route and its features. This field answers a different question from either comparison. Keep the tier with the benchmark row even if every saved stage matches.

### 3.2 Account for every exception

| Case | Saved-stage observations | Full-output disposition |
|:--|:--|:--|
| BaldEagle p01, 72 h breach | Both Jacobi-PCG runs missed by up to 5.56 ft. With retries, 9,560 cells exceeded tolerance, versus 2,340 in follow mode. | No full comparison. Both runs were `unqualified`. |
| MIDG02 DW | Four pit-area cells exceeded tolerance with `faer` (3.01 ft maximum), three with oneMKL (1.24 ft). | The `faer` run was `not at parity`. |
| UPGU3 DW | With default loss rounding, both `faer` and oneMKL missed by 0.0121 ft in two cells each. | The default-rounding `faer` run was `not at parity`. |
| MIDG02 SWE | With retries, `faer` passed at a maximum cell difference of 0.0073 ft. | `not graded` with a boundary-face discrepancy. Follow mode reached L2. |

**Save the rising limb.** BaldEagle p01 passed the first-hour stage check in both policies. Over 72 h, the archived compact report for `--follow-ras-exactly` shows a maximum peak-stage difference of 0.0012 ft despite a 5.56 ft time-series miss. A comparison of peaks alone would have hidden the breach discrepancy only in follow mode. With the default retries, peak stage also missed, by up to 2.03 ft, with 30 cells over 0.01 ft. Plot the same cells at the same saved times.

**Keep local misses visible.** For MIDG02 DW the release describes a sensitive pit on a steep face. In separate tests, native one-core and eight-core runs differed from each other by up to 3.29 ft at that pit [@gaps]. The cause of the Stage C discrepancies remains unresolved. For UPGU3, the release distinguishes multiplication by a rounded reciprocal on Windows from division on Linux for the curve-number loss rate below initial abstraction. The default follows Windows. With `--cn-loss-mode linux`, the UPGU3 `faer` control matched Linux stage bit for bit. Preserve both runs when documenting the effect of that switch.

**Inspect face series even on a cell pass.** The MIDG02 SWE full report records a maximum `Stage per Face` difference of 16.6 ft. The archived diagnostic summarized in Paper 2 [@ensemble] identifies 914 faces at one saved time with zero native flow there. The flow test passed. The face-stage discrepancy still prevents a full pass. Its cause remains open, and zero flow at that instant cannot establish that the discrepancy is harmless.

## 4. A boundary check that stage parity cannot perform

### 4.1 Read the compiled node table

A boundary line carries a flow-area name and a `Node Index`. The index is the one-based row of the receiving area in `Geometry/GeomPreprocess/Node Info/Node Attributes`, including storage areas in the count. It is easy for a script that merges decks to write the line's ordinal there. In the 7.0.2 tests documented as ND-5 [@node], a number that identified no 2D area left the associated faces closed and produced no line output or diagnostic. A number pointing to another 2D area can instead redirect the line or trigger an error. Check the area identity as well as the range.

The Guadalupe composite has 5,365,818 physical cells (5.37 million) and a 20 min DW event. Its component meshes remain hydraulically disconnected. The intended receiving area occupied row 1. The original deck assigned `1..152` to the lines. Only the first line identified that area, leaving 151 of 152 outlets closed. The CPU reproduced the omission. All six saved stage rows matched bit for bit.

To test the intended routing, the edited deck used `Node Index = 1` for every line. That value is specific to this compiled geometry. Always derive it from the area table. Use a separate copy, change only the indices, rerun both programs on that copy and check the line list again. The release also has a standalone diagnostic switch, `--correct-bc-node-index`, that can apply otherwise omitted lines by area name. Switching it on for just one program would change the boundary conditions of the comparison.

### 4.2 Compare each input against its own baseline

| Measure | Original numbering | Indices matched to area |
|:--|--:|--:|
| Active boundary lines | 1/152 | 152/152 |
| Native initialization, s | 82.24 | 458.07 |
| Native wall, s | 500.93 | 884.92 |
| Eight-core CPU wall, s | 147.72 | 149.54 |
| Native / CPU event loop | 3.42× | 3.44× |
| Native / CPU wall | 3.39× | 5.92× |
| CPU maximum saved-stage difference, ft | 0.0 | 0.0 |
| A10 and A100 maximum saved-stage difference, ft | 0.0 | 0.192 |

All five graded Guadalupe CPU runs matched their respective native stages bit for bit. On each input, `faer` matched at eight and sixteen cores. The remaining comparison used oneMKL at eight cores on the edited input. Only the original input had a full L2 comparison. Both default GPU comparisons exceeded 0.01 ft after the edit [@dwGPU] [@ensemble].

Paper 1 reports that native outflow rose from 0 acre-ft on the original input to 5.77 acre-ft after the edit [@dwGPU]. These volumes come from unpublished native records. They show that water left the edited model, but do not establish agreement at individual outlets.

Of the 383.99 s increase in native wall time, 375.82 s came before the event loop. That is about 98% of the increase. The edited baseline is one native observation. A separate 882.51 s control supports the long elapsed time but has no phase split. The shift from 3.39× to 5.92× therefore says little about how quickly the CPU advances the flood. Retain the edited comparison for diagnosis and exclude it from the primary speed count.

### 4.3 Five checks before reporting a speedup

1. **Resolve every outlet.** Join the compiled line list to the node table by index. Compare the resolved area with the name and the intended downstream boundary. Record missing lines and unexpected assignments.
2. **Prove that water can leave.** Match expected lines to output series. Inspect flow direction, time of first discharge, cumulative outflow and the volume balance. Distinguish an absent series from an active line that stays dry.
3. **Align the clocks.** Match initial water, forcing, warm-up, event window and output requests. Record initialization, event loop, remaining wall time and DSS status. Check the actual solver and workers before comparing seconds.
4. **Locate the difficult steps.** Mark native corrections over tolerance, retries and unresolved times on the hydrographs. Preserve the tier. Use follow mode for diagnosis and a shorter nominal interval to test sensitivity.
5. **Inspect the first wet cells.** Compare wetting time, stage history and face flow near outlets, isolated pits and any breach. Trace the largest difference back to its first saved occurrence. Report failed or missing checks next to the timing.

## 5. Relationship to the companion papers and scope limits

Paper 1 (v2 at `b66e810b`) develops the single-plan GPU algebraic multigrid architecture for semi-implicit diffusion wave [@dwGPU]. Paper 2 (at `475c7cb8`) studies multi-storm GPU ensembles, shared preconditioning and explicit Mode 2b scaling [@ensemble]. Both describe the outlet example. This note reuses those measurements to separate CPU solver choice, elapsed phases, iteration policy and input checks. It contributes a practitioner audit of the same evidence. The three papers are not independent replications.

### What this note does not show

The cases are selected benchmark windows with limited repeats. Solver coverage differs, a successful run can remain unqualified, and many timings lack a paired full grade. The public tables support recomputation of the summaries. They omit the prepared decks, raw traces and full result files needed to rerun the hydraulics or independently inspect every face. Agreement between implementations cannot establish that the deck represents its intended watershed or that either prediction matches observations.

**Disclosure and reproducibility.** The author's company develops the software being evaluated. AI assistance and the extent of human verification are recorded in [AI_DISCLOSURE.md](AI_DISCLOSURE.md). The [claim map](CLAIM_MAP.md) gives row selections, formulas and evidence limits. [References](references.bib) are pinned to the versions used here.
