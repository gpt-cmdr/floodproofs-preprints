# CLAIM_MAP — ras-commander-fast-map v0.25.0 manuscript package

Reference snapshot: https://github.com/gpt-cmdr/ras-commander-fast-map, tag `v0.25.0`, commit `1c5763a8ca6442b36f815b37c46b2bd876e6e316` (checked 2026-12-11). File paths below are relative to that commit.

## Evidence classes

| Class | Meaning |
|---|---|
| SOURCE | Read directly from source, manifest or workflow files at the pinned commit |
| REPORTED | Stated in the repository's documentation or changelog. **Not re-run for this working preprint** |
| CI-LOG | Read from the public GitHub Actions log for the pinned commit (run 48860656316) |
| REGISTRY | Read from the public GitHub release, PyPI or crates.io records |
| MATH | Elementary argument given in the manuscript text. Not machine-checked |
| SPEC | Quoted or paraphrased from a published specification or journal policy |

No benchmark, parity comparison or test was executed by the drafting agent. All timing and native-parity claims are REPORTED.

## Claims

| ID | Manuscript lines (`manuscript.md`) | Claim | Class | Evidence | Limit |
|---|---|---|---|---|---|
| C-01 | L57-L57 | v0.25.0 is commit `1c5763a` (PR 75), edition 2024, MSRV 1.99 | SOURCE, REGISTRY | `git rev-parse HEAD`, tag `v0.25.0`, `Cargo.toml` | None |
| C-02 | L57-L57 | Library has `#![forbid(unsafe_code)]`; binary has one `unsafe` block around `std::env::set_var` | SOURCE | `src/lib.rs:33`, `src/main.rs` in `main()` | Does not cover dependencies |
| C-03 | L59-L59 | CI at this commit: `cargo test --all-targets` 536 passed, 0 failed, 20 ignored. `--lib --features gpu` 303 passed, 8 ignored. Release `thread_budget` 5 passed, 2 ignored. 627 distribution sources verified | CI-LOG | Job `rust` of run 48860656316 (Linux) | The two test sets overlap and must not be summed |
| C-04 | L57-L57, L211-L211 | Wheels `py3-none` for win_amd64 (18,967,925 B) and manylinux_2_28 x86_64 (18,259,476 B), sdist 1,204,707 B. PyPI at 0.25.0. crates.io max 0.23.0 (Git dependency `terrio`) | REGISTRY, SOURCE | PyPI JSON, release assets, crates.io API, `Cargo.toml` | CHANGELOG says 24.77 MiB for the Windows wheel, which does not match the published 18.09 MiB |
| C-05 | L57-L57, L184-L184, L213-L213 | Engine license expression `MIT AND BSD-3-Clause AND BSD-2-Clause AND BSL-1.0` (separate from submission folder `CC-BY-4.0` / `MIT`); `THIRD_PARTY_NOTICES.md` credits `RAS2FIM-2D` (UT Austin, `BSD-3-Clause`), SciPy `v1.18.1` interpolation/Delaunay (`BSD-3-Clause`), `terrio` `0.10.0` (`MIT`), `clipper2-rust` `1.2.0` (`BSL-1.0`), and `solidmesh-clipper` / Clipper `6.2.1` (`BSD-2-Clause`, `BSL-1.0`) | SOURCE, REGISTRY | `Cargo.toml`, `THIRD_PARTY_NOTICES.md`, PyPI metadata | README license section lists only `MIT AND BSD-3-Clause` |
| C-06 | L41-L41 | Plain sloping: facepoint least-squares fit, clipped and renormalized polygon weights, clamped bilinear square-cell branch, 1e-5 floor on zero edge cross terms, binary32 offset painting, native tolerance wet test | SOURCE | `src/sloping.rs` (`Regression`, `PolygonStencil::weights`, `square_weights`, `paint_corner_values`, `deliver_pixel`) | Describes the engine's reproduction of native rules |
| C-07 | L109-L109 | 2026-12-10: 15 GeoTIFFs, 6 workloads, 0 mask / 0 bit against HEC-RAS 7.0.1 and v0.23.0 (v0.24.0) | REPORTED | `docs/benchmarks.md` section 1 | One example project, one host |
| C-08 | L5-L5, L19-L19, L113-L113, L122-L122 | Derived maxima end to end: 367.362 / 137.057 / 116.855 / 17.651 s (20.81× vs. 7.0.1, 6.62× vs. v0.24.0); HEC-RAS 7.0.1 `p05` derived-maximum and `p04` 865-time arrival/percent runs launched with `StoreMapPerformanceOptions(memory_policy="warn")` (22.9 GiB preflight estimate vs. 5.2–7.6 GiB commit headroom, 36 GiB free RAM) | REPORTED (ratios recomputed) | `docs/benchmarks.md` 1 (line 44) and 1b, `CHANGELOG.md` 0.25.0 | Different sessions for reference and v0.25.0; project-recorded, no public rerun package yet |
| C-09 | L19-L19, L101-L101, L113-L113 | v0.25.0 end to end has two timed runs, 19.369 and 15.933 s, after one warm-up | REPORTED | `docs/benchmarks.md` 1b | n = 2. Ratio range 18.97× to 23.06× against the reference median |
| C-10 | L19-L19, L124-L124, L132-L132 | Engine-only derived maxima: 58.080 (v0.24.0 CPU), 9.413 (v0.25.0 CPU), 6.477 s (GPU). 6.17×, 8.97×, 1.45× | REPORTED (ratios recomputed) | `docs/benchmarks.md` 1b | n = 3. Not a comparison with HEC-RAS |
| C-11 | L132-L132 | 33.0 ms GPU compute, 224 MiB VRAM, 55 dispatches | REPORTED | `docs/benchmarks.md` 1b | One device |
| C-12 | L124-L124 | Whole simulation: `p05` 2.870 to 1.428 s (2.01×), `p04` 5.314 to 1.573 s (3.38×) | REPORTED | `docs/benchmarks.md` 1b | Engine-only |
| C-13 | L109-L109 | v0.25.0: 0 mask / 0 bit over 8.10 M valid pixels, against v0.24.0 and CPU | REPORTED | `CHANGELOG.md` 0.25.0, `docs/benchmarks.md` 1b | Product-pixel counts in the three GPU rows sum to 8,099,953. Link to HEC-RAS is through v0.24.0 |
| C-14 | L136-L136 | v0.11.0 on Spring River, a 100 ft Bald Eagle case and Davis: 1.39× to 2.90× | REPORTED | `docs/benchmarks.md` 2, `docs/performance-comparison-rerun.md` | Other version, hosts, writer |
| C-15 | L136-L136 | One further model (Spring Creek): native HEC-RAS exports differed at 19 depth and water-surface pixels between two runs (maximum water-surface difference `3.05e-5 ft` [1 ULP]; depth differed by more ULPs after terrain subtraction); cause unresolved and intrinsic nondeterminism not established | REPORTED | `docs/benchmarks.md` 2, `docs/performance-comparison-rerun.md` | Single observation, not publicly reproducible |
| C-16 | L19-L19, L140-L140 | FMA contraction gave 1–3 ULP on 259,660 wet pixels, 0 mask. With fixes, 0 bit over 2,905,044 wet pixel values | REPORTED | `docs/benchmarks.md` 1b | Vulkan on one device |
| C-17 | L19-L19, L79-L79 | `no_fma_mul` XORs the product bits with a runtime-zero uniform | SOURCE | `src/gpu.rs` near line 1967 | Practical barrier, no specification guarantee |
| C-18 | L19-L19, L81-L81 | `sqrt_f32_exact`: hardware guess corrected with 64-bit integer midpoint comparisons | SOURCE | `src/gpu.rs` near line 2025 | "Provably" appears in a comment; no proof is published |
| C-19 | L19-L19, L83-L83, L142-L142 | 96-bit integer Froude. Synthetic 1,000,000-element array: 200,000 `NaN` slots (20%) and 800 distinct (d, v) wet pairs tiled 1,000×. Plain binary32 differed on 257,000 elements (257/800 = 32.1% of distinct wet pairs); the integer routine on none | SOURCE, REPORTED | `src/gpu.rs` `froude_ds`; `examples/accel_benchmark.rs` lines 356–449; `docs/benchmarks.md` 4 | Periodic synthetic input, one GPU. No shader-cost claim: the harness discards the plain-binary32 telemetry, so the "+8%" in `docs/benchmarks.md` 4 is not repeated |
| C-20 | L69-L69 | WGSL permits reassociation and fusion, rounding up or down, subnormal flushing, finite-math assumption | SPEC | https://www.w3.org/TR/WGSL/ section 15.7 | Specification text may change between drafts |
| C-21 | L195-L195 | GPU tests return early (and pass) when no adapter is available | SOURCE | `src/gpu.rs` `gpu_sloping_derived_max_matches_cpu_bit_for_bit` | The CI log does not show whether an adapter was present. CI does not run GPU integration tests |
| C-22 | L19-L19, L152-L152 | Author's unverified observation on one non-public HEC-RAS 6.6 rain-on-grid model: 9 stored maps, 4,690 wet pixels, stored water surface matched engine plane-fit arithmetic bit for bit, delivered excursions up to `49.75 ft` above same-minute inputs | REPORTED | `README.md:564`, "Bounded corner fits" | Author's unverified observation; model and stored RAS Mapper 6.6 maps are not identified or public |
| C-23 | L19-L19, L150-L150 | Publicly reproducible vertex-ring unit tests (`cargo test --locked --lib sloping::bounded_corner_tests`): `first_wetting` (6 faces, 6 cells) fits `2060.02587890625 ft` (`+46.00 ft` above inputs `1994.4138`–`2014.0273 ft`); `summary_max` (5 faces, 5 cells) fits `1486.1566162109375 ft` (`266.10 ft` below inputs `1752.2614`–`1759.6791 ft`) | SOURCE | `src/sloping.rs:3153-3357` (`bounded_corner_tests`), `tests/bounded_corners.rs`, `README.md` | Reproduces the engine's reimplemented plane-fit arithmetic (not RAS Mapper output); `-266.10 ft` is a corner fit, not a documented delivered pixel |
| C-24 | L156-L156 | Illustration (ε > 0, δ > 0): three points, value h − δ/ε at the vertex | MATH | Manuscript 6.2 | Constructed, not model data |
| C-25 | L162-L162 | Excursion ≤ (L − 1)/2 × input range | MATH, SOURCE | Manuscript 6.3; `README.md` states the same bound | Exact arithmetic, nonsingular fit |
| C-26 | L168-L168, L170-L170 | Bounded variant: clamp rule, report fields, `native_parity_qualified: false`, listed refusals | SOURCE, REPORTED | `README.md` "Bounded corner fits", `CHANGELOG.md` 0.22.0 | Refusal list as of the documentation |
| C-27 | L170-L170 | Default output unchanged when the option is absent | SOURCE, REPORTED | `tests/bounded_corners.rs` (golden hashes); `CHANGELOG.md` 0.22.0 (11 native gates, 0 mask / 0 bit) | Covered fixtures only |
| C-28 | L47-L47 | Derived product formulas and per-time maximum; CPU Froude takes the square root and quotient in binary64 | REPORTED, SOURCE | `README.md` "Velocity"; `src/velocity.rs` | None |
| C-29 | L194-L194 | Measured GPU is one Quadro P2200 under Vulkan | REPORTED | `docs/benchmarks.md` 1b and 5 | CHANGELOG states parity "across Vulkan/DX12/Metal"; no DX12 or Metal measurement was found |
| C-30 | L5-L5 | Public repository created 2026-10-26; JOSS asks for more than six months of public history | REGISTRY, SPEC | GitHub repository metadata; https://joss.readthedocs.io/en/latest/submitting.html | Editors decide eligibility |
| C-31 | L184-L186, L213-L213 | Some native rules came from interoperability studies and black-box comparison; some are noted as source-verified | REPORTED | `CHANGELOG.md`, `feature_dev_notes/effective_terrain_modifications/` | Provenance per rule not yet tabulated; repository notes not reconciled; license review not done (T13) |
| C-32 | L134-L134 | v0.24.0 synthetic reduction kernel: GPU 0.397 s vs. warm CPU 0.078 s | REPORTED | `docs/benchmarks.md` 4 | Synthetic, older version |
| C-33 | L63-L63 | CSR cell-grouped SoA weights, `pulp` dispatch, cached velocity geometry | SOURCE, REPORTED | `src/sloping.rs`, `src/velocity.rs`, `src/simd.rs`, `CHANGELOG.md` 0.25.0 | None |
| C-34 | L67-L67 | GPU opt-in per request, default `cpu`, one-time upload, 8-step batches | SOURCE, REPORTED | `src/gpu.rs`, `CHANGELOG.md` 0.25.0 | `auto` mode may choose GPU when requested |
| C-35 | L91-L91 | `p05`: 26,265 cells, 433 times. `p04`: 15,503 cells plus storage, 865 times | REPORTED | `docs/benchmarks.md` 1 | None |
| C-36 | L95-L95 | Host: i9-11900KF, 4 CPUs, Quadro P2200 5 GB, Windows x64 | REPORTED | `docs/benchmarks.md` 1 and 1b | None |
| C-37 | L19-L19, L101-L101 | All timing and parity figures are project-recorded from repository documentation; no standalone public rerun package exists yet | — | Drafting record | Close with T1 and T6 |
| C-38 | L134-L134 | Single-profile depth and WSE: 6.08× (v0.24.0); not re-measured for v0.25.0 | REPORTED | `README.md` benchmark table | None |
| C-39 | L182-L182 | Method registry records native-parity qualification | REPORTED | `ras2fim-batch method`; `docs/method-contract.md`; `README.md` | Command not executed here |

## Coverage

All 39 claim IDs (`C-01` through `C-39`) are tagged in `manuscript.md`, and the second column above binds each row forward to the exact lines of `manuscript.md`. The manuscript contains no Lean proofs; its "What Lean Does NOT Prove" subsection states that boundary explicitly.

## Citation verification (2026-12-11)

| Method | Keys |
|---|---|
| DOI metadata matched at Crossref | teng2017floodreview, bates2010inertial, goldberg1991, monniaux2008, demmel2015reproducible, ieee754_2019, meyer2002barycentric, floater2015barycentric, jung2018rustbelt, smith2018joss |
| DOI metadata matched at DataCite | gdal |
| URL returned HTTP 200 | wgsl, hecras2d, hecrasmapper, hecrasdownloads, fastmap025, rascommander, wgpu, pulp, rayon |

All 20 entries in `references.bib` are cited in `manuscript.md` (`0` unused, `0` `[FAIL]` under `verify_citations.py --live`). Crossref returns no publication year or author field for the IEEE 754 record; the year and standard number are from the standard's designation. HTTP 200 confirms reachability, not every bibliographic field.
