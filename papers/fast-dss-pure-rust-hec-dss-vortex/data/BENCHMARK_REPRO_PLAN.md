# Reproducible Benchmark Execution Plan (BENCHMARK_REPRO_PLAN.md)

**Target Manuscript:** `manuscript.md` (*Environmental Modelling & Software*)  
**Target Engine Repository:** `https://github.com/gpt-cmdr/ras-commander-fast-dss` (verified `main` baseline commit `8de80827af096a08eade1d0704f9763e62d266f6`, post-PR `#6`; note that published PyPI/crates.io `v0.2.0` is pre-PR `#6` commit `b0615c40`, so benchmarks must build from `8de80827` or post-release `v0.2.1`)  
**Epistemic Rule:** Every quantitative latency, throughput, multi-core scaling, memory (peak RSS), and hydrological mass-error table planned below is marked **planned pre-journal benchmark work (not yet executed)**. Zero numbers from unexecuted runs appear in `manuscript.md`; once executed on clean Linux `x86_64` and Windows `x86_64` hosts, the resulting JSON/CSV/Markdown receipts and `SHA256SUMS.txt` will populate Section 7.2 of `manuscript.md` and `CLAIM_MAP.md`.

---

## 1. Controlled Environment & Hardware Disclosure Protocol ((planned pre-journal gate))

1. **Host Requirements:** Execute the complete matrix on two dedicated, non-virtualized reference workstations (one Linux `x86_64` Ubuntu 24.04 LTS NVMe host; one Windows 11 `x86_64` NTFS NVMe host) with power governor locked to performance mode, background indexing/antivirus exclusions documented, and system CPU load gated via `--max-cpu 10 --max-wait 300`.
2. **Privacy & Hygiene Rule:** Never commit or publish the optional `--diagnostics` file emitted by `benchmarks/bench_public.py` (which contains raw OS CPU free-text strings, local usernames, hostnames, and paths). Record hardware model specifications manually in a sanitized `hardware_manifest.json` checked by `leak_scan.py` (`0` hits).
3. **Isolated Interpreters:** Install each comparator in its own isolated virtual environment (`pydsstools` `3.1.0` ships CPython `3.9`–`3.13` wheels on `win_amd64` and `manylinux_2_28_x86_64`; `hecdss` wraps DSS7 `heclib`; `HEC Monolith` uses `pyjnius` + OpenJDK 17) and pass `--python pydsstools=...` and `--python hecdss=...`.

```bash
# Clean environment bootstrap (Linux x86_64 example; requires Rust >= 1.92 and network access to crates.io)
export BENCH_ROOT="$PWD/fast_dss_bench_workspace"
mkdir -p "$BENCH_ROOT/results" "$BENCH_ROOT/venvs"

git clone https://github.com/gpt-cmdr/ras-commander-fast-dss.git "$BENCH_ROOT/repo"
cd "$BENCH_ROOT/repo"
git checkout 8de80827af096a08eade1d0704f9763e62d266f6

# Build release cp310-abi3 wheel from locked post-PR-#6 commit (not PyPI 0.2.0 @ b0615c40)
python3 -m venv "$BENCH_ROOT/venvs/engine"
"$BENCH_ROOT/venvs/engine/bin/pip" install --upgrade pip "maturin>=1.9,<2" numpy pandas psutil pytest
"$BENCH_ROOT/venvs/engine/bin/maturin" build --release --locked --out "$BENCH_ROOT/dist"
"$BENCH_ROOT/venvs/engine/bin/pip" install "$BENCH_ROOT/dist"/ras_commander_fast_dss-*.whl

# Verify wheel integrity before timing (700 pytest functions across 54 modules, including 11 bench_public tests)
PYTHONDONTWRITEBYTECODE=1 "$BENCH_ROOT/venvs/engine/bin/python" -I -B -m pytest -q tests/python/test_bench_public.py
```

---

## 2. Experiment `DSS-E1` ((planned pre-journal gate)): Core DSS6 & DSS7 Catalog, Read, and 6-Mode Write Matrix

