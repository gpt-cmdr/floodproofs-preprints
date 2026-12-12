# Benchmark reproduction plan — ras-commander-fast-map v0.25.0

Purpose: turn the project's reported results into results a third party can regenerate, and close the gaps that block submission. Nothing in this plan has been executed yet.

## 1. Pinned inputs

| Item | Pin |
|---|---|
| Engine source | tag `v0.25.0`, commit `1c5763a8ca6442b36f815b37c46b2bd876e6e316` |
| Windows wheel SHA-256 | `47ddacdb68be2eff632ea569b92701c9ea8bb7686cec554538e8af562ce84acf` |
| Linux wheel SHA-256 | `2fd993bae9037a44fb72442049072a0cf0794f84f2cc73e9683093c3146472de` |
| Source distribution SHA-256 | `9557e212dc8e7677a3b352939f1a05dd092312db0cdeeb7569d932ef52901f8a` |
| Driver | `ras-commander` 0.126.0 (`RasFim`, `RasMap.store_all_maps`) |
| Comparison wheels | `ras-commander-fast-map` 0.23.0 and 0.24.0 from PyPI |
| Reference tool | HEC-RAS 7.0.1 (record the full build string) |
| Model | `BaldEagleCrkMulti2D` example project, 20 ft terrain, computed fresh (`p05`, `p04`, 4 cores) |

Record SHA-256 of the computed plan HDF files and terrain. A different solver build changes the results: the repository notes 968,379 wet maximum pixels for a fresh 7.0.1 run and 973,902 for an older computed file.

## 2. Reported values to reproduce

| Run | Clock | Reported (s) | Samples |
|---|---|---:|---|
| `p05` derived maxima, HEC-RAS 7.0.1 | end to end | 367.362 (367.362, 391.925, 365.538) | 3 |
| `p05` derived maxima, v0.23.0 | end to end | 137.057 (157.121, 128.070, 137.057) | 3 |
| `p05` derived maxima, v0.24.0 | end to end | 116.855 (137.742, 106.699, 116.855) | 3 |
| `p05` derived maxima, v0.25.0 CPU | end to end | 17.651 (19.369, 15.933) | 2 |
| `p05` derived maxima, v0.24.0 CPU | engine only | 58.080 | 3 |
| `p05` derived maxima, v0.25.0 CPU | engine only | 9.413 (9.413, 8.676, 10.881) | 3 |
| `p05` derived maxima, v0.25.0 GPU | engine only | 6.477 (6.321, 6.477, 7.990) | 3 |
| `p05` whole simulation, CPU / GPU | engine only | 2.870 / 1.428 | 3 |
| `p04` whole simulation, CPU / GPU | engine only | 5.314 / 1.573 | 3 |

Parity gate for every run: 0 mask differences and 0 binary32 bit differences on base rasters. Also compare overview levels where written.

## 3. Protocol

1. Fresh host or clean user profile. Record CPU, RAM, disk, GPU, driver version, OS build, power plan and background load.
2. Pin four CPUs for every runner. For HEC-RAS set `native_cpu_limit=4`, one GDAL thread per helper, and delete `*.PostProcessing*` caches before each run.
3. One warm-up, then at least five rounds with rotating runner order, all in one session.
4. Report median, minimum, maximum and every raw value. Never multiply ratios from different campaigns.
5. Record end-to-end and engine-only clocks separately, using the definitions in manuscript Section 4.2.
6. Write each run's parity counts, output hashes and the engine's `report.json` to a receipts folder that ships with the package.
7. Use `gpu_strict` for GPU runs and fail if the report does not confirm GPU execution.

## 4. Work items

