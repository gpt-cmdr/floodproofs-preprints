# A Rust port of TauDEM's D-infinity distance down (HAND) matches C++ TauDEM 5.5.0 bit for bit in 216 of 216 comparisons

Housem Daaji, Independent researcher (ORCID [0009-0000-9433-8501](https://orcid.org/0009-0000-9433-8501)). Draft of 11 December 2026, revised 12 December 2026 after screening.

## Abstract

Height Above Nearest Drainage (HAND) is a terrain layer used for fast flood inundation mapping. In TauDEM, HAND is the last step of a chain of tools: `dinfdistdown` with the vertical distance and the average statistic. TauDEM-fast, a Rust engine in a TauDEM fork, had ported every step of that chain except `dinfdistdown`. We ported it and compared the port with C++ TauDEM 5.5.0, built from source, on the same input files. The matrix covered 4 distances, 3 statistics, the edge check on and off, and weights on and off, at 1 and 4 MPI ranks for C++. It ran on three inputs: the TauDEM Logan test DEM, a 6.25-million-cell USGS 3DEP 1 m window in which 51.7% of cells are routed across flats, and the Logan grid with 300 angle cells set to NaN. All 216 comparisons were bit-identical in every valid cell, with identical nodata masks: 0 value differences, 0 bit differences and 0 nodata-mask differences. Of these, 96 can be rerun from public data and the scripts here; the other 120 (72 with weights, 48 with NaN angles) are recorded results whose two input files cannot be regenerated exactly. The test also caught one real divergence in a first version of the port, which treated NaN angles as nodata. A Lean 4 proof shows that, in a model of the one-pass traversal (each cell visited once, after the cells it drains to, with an arbitrary per-cell update), the visiting order cannot change any result; that the port follows this model is argued, not proved. The main limit is scope: one Linux build, projected grids only, grids up to 6.25 million cells, and in-memory mode only.

## Background

HAND gives each cell its height above the stream cell it drains to (Nobre et al., 2011). It has been computed at continental scale for the conterminous United States and coupled with streamflow forecasts for inundation mapping (Liu et al., 2018). TauDEM computes it with D-infinity flow directions (Tarboton, 1997): `dinfdistdown -m ave v` follows the D-infinity flow paths from each cell down to the stream and averages the vertical drop over the split flow.

## Method

**Reference engine.** C++ TauDEM v5.5.0 (commit `5616ab39`, which contains the double-precision change `a6ba0f5`), built from upstream source with `make release COMPILER=linux` (GCC 11, Open MPI 4.1.2, GDAL 3.4.1) in an Ubuntu 22.04 `linux/amd64` container. The container recipe is `code/Dockerfile.txt`.

**Engine under test.** `taudem-fast dinfdistdown` from the branch `feat/dinfdistdown` at commit `5f29c3b`, built as a static `x86_64-unknown-linux-musl` binary and run in the same container on a 2 vCPU Intel Xeon cloud VM. This branch was later merged into TauDEM-fast as pull request #13 (10 December 2026). The source is in the TauDEM-fast repository and is not copied here.

**Inputs.** For each DEM, the files `fel`, `ang` and `src` came from one one-rank C++ run of PitRemove, AreaD8 (after D8FlowDir), Threshold and DinfFlowDir. `code/run_chain.sh.txt` runs this chain; it also runs StreamNet and AreaDinf, which are not used here. Both engines read those same files, so the comparison isolates `dinfdistdown`.

![Figure 1: test design](figures/fig1-test-design.png)

**Figure 1.** Test design. C++ TauDEM makes the inputs once. Both engines then run `dinfdistdown` on the same files, and an independent comparer checks the nodata mask of every cell and the raw bits of every sample valid in both outputs.

| Input | Grid | Threshold | SHA-256 of the DEM used |
|---|---|---|---|
| Logan: TauDEM-Test-Data `Input/Base/logan.tif` | 985 × 1,660, 30 m, EPSG:26912 | 200 | `d3394b4906d5baa2499969c5c9713ca04d8f8b69ba7beac782add92a198bbb7d` |
| Flat: USGS 3DEP 1 m tile `USGS_1M_14_x65y520_ND_3DEPProcessing_D22`, window xoff 4500, yoff 6500 (Red River Valley, North Dakota; public domain) | 2,500 × 2,500, 1 m, EPSG:26914; 3,229,438 cells (51.7%) routed across flats by D8 | 1000 | `17b18d609e289c324938641fd9e37439d14420ba573e7f0bc6947c7b3dcc454a` |
| NaN: the Logan `ang` grid with 300 cells set to NaN (150 on the stream, 150 off it; random seed 7), same `fel` and `src` | as Logan | 200 | as Logan |

The weight raster for `-wg` was 1 + D-infinity slope, clipped to 0..5 as recorded in the parity report, with a 40 × 40 block of nodata so that weight-nodata contamination is exercised.

**Matrix.** For each DEM: distances `h`, `v`, `p`, `s` × statistics `ave`, `max`, `min` × {edge check, `-nc`} × {no weights, `-wg`}. `-wg` is skipped for `v`, because C++ ignores weights there. That gives 42 combinations. Each was compared with C++ at `mpiexec -n 1` and `-n 4`: 84 comparisons per DEM. The NaN case has no `-wg`: 24 combinations, 48 comparisons. The script is `code/parity_dd.sh.txt`.

**Comparison.** `code/compare.py` was written independently of TauDEM-fast's own `bench/parity.py`. It reads both rasters with GDAL and checks dimensions and data type, the nodata masks, values, and the raw Float32 bits of every cell that is valid in both. Because it compares bits, signed zeros and NaN payloads count as differences. A comparison is `EXACT` only with 0 mask differences, 0 value differences and 0 bit-only differences, and with the same geotransform and CRS (otherwise the status is `EXACT_SAMPLES_GEOREF_DIFF`). The matrix script calls the function `compare_raster()` for each output. The folder mode of `compare.py` (`main()`) was written for an earlier check of the D8 chain and was not used here. Two limits of `compare_raster()` matter for the claim: it compares raw bits only where both rasters are valid, so at cells that are nodata in both it checks that the masks agree but not that the stored nodata values are identical; and it takes nodata from the band's nodata value, not from a GDAL mask band.

**Precision details reproduced from the C++.** Each `distr + p * term` and `sump + p` is evaluated in double and stored as float, while `term` is float arithmetic. The per-row neighbour distances are computed in double and stored as float. The horizontal maximum starts from 0, while every other maximum and every minimum starts from the first receiver. A weight nodata sets the contamination flag but still adds with weight 1. `p` takes `sqrt(h*h + v*v)` in float after the traversal. A cell with no receiver that has a result is nodata even under `-nc`. A NaN angle is data, as in TauDEM's `isNodata`: a NaN stream cell is 0, and a NaN cell off the stream has no receivers.

**Why the visiting order should not matter.** A cell's value depends only on the final values of the cells it drains to. The port uses a single-threaded in-memory traversal from the stream cells upward: it visits each cell once, after all of the cells it drains to, in whatever order its work queue releases them. The Lean proof below shows that, in a model of such a traversal, the order cannot change any result. That the port's queue follows the model is the argument of this paragraph, not part of the proof.

**Lean proof.** `lean/DistDownOrder.lean` (Lean 4.36.0, core library only, no Mathlib) models one pass. Each visited cell `c` gets `step c` applied to the current values of its receivers. Here `step` is an arbitrary function, so the model makes no assumption about the arithmetic: float rounding, nodata contamination, weights and the three statistics are all covered. A visiting order is valid when each cell is visited at most once and after every visited receiver. Two theorems are proved. `process_eq_step`: in any valid order, every visited cell ends with `step` applied to its receivers' final values. `order_independent`: any two valid orders of the same cells, from the same starting values, give exactly the same value in every cell. A small example shows the conditions can be met: two cells that drain only to a stream cell can be visited in either order. The theorems are about this model, not about the Rust source. We checked that the file compiles with Lean 4.36.0, that it contains no `sorry`, and, with `#print axioms`, that both theorems depend only on Lean's standard axioms (`propext`, `Classical.choice`, `Quot.sound`).

![Figure 2: two visiting orders give the same values](figures/fig2-order-illustration.png)

**Figure 2.** What the Lean theorem says, on a five-cell example. Cell `c` splits its flow between `a` and `b`. Whether the queue releases `a` or `b` first, every cell ends with the same HAND value, because each cell is computed only after the cells it drains to. The heights are made up for illustration. The theorem covers any number of cells and any per-cell formula.

## Results

All 216 comparisons are bit-identical in every cell valid in both rasters, with 0 nodata-mask differences, 0 value differences and 0 bit differences. Every row is `EXACT`, so the geotransform and CRS also matched in every comparison. The 96 comparisons without weights on Logan and Flat can be rerun from public data and the scripts in this folder. The 72 weighted comparisons and the 48 NaN comparisons are recorded results: their two input files were made by scripts that were not kept (see What This Does NOT Show).

| Input | Comparisons | Bit-identical | Valid cells per output (edge check / `-nc`) | Table |
|---|---:|---:|---|---|
| Logan | 84 | 84 | 1,414,046 / 1,567,342 (1,411,434 with `-wg` and the edge check) | `data/parity-logan.csv` |
| Flat | 84 | 84 | 5,595,842 / 5,620,491 (5,591,763 with `-wg` and the edge check) | `data/parity-flat.csv` |
| NaN | 48 | 48 | 1,403,185 / 1,567,085 | `data/parity-nan.csv` |
| Total | 216 | 216 | | |

![Figure 3: all 216 comparisons](figures/fig3-all-comparisons.png)

**Figure 3.** Every comparison in the matrix. Each square is one output compared with C++ TauDEM: 0 nodata-mask differences, 0 value differences and 0 bit differences. Grey squares were not run, by design: C++ ignores weights for the vertical distance `v`, and the NaN input was run without weights. Drawn from the three tables in `data/`.

Every combination matched the port at both rank counts, so C++ TauDEM gave the same bits at 1 and 4 MPI ranks for every combination tested.

The NaN case found a real bug. A first version of the port treated NaN angles as nodata. On the NaN input it differed from C++ in 25,835 cells of the `-m ave v -nc` result. After the fix, the NaN case matched in 48 of 48 comparisons (Daaji, 2026).

![Figure 4: the NaN bug before and after the fix](figures/fig4-nan-bug.png)

**Figure 4.** The one real divergence the tests found. The first version of the port read a NaN flow angle as nodata, while TauDEM reads it as data. The 25,835 count comes from the parity report; the fixed count comes from `data/parity-nan.csv`.

On the flat window, HAND (`-m ave v`, edge check) is valid on 5,595,842 cells, with a median of 0.011 m, and 96.7% of these 5,595,842 valid cells lie within 1 m of their drainage (Daaji, 2026); that is 86.6% of all 6,250,000 grid cells.

The tables also record single wall-clock times, including process launch and raster input and output. They were measured on a shared 2 vCPU VM with 4 ranks oversubscribed, so they are not a benchmark and this paper makes no speed claim.

The port passed the repository's own checks (`cargo fmt --check`, `cargo clippy --all-targets --locked -- -D warnings`, and `cargo test --release --locked`) on Rust 1.97.0, as reported in pull request #13.

## What This Does NOT Show

- It does not show that the port is correct for every input. It shows bit-identical output to C++ TauDEM 5.5.0 on three inputs, one build and one platform (Linux x86_64, static musl binary).
- It does not cover geographic (latitude and longitude) grids, DEMs with interior nodata holes, grids above 6.25 million cells, tiled (out-of-core) mode, which the port refuses, or `-slp`, which the port refuses.
- It does not show that C++ TauDEM itself is correct. C++ is the reference, so a bug shared by both would not be found.
- It does not show agreement at more than 4 ranks, or on other operating systems.
- It does not show anything about flood maps. HAND is an input to inundation mapping. This paper checks only that the HAND layer is the same as TauDEM's.
- It does not show that the stored nodata values are identical byte for byte. The comparer checks that the nodata masks agree and compares bits only in cells valid in both rasters.
- The matrix script does not stop on a failed run by itself: it logs the failure and continues. Completeness was checked afterwards instead: each table has every expected row, and every row is `EXACT`. To rerun, use an empty output directory, so that a failed run leaves no file and cannot be compared with an older one.
- It is not a speed benchmark.
- Two input files cannot be regenerated exactly from this folder: the weight raster and the NaN angle grid were made by short scripts that were not kept. The 96 comparisons without weights on Logan and Flat can be rerun from public data and the scripts here. The 72 weighted comparisons and the 48 NaN comparisons need those inputs to be made again.
- The HAND summary for the flat window (median, share within 1 m) comes from the parity report. The output raster is not in this folder.
- The Lean proof does not model C++ TauDEM's MPI partitioning, the D-infinity geometry, or TauDEM's formulas. It proves that, in the model, the visiting order cannot matter for any `step` function. It is not a proof about the Rust source: that the port visits cells as the model does is argued in the Method. That `step` matches TauDEM is shown only by the tests, and that C++ gives the same bits at 1 and 4 ranks is an observation from the tests, not a proof.

## AI assistance

The port, the test scripts, the comparisons, the Lean proof and the draft of this paper were produced by Claude (Anthropic), working as a coding agent under the author's direction. The author chose the scope, approved each step, and reviewed the text. See `AI_DISCLOSURE.md`.

## Data and code

- `data/parity-logan.csv`, `data/parity-flat.csv`, `data/parity-nan.csv`: one row per comparison, with status, valid cells, mask, value and bit differences, maximum absolute difference, and wall times.
- `code/compare.py`: the independent bit comparer.
- `code/parity_dd.sh.txt`: the matrix script (a Bash script, saved as `.txt` for this repository).
- `code/run_chain.sh.txt`: the C++ run that makes `fel`, `ang` and `src` (Bash, saved as `.txt`).
- `lean/DistDownOrder.lean` and `lean/lean-toolchain`: the Lean proof.
- `figures/` and `code/make_figures.py`: the four figures. Figures 3 and 4 are drawn from the tables in `data/`; Figures 1 and 2 are diagrams.
- `code/Dockerfile.txt`: the container with C++ TauDEM 5.5.0 built from source (a Dockerfile, saved as `.txt`). It also installs TauDEM-fast v0.1.2, which does not contain `dinfdistdown`; build the port from the TauDEM-fast repository and pass its path as `RS`.
- TauDEM and TauDEM-fast are GPL-3.0 projects. Their code is not included here.

## References

See `references.bib`.

- Daaji, H. (2026). DinfDistDown (HAND) parity. TauDEM-fast repository, `bench/results/dinfdistdown-hand-2026-12.md`. https://github.com/gpt-cmdr/TauDEM-fast/blob/main/bench/results/dinfdistdown-hand-2026-12.md
- Liu, Y. Y., Maidment, D. R., Tarboton, D. G., Zheng, X., and Wang, S. (2018). A CyberGIS integration and computation framework for high-resolution continental-scale flood inundation mapping. JAWRA Journal of the American Water Resources Association, 54(4), 770–784. https://doi.org/10.1111/1752-1688.12660
- Nobre, A. D., Cuartas, L. A., Hodnett, M., Rennó, C. D., Rodrigues, G., Silveira, A., Waterloo, M., and Saleska, S. (2011). Height Above the Nearest Drainage – a hydrologically relevant new terrain model. Journal of Hydrology, 404(1–2), 13–29. https://doi.org/10.1016/j.jhydrol.2011.03.051
- Tarboton, D. G. (1997). A new method for the determination of flow directions and upslope areas in grid digital elevation models. Water Resources Research, 33(2), 309–319. https://doi.org/10.1029/96WR03137
- TauDEM (Terrain Analysis Using Digital Elevation Models). https://github.com/dtarb/TauDEM
- TauDEM-fast. https://github.com/gpt-cmdr/TauDEM-fast ; pull request #13: https://github.com/gpt-cmdr/TauDEM-fast/pull/13
- TauDEM-Test-Data. https://github.com/dtarb/TauDEM-Test-Data