### 2.1 Committed Harness Scope vs. Required (planned pre-journal gate) Extensions
Measure first-run (fresh subprocess, capturing JVM startup for `HEC Monolith`) and warm median (`--reps 5` after 1 warm-up) wall-clock latency, throughput (million values/s), written file byte size, and `math.fsum` digest verification across both **DSS7** and **DSS6** using the committed self-generating harness `benchmarks/bench_public.py` (`1,740` lines):

- `ts_regular`: 100 hourly series × 8,760 values (876,000 values; `float32` & `float64`)
- `ts_irregular`: 100 `IR-MONTH` series × 1,000 values (100,000 values; `float32` & `float64`)
- `pd`: 100 paired-data records × 500 ordinates × 3 curves (150,000 curve values; `float32` & `float64`)
- `grid`: 50 SHG Albers grids × 400 × 400 cells (`zlib`-compressed `float32`, 8,000,000 cells)
- `catalog`: 100 daily irregular series spanning 100,000 generated cataloged records, plus optional cataloging of the **4** committed `PUBLIC_FIXTURES` defined at `benchmarks/bench_public.py:82` (`Muncie.dss`, `sample6.dss`, `castro.dss`, `BaldEagleDamBrk.dss` — of which **2**, `Muncie.dss` and `BaldEagleDamBrk.dss`, are USACE `RasExamples` files)
- `small`: 1,300 hourly series × 48 values (per-call transaction and flush-overhead stress test, explicitly testing the unfavorable small-write regime noted in `README.md:190`)

**Explicit Harness Limitations & (planned pre-journal gate) Extensions Required for** `DSS-E1`:
1. **Peak RSS Capture:** As committed at `8de80827`, `benchmarks/bench_public.py` records wall-clock latency, throughput, file byte size, and value digests only—it **does not record peak RSS**. To report peak memory in `DSS-E1`, either extend the child-worker telemetry in `bench_public.py` (via `resource.getrusage` / Win32 `GetProcessMemoryInfo` / `psutil`) or wrap per-case invocations under an external `/usr/bin/time -v` / Windows Job Object RSS sampler ((planned pre-journal gate)).
2. **External 53-File USACE** `RasExamples` **Corpus (Optional Companion Table)**: Only 2 of the 53 public USACE `RasExamples` DSS files are committed in `fixtures/public/` (alongside 64 other public/synthetic `.dss` fixtures). Benchmarking the full 53-file `RasExamples` corpus requires committing a deterministic download script and SHA-256 manifest fetching the exact USACE HEC-RAS example archive ((planned pre-journal gate)).

### 2.2 Comparators & Exact Commands ((planned pre-journal gate))
Compare `ras-commander-fast-dss` across all 6 write modes (`engine`, `engine_none`, `engine_session`, `engine_session_none`, `engine_batch`, `engine_batch_none`) against `pydsstools` `3.1.0` (DSS6/DSS7 `float32`), `hecdss` (DSS7 `float64`), and Java `HEC Monolith 3.3.27+` (`pyjnius`, configured via `DSS_BENCH_MONOLITH`):

```bash
# Comparator isolated virtual environments
python3 -m venv "$BENCH_ROOT/venvs/pydsstools"
"$BENCH_ROOT/venvs/pydsstools/bin/pip" install "pydsstools==3.1.0"

python3 -m venv "$BENCH_ROOT/venvs/hecdss"
"$BENCH_ROOT/venvs/hecdss/bin/pip" install hecdss

python3 -m venv "$BENCH_ROOT/venvs/monolith"
"$BENCH_ROOT/venvs/monolith/bin/pip" install pyjnius

# Full reproducible DSS-E1 execution of committed bench_public.py (exit code 0 required: 0 mismatches, 0 errors)
export DSS_BENCH_MONOLITH="$BENCH_ROOT/hec_monolith_bundle"
PYTHONDONTWRITEBYTECODE=1 "$BENCH_ROOT/venvs/engine/bin/python" -I -B \
  benchmarks/bench_public.py \
  --tools engine,pydsstools,hecdss,monolith \
  --python "pydsstools=$BENCH_ROOT/venvs/pydsstools/bin/python" \
  --python "hecdss=$BENCH_ROOT/venvs/hecdss/bin/python" \
  --python "monolith=$BENCH_ROOT/venvs/monolith/bin/python" \
  --versions 7,6 \
  --kinds ts_regular,ts_irregular,pd,grid,catalog,small \
  --ops catalog,read,write \
  --widths float32,float64 \
  --write-modes engine,engine_none,engine_session,engine_session_none,engine_batch,engine_batch_none \
  --reps 5 \
  --max-cpu 10 \
  --max-wait 300 \
  --out "$BENCH_ROOT/results/dss_e1_linux_x64"
```