| ID | Item | Done when | Blocks submission |
|---|---|---|---|
| T1 (open pre-journal gate) | Public reproduction package: scripts, pins, checksums, receipts | A third party regenerates manuscript Tables 1 and 2 from public downloads | Yes |
| T2 (open pre-journal gate) | Same-session interleaved rerun, n ≥ 5: HEC-RAS 7.0.1, v0.24.0 and v0.25.0 (CPU, and GPU where it can be requested), including v0.25.0 end to end | Table 1 has one session, median, minimum and maximum | Yes |
| T3 (open pre-journal gate) | `corner_fit_bound` overshoot census on at least three public HEC-RAS example models (candidates include `BaldEagleCrkMulti2D` and `Davis`; confirm each is publicly obtainable) | Table of clamped-corner counts, excursion magnitudes, L distribution, affected delivered pixels, per model and HEC-RAS version. Models with no overshoot are reported too | Yes |
| T4 (open pre-journal gate) | Additional hardware: DX12, Metal (Apple UMA), AMD, Intel iGPU, a recent NVIDIA GPU | Parity counts and timings per backend. Failures reported | Yes for any portability claim |
| T5 (open pre-journal gate) | Linux timing and parity against Windows-generated references | Reported table | Recommended |
| T6 (open pre-journal gate) | Independent-host rerun by someone other than the author | Signed-off receipts | Recommended |
| T7 (open pre-journal gate) | Scaling: threads 1, 2, 4, 8; several window and GPU budget sizes | Runtime, peak memory, window-seam bit identity | Recommended |
| T8 (open pre-journal gate) | GPU tests that fail when no adapter is present, run on a GPU runner, including integration tests | CI log names the adapter and backend | Yes |
| T9 (open pre-journal gate) | Adversarial GPU vectors: subnormals, signed zero, NaN, infinity, ties, near-overflow | Parity or documented divergence per backend | Recommended |
| T10 (open pre-journal gate) | Analytic cases: tilted plane, and the three-point illustration of Section 6.2 | Error against closed form | Recommended |
| T11 (open pre-journal gate) | Large-grid rerun (761 M pixel model) with v0.25.0 | Reported with exact clock boundary | No |
| T12 | Confirm single-profile Max depth and WSE timing for v0.25.0 | Value or explicit omission | No |
| T13 (open pre-journal author gate) | Per-rule provenance table and license review, including .NET interoperability use (Section 5.1) | Table complete, repository notes reconciled, human sign-off recorded | Yes |

## 5. Release and submission hygiene

The three documentation corrections below are upstream changes that have not been made. Land them before minting the archival DOI.

- [ ] Archive the tagged source and package with a DOI.
- [ ] Unblock crates.io (registry release of the `terrio` dependency) or state the archive as the citable source.
- [ ] Correct the Windows wheel size in `CHANGELOG.md` (published: 18.09 MiB; stated: 24.77 MiB).
- [ ] Complete the README license expression to match `Cargo.toml`.
- [ ] Narrow the "Vulkan/DX12/Metal" parity wording until T4 is done.
- [ ] Notify the HEC-RAS team of the overshoot reproduction and record the date.
- [ ] Review license terms and tabulate the provenance of each reproduced rule.
- [ ] Do not submit to JOSS before late April 2027 (six months of public history). Any JOSS submission is outside this FloodProofs working preprint.
- [ ] Do not repeat the "+8% shader cost" figure from `docs/benchmarks.md` Section 4 unless both GPU Froude modes are timed warm, with telemetry kept, on non-periodic inputs (extend T9).
- [ ] Check current *Environmental Modelling & Software* author guidance (highlights, availability section, AI declaration).

### 5.1 Provenance and license gate (T13)

Nothing in this table has been determined. Fill it from repository history and the author's knowledge, not from inference.

| Method or path | Black-box output comparison | .NET API interoperability calls | Other source | License review sign-off |
|---|---|---|---|---|
| `rasmapper-plain-sloping/1` | open | open | open | open |
| `rasmapper-sloping-velocity/0` | open | open | open | open |
| `rasmapper-depth-velocity-products/1` | open | open | open | open |
| `whole_simulation` | open | open | open | open |

Repository notes to reconcile (under `feature_dev_notes/effective_terrain_modifications/` and in `CHANGELOG.md`): `README.md` there says its rules were derived from RAS Mapper outputs only, with no vendor code read, decompiled or disassembled; `round6_oracle/README.md` documents scripts that load `RasMapperLib` and call its methods, for diagnosis only; the change log cites interoperability studies and describes some behaviour as "source-verified". These notes may differ in scope. That has to be established and written down.

## 6. Stop rules

- Any mask or bit difference in a qualified method: stop, record it, and do not report a speed ratio for that case.
- A reference tool that differs between repeated runs: report the variation and exclude the case from parity claims.
- If T3 finds no overshoot in public models, say so and keep the observation scoped to the single model.
