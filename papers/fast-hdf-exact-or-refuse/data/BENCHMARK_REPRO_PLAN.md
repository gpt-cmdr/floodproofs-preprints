# Benchmark Reproduction Plan: `ras-commander-fast-hdf` + `ras-hdf-test-corpus`

**Status of this document:** a *plan*. **No benchmark was run to produce the manuscript.** Every timing in `manuscript.md` is a recorded figure copied from `docs/performance.md` (run of 2026-10-30) or `README.md` (run of 2026-10-26) of `gpt-cmdr/ras-commander-fast-hdf`, tagged `[R]`. This plan specifies the fresh, pinned, public re-runs (`BT-01`..`BT-08` in `CLAIM_MAP.md` §3) that must exist, with hashed CSV outputs, before any speedup sentence in the manuscript is strengthened or re-dated.

**Author:** William M. Katzenmeyer, P.E., C.F.M. (ORCID `0009-0009-3288-8204`, CLB Engineering Corporation, `https://clbengineering.com/llm-forward`)
**Freeze anchors:** engine `main` @ `3ec9ea42752c5d8ee57e211621318532622bc41f`; corpus `v1.0.1` (tag commit `6be647713da1abc9af72a56fc42c630a6a54f1e2`, DOI `10.5281/zenodo.23641996`).

> **Scope boundary.** This plan reads public repositories and public data only. HEC-RAS is developed by the U.S. Army Corps of Engineers Hydrologic Engineering Center; this project is independent and not affiliated with, endorsed by, or supported by HEC or USACE.

---

## 0. What exists today and what does not (verified at the freeze anchors)

| Item | State |
| :--- | :--- |
| Reader-level perf probe: `examples/perf_probe.rs`, `examples/perf_metadata_probe.rs`, `scripts/perf_probe_h5py.py`, `scripts/perf_probe_report.py`, `scripts/PERF_PROBE.md` | **Exists.** Measures engine reads against `h5py` on user-supplied plan HDF files (default 7 repetitions; hashes every numeric call). Does **not** time ras-commander methods, fluvial-pluvial, polygons, or Arrow layers. |
| Method-level harness behind `docs/performance.md` (fresh process per measurement, rotated order, hashed results, sparse design of 58 measured pairs across 20 methods and 9 public models) | **Not committed.** Needs to be re-created as `bench_public.py` (specified in §4). |
| Pure-kernel (graph build / classify / polygonize) timing harness | **Does not exist.** The "8,400-10,288x" figure has no public source (`CM-21`). |
| Corpus oracle runner over the 139 oracle files | **Does not exist** in CI. Spec in §4 (`BT-03`, `BT-06`). `generate_expected.py --manifest` exists and can be reused. |
| Large public models (Glaise Creek 582,934 cells; BaldEagleDamBrk.p07 87,039 cells, 483 MB) | **Not in the corpus** (largest corpus file 64.3 MB; excerpts keep first 8 + last time rows). They must be fetched from their original public sources (§2.2). |
| `make_perf_fixture.py` (corpus) | Generates a large *synthetic* 2D-results HDF from a 7.0.1 template (`--cells 2000000 --times 200`); never shipped. Usable for scaling only; its numbers must be labelled synthetic. |

---

## 1. Ground rules (apply to every experiment)