---

## 3. Experiment `DSS-E2` ((planned pre-journal gate)): `dss-vortex` vs. `HEC-Vortex 1.1.0` Multi-Format Grid Import & Warp

### 3.1 Objective & Public Federal Storm Corpus
Because `benchmarks/bench_public.py` covers core DSS6/DSS7 storage only, author and commit a companion privacy-scrubbed harness `benchmarks/bench_vortex_public.py` ((planned pre-journal gate)) benchmarking `ras_commander_fast_dss.gridded` against `HEC-Vortex 1.1.0` headless CLI/batch (`Java 17 + NetCDF-Java + GDAL 3.2.1 + PROJ 7.2.0`; optionally adding `HEC-Vortex 1.1.1` as a secondary reference) and a Python `xarray + rioxarray/rasterio + pydsstools` pipeline across five 100% public federal hydrometeorological storm bundles (archived on Zenodo with SHA-256 manifest prior to submission):

1. **NOAA MRMS MultiSensor QPE (GRIB2 + JPEG2000):** 72 hourly CONUS frames (`3,500 x 7,000` cells, 0.01° WGS84), both full-CONUS and clipped/warped (`near`, `bilinear`, `average`) to SHG 2,000 m and SHG 500 m Albers Equal-Area over a public HUC-8 basin (testing both continental-grid parity and regional speedup regimes).
2. **NCEP Stage IV Multisensor QPE (GRIB1 HRAP):** 72 hourly frames (`1,121 x 881` polar stereographic HRAP cells), warped to SHG 2,000 m (`PER-CUM`, mm).
3. **PRISM AN81d / 2025 Daily Precipitation (BIL / ZIP):** 30 daily CONUS `.zip` packages (`1,405 x 621` cells, NAD83), imported directly from `.zip` without temporary disk extraction and warped to SHG 2,000 m.
4. **NSIDC SNODAS G02158 Snowpack Archive** (`.tar` **of gzipped** `.dat`/`.Hdr`): 14 daily CONUS `SNODAS_YYYYMMDD.tar` archives (6,935 × 3,351 = 23,239,185 cells, products `1034` SWE and `1025` precipitation), comparing in-memory `dss-vortex` import (`snodas_times="header"` and `"vortex"`, warped/clipped below `MAX_WRITE_CELLS = 16,777,216`) vs. `HEC-Vortex 1.1.0` disk-untar import.
5. **NOAA OWP AORC v1.1 Reanalysis (Local Zarr v2 Store):** 168 hourly chunks (`APCP_surface`, `TMP_2maboveground`), evaluating `ras_commander_fast_dss.gridded.import_zarr` (`zstd`/`zlib` pure-Rust chunks) against `xarray 2026.9.0 + zarr-python 3.4.2 + rioxarray` export to NetCDF/GeoTIFF + `HEC-Vortex 1.1.0` (since `HEC-Vortex 1.1.0` reads no Zarr).

### 3.2 Metrics & Planned Invocation ((planned pre-journal gate))
Record: (a) cold single-frame latency (isolating JVM + NetCDF-Java + GDAL/PROJ initialization overhead vs. zero-JVM native startup); (b) full-storm wall-clock time across `threads = 1, 2, 4, 8, 16, None`; (c) peak process RSS (MiB) and temporary disk bytes written (`0` bytes for `dss-vortex` SNODAS/ZIP vs. sidecar `<stem>_untar` extraction in `HEC-Vortex`); and (d) cell-wise maximum absolute/ULP difference and domain-integrated precipitation volume conservation.

