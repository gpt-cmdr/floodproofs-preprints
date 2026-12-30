# Evidence and recalculation guide

The claim IDs below correspond to verbatim quotations in [metadata.json](metadata.json). The [manuscript](manuscript.md) reports measurements, release behavior and recommended checks separately.

## Fixed sources

- [Stage C data dictionary and CSVs](https://github.com/gpt-cmdr/floodproofs/tree/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/papers/multi_storm_ensemble_batched_engine/data) and [extraction code](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/papers/multi_storm_ensemble_batched_engine/stage_c.py). At that revision run `python papers/multi_storm_ensemble_batched_engine/verify_numbers.py` from the repository root to check the public snapshot. The groupings below reproduce this note's additional calculations.
- [Release source](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/tree/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2) and [individual references](references.bib). The technical note uses the existing Stage C population described in Paper 2. The references to Paper 1 use its main title and v2 snapshot.
- The C1 manifest digest appears in `sources.csv`. Archived run logs, compact comparisons, full reports and the campaign summary were checked separately. They are outside the public extracts. The measurements below are reproducible at the table level without accessing those files.

## C01–C03 · Execution and arithmetic

Count every `cpu.csv` row once. Check `exit_code`, `dss`, `solver_ran`, `threads`, `accuracy_tier` and the populated grade fields. Exit and DSS status are public. HDF completion, the preliminary loader failures, cache placement and the binary inspection are documented in the campaign materials. HDF byte counts and failed launches are outside the public CSV.

Inspect `.github/workflows/ci.yml` for the executable disassembly checks and `crates/fast-unsteady-cli/src/main.rs` for `select_small_mesh_solver`, the Linux oneMKL caveat and loss rounding. The hardware catalog is in `crates/fast-unsteady-cli/src/advise/hardware.rs` and DW thread limits are in `crates/fast-unsteady-2d/src/route.rs`. The measured default SWE selection comes from `solver_ran`. The executable check cannot establish bitwise equality.

## C04–C06 · Solver and phase tables

1. Group `native.csv` and `cpu.csv` by exact `(case, cores)`. For the one- and eight-core tables exclude native tags starting `native-`. These are separate controls. Keep the original and `nodeidx1` keys distinct.
2. For timed CPU rows require `follow_ras_exactly=False` and `cn_loss_mode=windows (default)`. For the shipped comparison use `solver_requested=faer` for DW and `solver_requested=default` for SWE-ELM, as specified by `single_storm.csv`. For solver-specific columns select the named request across equations. Omit empty groups.
3. Average the available repeats on each side before division. Cross-check process means, repeat counts and shipped ratios against `single_storm.csv`. Use unrounded means for phase ratios. Take the median across settings, count ratios above unity and take extrema over wins only. Exclude `guad-dw-20m-nodeidx1` for the primary eight-core count.
4. Match `init_s` to `setup_s` and `time_loop_s` to `loop_s`. Use `wall_s` minus the two measured phases for each remainder. The CPU setup components are defined in `stage_c.py` under `setup_seconds`. See `timing.rs` in the CLI and `phases.rs` in the 2D crate. The remainder includes uninstrumented time. It cannot price DSS alone.

To check the timing wins against parity, keep the shipped rows above and join the case and core count to nonblank `stage_grade_vs_oci_compact` values for that solver and policy. Count each setting once, including a grade on a repeat. Tabulate `accuracy_tier` separately across the CPU records.

## C07–C10 · DSS and step policy

- In `dss.csv`, divide `dss_span_s` by `trace_s` and express as a percentage. See `docs/dss-output.md` and `crates/fast-unsteady-cli/src/dss_out.rs` for preparation, the timing boundary, replacement and omission behavior. The trace is native. For the separate CPU observation, average the DSS seconds in the two retained eight-core Galveston default receipts and convert to milliseconds. Those individual writer timers are absent from the public extracts.
- In `convergence.csv`, calculate `100 * (converged_wall_s / exact_wall_s - 1)` per row. Match each side to the first run of the corresponding case, solver and policy in `cpu.csv`. Group on case to check that redone, capped and unresolved counts agree across available solvers. Inspect the individual counts before comparing the two policies.
- Read `crates/fast-unsteady-2d/src/pieces.rs`, `docs/converged-steps.md` and the v0.7.0 entry in `CHANGELOG.md`. The Spring release test used `faer` on four CPU cores. The full-momentum tests, including the longer-step MIDG02 example, used `gpu-amg-vram` on a GTX 1660 Ti. They do not enter the Stage C pairs.

## C11–C16 · Parity

Filter nonblank `stage_grade_vs_oci_compact` rows, group by `solver_ran` and count `L2` and `stage_bitwise=True` independently. Enumerate every other stage verdict with `max_dwse_ft` and `cells_over_0p01`. Preserve both step policies and both loss settings for grading. Use `stage_bitwise` on the Linux loss control and `docs/known-gaps.md` for the rounding convention.

Separately tabulate nonblank `full_grade_vs_lambda_native` values and join on `tag`. Keep `not graded` distinct from `not at parity`. See `harness/compare.py` for the grade definitions. For BaldEagle p01 at 72 h, both the follow-mode and default-retry peak statistics come from the retained compact reports (`peak_max_ft` and `peak_cells_over`). The public CSVs omit those fields. The MIDG02 SWE face maximum comes from the retained full report. The count of zero-flow faces is a reported diagnostic in Paper 2 and the C1 summary. The public CSVs alone cannot reproduce these face or peak details.

## C17–C20 · Boundary control

Read ND-5 in `docs/native-defects.md` for the compiled lookup rule, active line counts and saved rows. For the stage count, take all graded Guadalupe rows in `cpu.csv` across both inputs, solvers and core counts and check `stage_bitwise`. Paper 1 reports the native outflow totals from unpublished records. The public tables omit these volumes. For the timing table, in `guadalupe.csv` select eight requested cores, exclude the separate native control from the mean and select CPU `faer`. Compare these tags with `native.csv` and `cpu.csv`. Retain the control's wall time separately. Use the two `group=corpus` device results per input in `mode1.csv` and take `ts_max_ft`, not the peak statistic. Compare only like decks.

Subtract original from edited native mean wall and initialization seconds separately. Divide the initialization change by the wall change before rounding. The phase difference is an accounting result. It does not identify a cause inside native startup or prove the accuracy of any individual outlet discharge. The five checks are recommendations derived from the observed failure modes.