1. **Pin everything.** Record in `env.lock.json`: OS build, CPU model and logical-CPU count, RAM, storage type, power plan, antivirus state (exclusions or real-time scan on/off), Rust toolchain (`rustc -Vv`), Python version, and the exact versions and wheel SHA-256 of ras-commander, ras-commander-fast-hdf, h5py, HDF5, NumPy, pandas, Shapely, GeoPandas, pyproj, PyArrow. Install with `pip install --require-hashes -r requirements.lock`.
2. **Fresh process per measurement; rotated arm order; at least 3 rounds; one untimed first-touch process per arm and case.** Report the median and the min/max (or IQR) of the repeat-call times; keep first-call and repeat-call separate; state the file-cache condition (`warm` unless a cold-cache protocol in §6 is used). This follows the design that `docs/performance.md` describes and the cautions in the cited benchmarking literature (`mytkowicz2009`, `kalibera2013`, `hoefler2015` in `references.bib`).
3. **Hash every result** (values, dtypes, columns, index, CRS, geometry, attributes) and refuse to report an unqualified hash-identical speedup between arms whose hashes differ. Two documented exceptions are allowed and must be labelled explicitly, never pooled with hash-identical ratios: (a) the documented 0.106.1 behaviour change, labelled `"same call, different output — 0.106.1"`, and (b) `H0` vs `H1` differences caused by the PR #96 geometry/area hardening, labelled `"same call, changed output — hardening"`, with both hashes and the field-level diff recorded alongside the timing.
4. **Quiet-machine gate.** Do not start a case while any build, test or HEC-RAS process runs; log total CPU every 30 s; repeat any case whose timed processes overlapped other load.
5. **Never hand-edit a CSV.** Generated CSVs are written once, then hashed:
   ```text
   sha256sum results/*.csv env.lock.json bench_inputs.lock.json requirements.lock > results/SHA256SUMS.txt
   ```
   On Windows without `sha256sum`: `python -I -B -c "import hashlib,sys;[print(hashlib.sha256(open(p,'rb').read()).hexdigest(),p) for p in sys.argv[1:]]" results/*.csv`.
6. **A manuscript number may change only by a commit that (a) adds the CSV and `SHA256SUMS.txt`, (b) updates the `CLAIM_MAP.md` row from `R`/`BT` to `V` with the CSV SHA-256, and (c) re-dates the sentence.** Negative or null results are reported, not dropped.
7. **Report the arm definition with every speedup:** "upgrade speedup" (ras-commander 0.106.1 vs later release + engine) and "`h5py`/`auto`" (same release, two modes) are different quantities (`manuscript.md` §5.3).
8. **Log identity with every row:** engine commit, wheel SHA-256, `API_VERSION`, adapter version and commit, and the backend that actually served each call.

---

## 2. Inputs

### 2.1 Corpus fixtures (correctness and small-model timing)

```bash
git clone --depth 1 --branch v1.0.1 https://github.com/gpt-cmdr/ras-hdf-test-corpus.git corpus
python -I -B corpus/scripts/fetch_corpus.py --tag v1.0.1 --profile smoke    --dest .corpus --expected
python -I -B corpus/scripts/fetch_corpus.py --tag v1.0.1 --profile core     --dest .corpus --expected
python -I -B corpus/scripts/fetch_corpus.py --tag v1.0.1 --profile extended --dest .corpus
python -I -B corpus/scripts/fetch_corpus.py --tag v1.0.1 --profile legacy   --dest .corpus
```

`fetch_corpus.py` verifies the archive against `SHA256SUMS` and every extracted file against `manifest.json` and exits non-zero on any mismatch. Verified on 2026-12-11 for `smoke` only (23 files); the other three profiles (124 files) are `BT-03` work. The four compressed profile assets total 526,257,518 bytes, excluding the expected-value assets; the unique extracted files total 594,636,142 bytes.

### 2.2 Large public models (performance only)

The corpus cannot reproduce Table 1 (see `CM-27`). The original public models named in `docs/performance.md` are:

| Model | Public source to record | Size / role | Plan files used |
| :--- | :--- | :--- | :--- |
| HEC example project `BaldEagleCrkMulti2D` (HEC-RAS 7.0.1 results: p03 = 18,066 cells, p07 = 87,039 cells, p18 = 4,425 cells) | HEC example-projects archive from the HEC-RAS download page (`https://www.hec.usace.army.mil/software/hec-ras/`); results must be **computed** with HEC-RAS 7.0.1 (or taken from a documented computed archive) | p07 plan HDF about 483 MB (figure taken from the planning blueprint, not verified here) | p03, p07, p18 |
| FEMA eBFE `1101001306` (Glaise Creek-White River), plan `p01`, HEC-RAS 6.3.1 results | FEMA eBFE model download for that HUC; **record the exact URL, archive name and SHA-256 at download time** | 582,934 cells, 1,393,564 faces | p01 |
| `JUL2020_D100RAS.p04` (340,248 cells / 705,332 faces) and the other models in the S1 matrix | **Source not stated in `docs/performance.md`; identify and record before use, or drop from the public matrix** | - | - |

**`bench_inputs.lock.json`** (new; written by the first run): one object per input with `id`, `public_source_url`, `retrieved_utc`, `archive_sha256`, `member_path`, `member_sha256`, `bytes`, `hec_ras_version_written`, `licence_or_status`. A model whose public source cannot be recorded is excluded from the public tables (a private-model run may be reported separately as "not reproducible by third parties").