```bash
# Planned pre-journal gate: Planned reproducible execution once bench_vortex_public.py and Zenodo storm bundle are committed
PYTHONDONTWRITEBYTECODE=1 "$BENCH_ROOT/venvs/engine/bin/python" -I -B \
  benchmarks/bench_vortex_public.py \
  --storm-bundle "$BENCH_ROOT/public_storms_v1" \
  --vortex-home "$BENCH_ROOT/hec-vortex-1.1.0" \
  --datasets mrms_grib2,stage4_grib1,prism_zip,snodas_tar,aorc_zarr2 \
  --threads 1,2,4,8,16,all \
  --target-grids shg_2000m,shg_500m \
  --reps 5 \
  --max-cpu 10 \
  --out "$BENCH_ROOT/results/dss_e2_vortex_linux_x64"
```

---

## 4. Experiment `DSS-E3` ((planned pre-journal gate)): `Rule::Strict` & `Compat::Engine` Hydrological Mass-Conservation Case Study

### 4.1 Objective & Perturbation Matrix
Quantify the real-world hydrological volume and peak-forcing errors prevented by `dss-vortex`'s default `Rule::Strict` (`temporal.rs`), `Compat::Engine` (`zonal.rs`), and `SnodasTimes::Header` (`snodas.rs`) guards compared against `HEC-Vortex 1.1.0` (and `Rule::Vortex` / `Compat::Vortex` parity modes) over a public USGS WBD HUC-10/HUC-12 subbasin shapefile during a 72-hour Stage IV / MRMS storm event:

1. **Case E3-A (Dropped-Hour** `PER-CUM` **Under-Catch)**: Remove 1 peak-intensity hourly radar frame inside a 6-hour resampling window. Verify `HEC-Vortex 1.1.0` (`Rule::Vortex`) writes a 5-hour sum labeled as a complete 6-hour total (quantifying % basin rainfall volume lost silently), whereas `Rule::Strict` refuses during planning and identifies the missing window.
2. **Case E3-B** (`INST-VAL` `-FLT_MAX / minutes` **Corruption)**: Inject a sensor-outage `-3.4028235e38` cell into an `INST-VAL` temperature/SWE grid resampled to 1-hour periods. Verify `HEC-Vortex 1.1.0` writes `~ -5.67e36` as a non-missing float, whereas `Rule::Strict` preserves the exact missing marker.
3. **Case E3-C** (`-901` / `-902` **& SNODAS** `-9999` **Zonal Contamination)**: Evaluate `grid_to_point` subbasin means across coastal/border HUC-12 polygons overlapping SNODAS `-9999` nodata cells and legacy `-901` DSS cells, compare cell-center mean vs. optional `Statistic::AreaWeightedMean` on small headwater polygons (< 15 km² at 2 km SHG resolution), and report `grid_to_point` and `grid_tools` single-record writer wall times transparently alongside `HEC-Vortex 1.1.0`.

```bash
# Planned pre-journal gate: Planned reproducible execution of DSS-E3 defect-prevention & zonal accuracy table
PYTHONDONTWRITEBYTECODE=1 "$BENCH_ROOT/venvs/engine/bin/python" -I -B \
  benchmarks/bench_vortex_defects_public.py \
  --storm-bundle "$BENCH_ROOT/public_storms_v1" \
  --zones "$BENCH_ROOT/public_storms_v1/wbd_huc12_case_study.shp" \
  --vortex-home "$BENCH_ROOT/hec-vortex-1.1.0" \
  --out "$BENCH_ROOT/results/dss_e3_strict_mass_balance"
```

---

## 5. Experiment `DSS-E4` ((planned pre-journal gate)): Process-Death Crash Recovery & Hostile-Input Memory-Ceiling Tabulation

Tabulate machine-verifiable reliability metrics from the CI fault-injection and `GlobalAlloc` budget suites on Linux `x86_64` and Windows `x86_64`, plus commit a reproducible script for external USACE post-kill checker runs:

1. **Process-Death Transaction & Publication Matrix:** Run `p64_kill.rs` (52 tests, both path-based and `P64_HELD=1` held-handle sessions across `SyncMode::{End, Step, None}`), `publish_kill.rs` (9 tests), and `publish_refuse.rs` (6 tests), and commit sanitized receipts for external USACE `heclib` `zcheckFile` (`hecdss`) and `HEC Monolith 3.3.27` checks (explicitly recording both the pre-reconciliation intermediate counter/unlinked-bin windows of `dss7.md` §6.4 / `dss6.md` §9.3 and post-reconciliation clean states).
2. **Adversarial Resource-Budget Ceiling Table:** Execute the 10 custom `GlobalAlloc` (`Recording` / `Limited` / `Denying`) test binaries in `dss-vortex` and `dss-wasm` and export peak allocated heap bytes vs. configured budget limits across hostile GRIB2, JPEG2000, NetCDF-3/4, GeoTIFF, warp, and `wasm32` inputs.

```bash
# Reproducible execution of existing Rust crash-recovery and GlobalAlloc ceiling suites
cargo test --locked -p ras-commander-fast-dss-core --test p64_kill --test publish_kill --test publish_refuse -- --nocapture
P64_HELD=1 cargo test --locked -p ras-commander-fast-dss-core --test p64_kill -- --nocapture

cargo test --locked -p ras-commander-fast-dss-vortex \
  --test build_graph \
  --test grib_alloc \
  --test grib_jpeg_budget \
  --test import_memory \
  --test nc_alloc \
  --test nc_fuzz \
  --test nc_header_bounds \
  --test raster_alloc \
  --test raster_write_alloc \
  --test warp_resources

cargo test --locked -p ras-commander-fast-dss-wasm --test guard_allocations
cargo check --locked -p ras-commander-fast-dss-wasm --target wasm32-unknown-unknown
```

---

## 6. Pre-Submission Archival & Release Gate Checklist ((planned pre-journal gate) / (pre-journal author gate))

- [ ] (**planned pre-journal gate) Tag & Archive** `v0.2.1` **on Zenodo**: Cut release `v0.2.1` (PyPI wheels/`sdist` and crates.io `-core`/`-vortex`) incorporating PR `#6` (`8de80827`), minting a permanent Zenodo software DOI (`a permanent Zenodo software record`) and a companion Zenodo dataset DOI for `public_storms_v1`, and update `ras-commander` dependency bounds to accept `0.2.x`.
- [ ] **(planned pre-journal gate) Extend Harness & Populate Manuscript Tables:** Add peak-RSS capture (and optional 53-file `RasExamples` download manifest + sanitized parity receipts) and insert verified `DSS-E1`–`DSS-E4` tables and `SHA256SUMS.txt` log digests into `manuscript.md` §7.2 and `CLAIM_MAP.md`.
- [ ] (**planned pre-journal gate) Re-Extract** `domains/calendar_hinnant_l1code` **Against** `8de80827` / `v0.2.1`: Note that the `b0615c40` snapshot already passed Linux Tier A SLSA CI (`verify-domain.yml` run `48863406757`), regeneration CI (`verify-l1code-calendar-hinnant.yml` run `48863406730`), and 0-finding cross-family review (Audit 48); re-run `regen_extract.py` with `i128` external models against post-PR-`#6` `crates/dss-core/src/time.rs` (`8de80827`), re-pass Tier A CI, and update the upstream domain `README.md` status banner before upgrading Section 6 from `HYPOTHESIS`.
- [ ] **(pre-journal author gate) Final QA Sweep & Sole-Author Sign-Off:** Complete Round-2 cross-family audit (`0` Blockers, `0` Majors), re-run `check_claim_map.py`, `verify_citations.py --live`, and `leak_scan.py` (`0` hits), confirm *EMS* Guide for Authors requirements in browser, and obtain human author sign-off prior to formal *Environmental Modelling & Software* journal submission.