---

## 3. Software arms (columns)

**One verified adapter for engine comparisons.** The S1 adapter (ras-commander 0.112.0) requires extension `API_VERSION` 11 and cannot load a `main` build, which advertises 12. Its PyPI metadata also constrains the engine to `>=0.2.5,<0.3`. The candidate common adapter is **ras-commander 0.125.1** (PyPI metadata `ras-commander-fast-hdf>=0.5.0,<0.6`; the source at its tag accepts API 11 or 12, checked 2026-12-12). Before timing, verify on every arm that the extension loads and that calls are served natively; a silent `h5py` fallback voids the arm.

**Hardening comparison (isolates PR #96).**

| Arm | Definition |
| :--- | :--- |
| `H0` | Engine built from the **first parent** of the PR #96 merge, `a28499e93e3d9c65122ddcef7b1518aff3efa564` |
| `H1` | Engine built from the **PR #96 merge**, `5d548fdc97ae397f5fe81043acfa0bc16973cf28` |

Both use the same adapter, the same features (`extension-module,exports-all,exports-pmtiles`), the same toolchain, target, interpreter and dependency wheels, and `native` mode. Both report version `0.5.2`, so identify them by commit and wheel SHA-256, never by version string.

**Release comparison (not an isolation of the hardening).** `R0` is the published `0.5.2` wheel (PyPI SHA-256 from the JSON API); `R1` is a build of the freeze anchor `3ec9ea4`, also labelled `0.5.2`. The interval includes PR #94 (tile repair), PR #96 (hardening) and PR #97 (reader upgrade), among other commits.

**Backend and upgrade comparisons.**

| Arm | Definition |
| :--- | :--- |
| `A0` | ras-commander **0.106.1**, pure `h5py` (last pre-engine release; the S1 baseline), own virtual environment |
| `A1` | The common adapter (`ras-commander 0.125.1`) paired with the pinned `R1` engine build (`3ec9ea4`, identified by commit and wheel SHA-256), `RAS_COMMANDER_FAST_HDF=h5py` |
| `A2` | Same environment and pinned `R1` engine build (`3ec9ea4`), `RAS_COMMANDER_FAST_HDF=auto` |
| `A3` | Same environment and pinned `R1` engine build (`3ec9ea4`), `RAS_COMMANDER_FAST_HDF=native` |

Build each engine wheel per `docs/building.md`: `pip install "maturin>=1.9,<2"; cd python; maturin build --release --locked --features extension-module,exports-all,exports-pmtiles --out ../dist` (Rust >= 1.88), then install it with `pip install --force-reinstall` and record its SHA-256 and reported engine commit.

---

## 4. Experiments

### `BT-01` - Re-run Table 1 methods on the hardened engine (blocks `CM-20`)

**Questions.** (a) What does the December 2026 hardening cost or gain (`H1` vs `H0`)? (b) How does a build of the freeze anchor compare with the published release (`R1` vs `R0`)? (c) What are the upgrade and `h5py`/`auto` ratios on current software (`A0`-`A3`)?
**New artifact to write (does not exist yet): `bench_public.py`** - CLI sketch:

```bash
python -I -B bench_public.py \
  --lock bench_inputs.lock.json --env env.lock.json \
  --arms H0,H1,R0,R1,A0,A1,A2,A3 \
  --methods get_mesh_cell_polygons,calculate_fluvial_pluvial_boundary,get_mesh_max_face_v,get_mesh_max_ws,get_mesh_timeseries,get_mesh_cells_timeseries \
  --models BaldEagleDamBrk.p03,BaldEagleDamBrk.p07,BaldEagleDamBrk.p18,1101001306.p01 \
  --rounds 3 --timeout-s 1800 --out results/bt01
```

Each (arm, method, model, round) runs in a fresh subprocess, rotating arm order per round, recording first-call and up to two repeat-call times, a result hash, the engine commit, wheel SHA-256, `API_VERSION`, adapter version, adapter commit, and the backend that served the call. A time-out is recorded as `timeout` against the **process** cap; it is not a measurement of a repeat call and no speedup multiple is derived from it.
**Output:** `results/bt01/timings.csv` with columns `arm,method,model,round,first_call_ms,repeat1_ms,repeat2_ms,result_sha256,engine_commit,wheel_sha256,api_version,adapter_version,adapter_commit,backend,status,rss_peak_mb,cpu_load_pct,notes`; `results/bt01/summary.csv` (medians, min, max, ratios with the arm definitions of ground rule 7); `results/bt01/SHA256SUMS.txt`.
**Pass/report rule.** Report all measured timings and ratios, including slowdowns, obeying ground rule 3. **Accepted outputs may legitimately differ between `H0` and `H1`:** the improved area arithmetic and exact predicates can change reported areas, ring orientation and collinearity decisions, and which rings are accepted. When `H0` and `H1` hashes differ, do not quote an unqualified hash-identical speedup ratio; instead report the timings and ratio under the `"same call, changed output — hardening"` label, keep both hashes, list every differing case with the field that differs, and explain each difference.
**Estimated effort:** 2.5 person-days plus machine time (S1 used 864 timed processes).

### `BT-02` - Stage-decomposed pure-kernel timing (HDF-E1; blocks `CM-21`)

**Question.** What is the real pure-kernel cost of `build_face_graph`, `classify` (single threshold and a 100-threshold sweep reusing one graph), and `polygonize`, separate from HDF5 I/O, graph construction in Python, and GeoDataFrame wrapping? Until this exists, **no kernel-speedup number is claimed.**
**New artifact: a Rust example `examples/bench_fluvial_kernel.rs`** compiled **without PyO3** by including the pure modules by path, exactly as `tests/fluvial_geometry.rs` already does (`#[path = "../src/python/fluvial_geometry.rs"] mod fluvial_geometry;` plus `src/predicates.rs`; the same pattern for `fluvial.rs` and `fluvial_topology.rs`). Inputs: the CSR arrays and peak-time arrays dumped from a plan HDF by a small helper (Python, `h5py`) or read through the engine's session API.

```bash
cargo build --release --no-default-features --features mesh --example bench_fluvial_kernel
./target/release/examples/bench_fluvial_kernel --input kernel_inputs/p07.bin --reps 30 --thresholds 100 --csv results/bt02/p07_stages.csv
```

**Stages and timers:** `hdf_io_ms`, `csr_build_ms`, `classify_single_ms`, `classify_sweep_total_ms` and `classify_sweep_per_threshold_ms` (graph reused), `polygonize_ms`, and `python_wrap_ms` **timed directly** around the wrapping code. If wrapping cannot be instrumented, report end-to-end minus the measured stages as `unallocated_ms`, not as wrapping time: the stages may lie on different code paths and carry different overheads. **Baseline for the kernel ratio:** the legacy Python BFS + `shapely.ops.unary_union` implementation from ras-commander 0.106.1, timed on the same inputs. Report both single-call and amortized-sweep ratios and say which is meant.
**Output:** `results/bt02/stages.csv`, `results/bt02/SHA256SUMS.txt`. **Effort:** 2 person-days.

### `BT-03` - `ras-oracle/1` native conformance (HDF-E3; blocks `CM-27`)

**Question.** For each routed oracle case, does the native engine serve the call and reproduce the recorded output? Break results down by HEC-RAS writer stamp.

**Scope.** 139 oracle files (HDF only) with canonicalized outputs: 1,088 cases, of which 139 are **detection** cases that the generator reads with `h5py` directly. Detection has no native counterpart in the generator, so those 139 are **excluded from native coverage** (they may be added later with a written native detection counterpart). The native-coverage denominator is 949 cases.

**Procedure.**
1. **Profile-filtered manifest.** `generate_expected.py` iterates every HDF entry in the manifest it is given, so a partial fetch fails on unstaged files. Write `filter_manifest.py` (new) to emit only the entries of the staged profile, and require that every shipped `(fixture_id, case id)` in that scope appears in every regeneration.
2. **One pinned adapter and a control.** The recorded generator (ras-commander 0.108.1) accepts only `API_VERSION` 11 and cannot load a `main` build. Use a pinned API-12 adapter and also regenerate with `h5py` forced under the same adapter, so that adapter drift is separated from engine differences.
3. **Per-read backend telemetry.** Write `run_oracles.py` (new) that instruments every result-bearing read inside each case (via `trace_reads` plus a receipt hook for native paths `trace_reads` does not cover, and accounting for adapter batch/composite calls that can mix native and `h5py` values within one method call). Every result-bearing read must emit a backend receipt (`native` or `h5py`). A case is counted as fully native only when **every** result-bearing read in that case carries a `native` receipt (`native_reads > 0`, `h5py_reads == 0`, `unreceipted_reads == 0`) and agrees with the forced-`h5py` control (`native_match`; otherwise `mismatch`); a case where some result-bearing reads ran natively and others fell back to `h5py` is classified as `mixed_backend`, never `native_match`; in the `auto` arm, a case with zero native read receipts, positive `h5py` read receipts, and zero unreceipted reads is classified as `fallback_match` **only when** its digest agrees with the forced-`h5py` control (and `mismatch` if it differs); any remaining case with zero result-bearing native receipts or unreceipted reads is `unexercised`.

```bash
python -I -B filter_manifest.py --manifest .corpus/manifest.json --profile smoke --out .corpus/manifest.smoke.json
RAS_COMMANDER_FAST_HDF=h5py   python -B run_oracles.py --manifest .corpus/manifest.smoke.json --stage .corpus --out regen_h5py
RAS_COMMANDER_FAST_HDF=native python -B run_oracles.py --manifest .corpus/manifest.smoke.json --stage .corpus --out regen_native
RAS_COMMANDER_FAST_HDF=auto   python -B run_oracles.py --manifest .corpus/manifest.smoke.json --stage .corpus --out regen_auto
python -I -B compare_oracles.py --shipped .corpus/expected --h5py regen_h5py --native regen_native --auto regen_auto --out results/bt03/conformance.csv
```

**New artifact: `compare_oracles.py`** - one row per case recording **separate per-arm verdicts, per-arm read-receipt counts, and per-arm agreement flags** (so a case where `native` refuses and `auto` falls back attributes every count and comparison unambiguously to the owning arm):
- `native` arm columns: `native_arm_verdict`, `native_arm_native_reads`, `native_arm_h5py_reads`, `native_arm_unreceipted_reads`, `native_arm_agrees_forced_h5py`, `native_arm_agrees_shipped_oracle`
- `auto` arm columns: `auto_arm_verdict`, `auto_arm_native_reads`, `auto_arm_h5py_reads`, `auto_arm_unreceipted_reads`, `auto_arm_agrees_forced_h5py`, `auto_arm_agrees_shipped_oracle`
- control column: `forced_h5py_agrees_shipped_oracle`

| Per-arm verdict (`<arm>_verdict`) | Meaning (evaluated strictly on `<arm>`'s own counts and agreement flags) |
| :--- | :--- |
| `native_match` | `<arm>_native_reads > 0`, `<arm>_h5py_reads == 0`, `<arm>_unreceipted_reads == 0`, and `<arm>_agrees_forced_h5py = true` (`<arm>_agrees_shipped_oracle` reported in its own column) |
| `mixed_backend` | Both `<arm>_native_reads > 0` and `<arm>_h5py_reads > 0` occurred in the same call (e.g., partial fallback inside a composite batch read); never counted as fully native coverage |
| `fallback_match` | `auto` arm only: `auto_arm_h5py_reads > 0`, `auto_arm_native_reads == 0`, `auto_arm_unreceipted_reads == 0`, and `auto_arm_agrees_forced_h5py = true`; not native coverage |
| `unexercised` | Zero result-bearing native receipts recorded in that arm (when not `fallback_match`) or `<arm>_unreceipted_reads > 0`; never counted as native coverage |
| `native_refusal` | `native` arm raised a typed refusal; never counted as a match |
| `mismatch` | Any differing digest against the forced-`h5py` control (`<arm>_agrees_forced_h5py = false`); each one is a finding |
| `error_match` / `error_mismatch` | For cases with an error: compare exception type and message explicitly against forced-`h5py` (and separately against shipped); two different errors are not a match |
| `missing` | A shipped case absent from that arm's regeneration |

The 17 recorded errors are generic exception strings, not typed refusals. Report `native_arm_verdict` counts, `auto_arm_verdict` counts, per-arm `agrees_forced_h5py`, per-arm `agrees_shipped_oracle`, and `forced_h5py_agrees_shipped_oracle` separately, broken down per writer stamp.
**CI hook (second step).** Add a job to `ras-commander-fast-hdf` CI that fetches `core` (cache keyed on the tag) and runs the comparison; start with `smoke` (about 35 MB extracted).
**Effort:** 3 person-days.

### `BT-04` - MVT quantization-repair ablation (HDF-E4; blocks `CM-16`)

**Question.** Regenerate the "430 of 3,116,007 features" figure with a pinned command, and measure the repair's cost.
**Procedure.** Use a build of the freeze anchor (the published 0.5.2 wheel lacks the repair). For each of the 46 geometry fixtures, and for the named geometries in the changelog record (selected 2D areas, not whole projects), export PMTiles zoom 6-16 with the repair **on** and **off** (the engine states the repair-off output is byte-identical to `freestiler`'s `generate_pmtiles`), then (i) decode every polygon feature and count self-intersections and inter-ring crossings or touches using an independent checker (Shapely `is_valid` after decoding, **and** the exact integer predicate of `tile_repair.rs`; report both), (ii) record tile and feature counts and how many features collapsed to a one-pixel square, (iii) the maximum Hausdorff distance in tile pixels and total area change, without assuming any bound, (iv) wall time overhead (%).
**Output:** `results/bt04/violations.csv` (`fixture,zoom,tiles,features,violations_off,violations_on,max_hausdorff_px,area_delta_px2,time_off_ms,time_on_ms`), `SHA256SUMS.txt`. **Provenance:** this experiment exercises extension kernels first authored as MIT-licensed code by contributor Mallory Rodrigue (`@MalRodrigue`, `ras-commander` PR #549, moved via PR #627; `CLAIM_MAP.md` §10). **Effort:** 1 person-day.

### `BT-05` - Arrow-layer consumption vs `GeoDataFrame`

**Question.** How much faster is `arrow_layer(...)` consumed by PyArrow / DuckDB / Polars than building a `GeoDataFrame` for the same layer (`mesh_cells`, `mesh_faces`, `mesh_cell_points`), per model size?
**Procedure.** Fresh process; time `pyarrow.table(layer)`, `duckdb` scan, `polars.from_arrow`, and the ras-commander `GeoDataFrame` path; hash the row identity and WKB bytes to prove the same content; record peak RSS. **Output:** `results/bt05/arrow_vs_gdf.csv`. **Effort:** 0.5 person-day. Until measured, the manuscript's "zero-copy" wording stays scoped to the stream hand-off.

### `BT-06` - Independent-reference regeneration of the oracles

**What is known.** Direct detection reads used `h5py`. The historical backend of the routed cases is **unknown**: the generator sets no backend and records versions only; the pinned adapter (ras-commander 0.108.1) defaults to `auto` and accepts API 11, which the installed engine 0.2.1 advertises. This cannot be recovered from the archive.
**Question.** Does a forced-`h5py` regeneration reproduce the shipped digests?
**Procedure.** With the recorded generator versions and `RAS_COMMANDER_FAST_HDF=h5py`, regenerate **all 139** oracle files (fetch all four profiles, or filter the manifest per profile and cover every profile), capture a **per-case backend receipt** showing `h5py`, and archive the case-by-case comparison with the shipped `oracle.json`. Only this supports an independent-reference claim, and only for the regenerated outputs. Matching a smoke subset would show numerical agreement on that subset and nothing about the historical mode. Any differing case is reported in a corpus provenance note.
**Output:** `results/bt06/oracle_h5py_receipts.csv`, `results/bt06/comparison.csv`, `SHA256SUMS.txt`. **Effort:** 1 person-day.

### `BT-07` - Linux scaling, cold cache, memory budget (HDF-E2; Section 7.6)

**Matrix.** Linux x86_64 and Windows x86_64; threads {1, 2, 4, 8, 16} where available; `DecodeBudget` {512 MiB, 2 GiB, 4 GiB} via `RAS_FAST_HDF_DECODE_BUDGET_BYTES` (and `RAS_FAST_HDF_DECODE_BUDGET_WAIT_MS`); warm vs cold cache (Linux: `sync; echo 3 > /proc/sys/vm/drop_caches` as root between processes; Windows: a documented standby-list flush tool); record peak RSS (`VmHWM` from `/proc/self/status`, or the Windows peak working set). Inputs: the large public models of §2.2 plus the `extended` profile. Also run the reader-level probe (`scripts/PERF_PROBE.md`) as an independent cross-check:

```bash
cargo build --release --features hdf --example perf_probe
python -I scripts/perf_probe_h5py.py --out perf-results --exe target/release/examples/perf_probe --files <public plan hdf files> --reps 7
python -I scripts/perf_probe_report.py --inputs perf-results --out perf-results
```

**Output:** `results/bt07/scaling.csv` (`os,arm,model,method,threads,budget_bytes,cache,round,time_ms,rss_peak_mb,status`), `SHA256SUMS.txt`. The probe's own "Interpretation limits" (fresh sessions are not cold OS-cache tests, etc.) must be quoted with the results. **Effort:** 2 person-days.

### `BT-08` - Release and archival gate (not a timing)

Before the manuscript cites a *released* hardened engine: publish `0.5.3` (or later) containing `HDF-T1`/`HDF-T2`; mint a Zenodo software DOI for that tag and pair it with the corpus data DOI `10.5281/zenodo.23641995`; update `references.bib` (new `[F]` entry) and `CLAIM_MAP.md` §7 pins.

---

## 5. Verification-only runs that cost almost nothing (do these first)

Three working directories: `<ENGINE>` (engine checkout), `<CORPUS>` (corpus checkout at `v1.0.1`), `<PAPER>` (this manuscript package). `<DEST>` is an empty download directory.

```bash
# from any parent directory: obtain the two checkouts
git clone https://github.com/gpt-cmdr/ras-commander-fast-hdf.git <ENGINE>
git -C <ENGINE> checkout 3ec9ea42752c5d8ee57e211621318532622bc41f
git clone --depth 1 --branch v1.0.1 https://github.com/gpt-cmdr/ras-hdf-test-corpus.git <CORPUS>

# run in <ENGINE>: two documented test gates
cargo test --locked --no-default-features --features catalog,hdf,mesh,results --no-fail-fast   # expect 414 passed, 0 failed, 46 ignored
cargo test --locked --features python,arrow --no-fail-fast                                     # expect 529 passed, 0 failed, 49 ignored

# run in <CORPUS>
python -I -B scripts/fetch_corpus.py --tag v1.0.1 --profile smoke --dest <DEST> --expected     # 23 files verified

# run in <PAPER>
python -I -B data/supporting/exhaustive_intersects_check.py 5                                  # 0 mismatches (Python port)
```

The expected totals are for rustc and cargo 1.99.1, target `x86_64-pc-windows-gnu`, Python 3.14.3 for the `python` feature (its directory on the library path), debug profile; see `data/supporting/cargo_test_summary.txt`.

---

## 6. Cold-cache protocol (used only where stated)

Linux: run each cold measurement as `sync; echo 3 | sudo tee /proc/sys/vm/drop_caches; python -I -B one_case.py ...`. Windows: use a documented standby-list clearing utility run before each process, and state the tool and version. Any result obtained without such a step is `warm` (the S1 harness was warm).

---

## 7. Order of work and what each result may change in the manuscript

| Step | Experiments | Effect if it passes | Effect if it fails or is slower |
| :-: | :--- | :--- | :--- |
| 1 | `BT-06`, §5 runs | Supports an independent-reference statement for the regenerated outputs (`CM-27`); the historical backend stays unknown | Report differing cases; add a provenance note to the corpus README and §6.3 |
| 2 | `BT-03` | Replaces "conformance not demonstrated" by a per-writer-version table; wire a `smoke` CI job | Report mismatches as findings; fix or add refusals |
| 3 | `BT-01` | Re-dates Table 1 on the hardened engine; `CM-20` -> `V` | Report the slowdown and its cause; do not present the 2026-10 numbers as current |
| 4 | `BT-02` | Allows a *measured* kernel speedup sentence (single-call and amortized) | Keep §8 item 2 as is |
| 5 | `BT-04`, `BT-05` | `CM-16`, `CM-17` -> `V` | Keep `[R]` / scoped wording |
| 6 | `BT-07`, `BT-08` | Fills the external-validity gap; enables a software-DOI citation | Keep §7.6 as is |

**Total estimated effort:** about 12-13 person-days plus machine time, consistent with the 2-3 person-week drafting estimate in the planning blueprint once the proofs and venue formatting are added.
