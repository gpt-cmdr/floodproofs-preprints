# Bit-exact first, then fast: open-source rasterization of 2D flood-model results on CPU and portable GPU, and what reproduction revealed about sloping water-surface interpolation

**William M. Katzenmeyer, P.E., C.F.M.** · CLB Engineering Corporation ([https://clbengineering.com/llm-forward](https://clbengineering.com/llm-forward)) · ORCID: [0009-0009-3288-8204](https://orcid.org/0009-0009-3288-8204)

> **FloodProofs Working Preprint (2026-12-12):** Approved by the author for submission to FloodProofs on 2026-12-12 (undergoing screening) with sole-author sign-off by William M. Katzenmeyer, P.E., C.F.M. following internal two-round cross-family AI-model verification (Audit 68 R2); a posting date will be added only upon panel decision and publication. Planned journal venue: *Environmental Modelling & Software* (research paper); any separate software paper for the *Journal of Open Source Software* [@smith2018joss] is outside this working preprint and is not eligible before late April 2027, after six months of public repository history from 2026-10-26 [C-30]. All timing and parity values reported here are project-recorded from the repository's published benchmark documentation at tag `v0.25.0` (`1c5763a`), and no standalone public rerun package exists yet; open pre-journal gates—including a standalone public reproduction bundle (`T1`), same-session interleaved `n >= 5` reruns (`T2`), a public multi-model `corner_fit_bound` overshoot census (`T3`), upstream vendor notification, and a per-rule provenance and `.NET` interoperability license review (`T13`)—are stated explicitly in the text and in `data/BENCHMARK_REPRO_PLAN.md`. Bracketed identifiers such as [C-08] point to rows in `CLAIM_MAP.md`.

The professional designations identify the author. Nothing in this paper is a sealed engineering work product.

## Highlights

- Open Rust engine matches HEC-RAS maps bit for bit on the named example workloads
- 433-step maps: 367 s native, 17.7 s CPU (one example, separate runs, n = 2)
- A shader barrier and integer rounding removed all observed GPU bit differences
- Reimplemented corner plane fit can leave its input range in public unit tests
- An opt-in bounded fit clamps overshoot and leaves the native default unchanged

## Abstract

Two-dimensional flood solvers compute on unstructured meshes, but their users consume rasters. For multi-timestep hazard products, producing those rasters can take much longer than a user expects of a post-processing step. We describe `ras-commander-fast-map`, an open-source Rust engine that maps computed HEC-RAS results to terrain resolution. It is evaluated against stored maps written by the vendor's RAS Mapper, with a strict acceptance rule: no difference in the valid/nodata mask and no difference in any binary32 value. All timing and parity figures reported here are project-recorded from repository documentation, and no standalone public rerun package exists yet [C-37]. On a public example model (`BaldEagleCrkMulti2D`, 433 output times), the maximum of depth times velocity, depth times velocity squared, and Froude number took a median 367.4 s end to end in HEC-RAS 7.0.1 and 17.7 s with engine version 0.25.0 on the same workstation (20.8×; separate sessions, two timed runs for the new version) [C-08, C-09]. A portable GPU path reduced the engine-only time from 9.4 s on CPU to 6.5 s [C-10]. Reaching bit equality on the GPU required preventing floating-point contraction and computing square roots and Froude numbers with integer-refined rounding [C-16, C-17, C-18, C-19]. In the reimplemented least-squares corner plane-fit rule, two committed vertex-ring unit tests (`cargo test --locked --lib sloping::bounded_corner_tests`) publicly demonstrate corner fits `46.00 ft` above and `266.10 ft` below their connected inputs [C-23]; separately, the author records an independently unverified observation from one non-public rain-on-grid model in which nine stored RAS Mapper 6.6 maps matched that plane-fit arithmetic bit for bit with delivered values up to `49.75 ft` above every same-minute input [C-22]. We explain the mechanism, state an elementary bound, and describe an opt-in clamped variant. Parity evidence is limited to the fixtures, software versions, and hardware named here.

**Keywords:** flood inundation mapping; reproducibility; floating-point arithmetic; GPU computing; HEC-RAS; open-source software; Rust

## 1. Introduction

Raster inundation maps are how hydraulic model results reach most users [@teng2017floodreview]. Efficient 2D solution schemes have received sustained attention [@bates2010inertial]; the step that turns a solution on cells and faces into depth, velocity and hazard rasters on a fine terrain grid has received much less. That step is not a neutral resampling. The vendor tool defines how a water surface is reconstructed between cells, where a pixel is wet, how velocity is recovered from face-normal values, and in what order products and maxima are computed [@hecrasmapper; @hecras2d].

A faster replacement therefore has two obligations. It must be faster, and it must be clear about whether it computes the same thing. Approximate agreement can be adequate for many analyses, but it leaves the user to decide which differences are numerical noise and which are defects. We adopt a stricter rule during development: the replacement must reproduce the reference output bit for bit in IEEE 754 binary32 [@ieee754_2019], or the case is not considered qualified. Floating-point programs make this difficult, because compilers, instruction sets and parallel reduction order can each change the last bits of a result [@goldberg1991; @monniaux2008; @demmel2015reproducible].

This paper makes three contributions.

1. An open-source engine that reproduces RAS Mapper stored maps with zero mask and zero bit differences on the named public example workloads, on CPU, with a GPU path matched to the CPU path (Sections 3 and 5).
2. A measured account of which arithmetic details broke portable-GPU bit equality and how each was removed, including where the specification gives no guarantee (Sections 3.3 and 5.3).
3. An analysis of out-of-range corner excursions in the reimplemented least-squares plane-fit rule—publicly reproducible on two vertex-ring unit tests and paired with an author-recorded, independently unverified observation on one non-public HEC-RAS 6.6 model—with an elementary Lebesgue-constant bound and an opt-in bounded alternative that does not change default output (Section 6).

The engine does not solve the hydraulic equations. It maps results that HEC-RAS has already computed.

## 2. Problem and method contract

### 2.1 Plain sloping reconstruction

In the method the engine identifies as `rasmapper-plain-sloping/1`, a value is fitted at each facepoint (mesh vertex) from the face values around it by a least-squares plane. A group with one or two inputs returns an input or their mean. Pixel values inside a cell are then formed from the cell's corner values with generalized barycentric weights computed as products of edge cross terms, with negative weights clipped and the remainder renormalized; this is a form of polygon barycentric interpolation [@meyer2002barycentric; @floater2015barycentric]. Two details affect the last bits: axis-aligned square cells take a bilinear shortcut, with normalized coordinates at or beyond the cell edges moved inward by 10⁻⁵, and an edge cross term that is exactly zero is replaced by 10⁻⁵. Painting is an offset accumulation in binary32 relative to the first corner value. A pixel is delivered as wet when the water surface is at least the native plot tolerance above terrain; no extra depth cutoff is applied [C-06].

These details are properties of the reference behaviour being reproduced, including some that a new design would not choose.

### 2.2 Derived products and maxima

Derived products are formed per output time from the clipping depth `d` and velocity `v` as `d * v`, `(d * v) * v`, and `float32(float64(v) / sqrt_f64(float64(float32(g * d))))`. In the last of these, the CPU takes the product `g * d` in binary32, widens it and `v` to binary64, evaluates the square root and quotient there, and rounds the result to binary32. The maximum of each product is taken pixel by pixel over all times. This differs from multiplying maximum depth by maximum velocity [C-28].

### 2.3 Parity definition

For each delivered raster we count (i) pixels whose valid/nodata status differs and (ii) valid pixels whose binary32 bit patterns differ. A case passes only if both counts are zero. We write this as "0 mask / 0 bit". It is a statement about specific outputs, not a proof about all inputs.

## 3. Software design

### 3.1 Scope, safety and distribution

Version 0.25.0 (commit `1c5763a`) is a Rust 2024 library and a command-line program, `ras2fim-batch`, distributed as Python wheels for Windows x86-64 and Linux x86-64 [C-01, C-04] [@fastmap025]. The wheels contain the executable and no Python extension module. The library crate declares `#![forbid(unsafe_code)]`. The executable's entry point contains one `unsafe` block, which sets an environment variable before any thread starts [C-02]. The attribute does not extend to dependencies, so it should not be read as a whole-program memory-safety proof [@jung2018rustbelt]. The declared license expression is `MIT AND BSD-3-Clause AND BSD-2-Clause AND BSL-1.0` [C-05]. Terrain and vector handling reuse third-party crates and a pinned fork of one of them; GDAL is not linked [@gdal].

At the pinned commit, the public continuous-integration log (Linux) records 536 tests passed and 20 ignored for the default all-targets run, and 303 passed and 8 ignored for the library tests with the GPU feature; the two sets overlap [C-03]. These counts describe what ran, not what the tests cover (see Section 8 for the GPU case).

### 3.2 CPU path: cell-grouped weights and runtime SIMD

Version 0.25.0 stores only owned pixels, grouped by owning cell, with per-corner weights laid out as structures of arrays in a compressed-sparse-row arrangement. Paint kernels load weights contiguously (no gathers) and are dispatched at run time through `pulp` for AVX2, AVX-512F or NEON, with a scalar fallback [@pulp]. The kernels keep multiply and add as separately rounded operations. Static velocity quantities (face rings, 2×2 inverses, donated weights) are computed once per mesh and reused across output times [C-33]. Parallel work runs under a caller-specified Rayon thread budget [@rayon].

### 3.3 GPU path and arithmetic control

The optional GPU backend uses `wgpu`, which targets Vulkan, DirectX 12 and Metal without a CUDA toolkit [@wgpu]. For derived maxima, geometry and weights are uploaded once and compact per-cell scalars are then streamed in batches of eight output times. CPU execution remains the default, and GPU use is requested explicitly [C-34].

Portable shading languages do not promise the arithmetic that bit equality needs. The WGSL specification states that an implementation may reassociate operations and may fuse them when the result is at least as accurate; it allows rounding up or down rather than requiring round-to-nearest; it permits subnormal values to be flushed to zero; and it treats run-time infinities and NaNs under a finite-math assumption [C-20] [@wgsl]. The engine therefore relies on behaviour that must be tested on each target. Three measures are used.

**Contraction barrier.** Each product that feeds an addition is passed through a bitwise exclusive-or with a uniform that is zero at run time:

```wgsl
fn no_fma_mul(a: f32, b: f32) -> f32 {
    return bitcast<f32>(bitcast<u32>(a * b) ^ params.zero_u32);
}
```

Because the shader compiler cannot know the uniform's value, it must materialize the rounded product before the addition [C-17]. This is a practical barrier that works on the tested stack. It is not a language-level guarantee.

**Square root.** WGSL defines `sqrt` accuracy by inheritance from `1.0 / inverseSqrt`. The engine takes the hardware result as a first guess and corrects it by comparing squared midpoints in 64-bit integer arithmetic [C-18].

**Froude number.** The quotient `v / sqrt(g * d)` is corrected with a 96-bit integer midpoint comparison [C-19].

The source comments describe the square-root routine as provably exact. No machine-checked or published proof accompanies it, so we report it as tested, not proven. Multiplication, addition and subtraction still depend on the device rounding as a CPU does.

## 4. Evaluation design

### 4.1 Fixtures

The reference model is the HEC-RAS example project `BaldEagleCrkMulti2D` with 20 ft terrain, computed fresh in HEC-RAS 7.0.1 [@hecrasdownloads]. Plan `p05` is a pure 2D mesh with 26,265 cells and 433 saved output times. Plan `p04` has 15,503 2D cells and one storage area, with 865 output times [C-35]. Workloads that need the second plan, and the whole-simulation runs, use a single-source effective terrain registered in HEC-RAS so that all runners map the same surface.

### 4.2 Host and clock boundaries

All version 0.25.0 and 0.24.0 comparisons used one Windows x64 workstation with an Intel Core i9-11900KF, four CPUs made available to each runner, and an NVIDIA Quadro P2200 (5 GB, Vulkan) [C-36].

Two clock boundaries appear and are never combined. **End-to-end** wraps one API call: for HEC-RAS, `RasMap.store_all_maps`, including helper-process start, post-processing cache generation and GeoTIFF writing; for the engine, a `RasFim.map_*` call from `ras-commander`, including HDF reading, staging, subprocess start, computation and GeoTIFF writing [@rascommander]. Imports, project initialization and parity checks are excluded. **Engine-only** wraps the `ras2fim-batch` subprocess on pre-staged inputs and excludes HDF staging and GeoTIFF post-writing.

### 4.3 Repetition

The HEC-RAS, 0.23.0 and 0.24.0 end-to-end values are medians of three warm rounds in alternating order, after one warm-up, recorded on 2026-12-10. The 0.25.0 end-to-end value is the median of two timed runs (19.369 s and 15.933 s) after one warm-up, recorded on 2026-12-11. It was therefore not interleaved with the reference [C-09]. Engine-only 0.25.0 values are medians of three warm rounds. All timings reported here are taken from the project's published benchmark record; they were not independently re-run for this working preprint [C-37].

**Open pre-journal benchmark gate** (`T2` **in** `data/BENCHMARK_REPRO_PLAN.md`): Prior to formal journal submission, HEC-RAS 7.0.1, engine 0.24.0, and engine 0.25.0 (CPU, and GPU where it can be requested) remain to be re-run interleaved in a single session with at least five samples each so Table 1 reports same-session medians with minimum and maximum bounds.

## 5. Results

### 5.1 Parity

In the 2026-12-10 campaign, all 15 GeoTIFFs from six workloads produced by versions 0.23.0 and 0.24.0 matched HEC-RAS 7.0.1 with 0 mask / 0 bit [C-07]. For version 0.25.0, the record reports 0 mask / 0 bit across 8.10 million valid pixels, comparing GPU and CPU results with version 0.24.0 and with each other [C-13]. The link from the 0.25.0 GPU output to HEC-RAS in these engine-only runs is therefore through an intermediate engine version that had been compared with HEC-RAS directly.

### 5.2 Timing

**Table 1.** End-to-end derived maxima, plan `p05`, 433 output times, 968,348 wet pixels [C-08, C-09].

| Runner | Median wall time (s) | Ratio to HEC-RAS 7.0.1 | Samples |
|---|---:|---:|---|
| HEC-RAS 7.0.1 RAS Mapper | 367.362 | 1.00× | 3, alternating |
| Engine 0.23.0, CPU | 137.057 | 2.68× | 3, alternating |
| Engine 0.24.0, CPU | 116.855 | 3.14× | 3, alternating |
| Engine 0.25.0, CPU | 17.651 | 20.81× | 2, later session |

With only two samples, the individual 0.25.0 runs correspond to ratios of 19.0× and 23.1× against the reference median. Until T2 is closed, 20.81× is a comparison across sessions with no useful estimate of dispersion. As recorded in `docs/benchmarks.md:44`, the HEC-RAS 7.0.1 derived-maximum (`p05`) and 865-time arrival/percent (`p04`) reference runs were launched with `StoreMapPerformanceOptions(memory_policy="warn")` because the preflight virtual-memory estimate (22.9 GiB) exceeded Windows commit headroom (5.2 to 7.6 GiB, despite 36 GiB free physical RAM) [C-08].

**Table 2.** Engine-only times, same host, four threads; GPU budget 512 MiB (mebibytes) [C-10, C-12].

| Workload | 0.24.0 CPU (s) | 0.25.0 CPU (s) | 0.25.0 GPU (s) | GPU vs. 0.25.0 CPU |
|---|---:|---:|---:|---:|
| Derived maxima, `p05`, 433 times | 58.080 | 9.413 | 6.477 | 1.45× |
| Arrival, duration, percent, `p05`, 433 times | not reported | 2.870 | 1.428 | 2.01× |
| Arrival, percent, storage, `p04`, 865 times | not reported | 5.314 | 1.573 | 3.38× |

For derived maxima the GPU run is 8.97× faster than the 0.24.0 CPU run, but most of that gain (6.17×) comes from the new CPU layout; the GPU adds 1.45× over the 0.25.0 CPU path [C-10]. Total GPU compute time was 33.0 ms of the 6.48 s wall time, with 224 MiB of video memory and 55 dispatches [C-11]. The remaining time is outside the shader, so faster shading alone cannot shorten this workload much.

Not every workload improved. Single-profile depth and water-surface mapping was not re-measured for 0.25.0; for 0.24.0 it was 6.08× faster than the reference [C-38]. An isolated synthetic reduction kernel was slower on the discrete GPU (0.397 s) than on warm four-thread AVX-512 (0.078 s) in version 0.24.0, because transfer dominated [C-32].

Older matched comparisons with version 0.11.0 on three other fixtures (Spring River, with 761 million grid pixels; a 100 ft Bald Eagle case; and Davis) recorded 1.39× to 2.90× [C-14]. These belong to a different version, hosts and output path and must not be multiplied into the results above. In one further model, native HEC-RAS exports differed at 19 depth and water-surface pixels between two runs, with maximum water-surface difference 3.05e-5 ft (1 ULP, while depth differed by more ULPs after terrain subtraction); the cause is unresolved and intrinsic nondeterminism is not established; this is a single non-publicly-reproducible observation [C-15].

### 5.3 What broke GPU bit equality

Without the barrier, Vulkan compilation contracted `delta + w * diff` and `vx + nx * w` into fused multiply-add. The result was differences of 1 to 3 units in the last place on 259,660 wet pixels, with no mask differences [C-16]. With the barrier and integer-refined square root and Froude routines, the record reports zero bit differences across 2,905,044 wet pixel values of the three derived products [C-16].

A separate synthetic test compares Froude maxima on a 1,000,000-element array [C-19]. It is not a set of 1,000,000 independent samples: 200,000 elements (20%) are `NaN` nodata, and the other 800,000 repeat 800 distinct (depth, velocity) pairs 1,000 times each. A plain binary32 Froude expression on the GPU differed from the CPU value by one unit in the last place on 257,000 elements, which is 257 of the 800 distinct wet pairs (32.1%). The 96-bit integer routine differed on none. The benchmark discards the GPU telemetry of the plain binary32 session, so we make no claim about the relative shader cost of the two routines.

A mask-only or tolerance-based comparison would have passed the contracted build. Differences of a few units in the last place are unlikely to change a flood decision, but they remove the simplest regression test available: equality.

## 6. Corner-value overshoot in the native sloping rule

### 6.1 Observation

The publicly reproducible result in the repository at `v0.25.0` is that the engine's reimplemented least-squares corner plane-fit rule (`src/sloping.rs:3153-3357`) can leave the range of its connected inputs by a large amount on two recorded vertex neighbourhoods, reproducible via `cargo test --locked --lib sloping::bounded_corner_tests` (and `cargo test --locked --test bounded_corners`) [C-23]. In the first public fixture (`first_wetting`, a six-face, six-cell ring around `(0, 0)` with five wet cells, one dry cell, shallowest wet input depth `0.0012 ft`, and connected face inputs from `1994.4138` to `2014.0273 ft`), the plane fit produces a corner value of `2060.02587890625 ft` (`46.00 ft` above its highest input `2014.02734375 ft`). In the second public fixture (`summary_max`, a five-face, five-cell summary-maximum ring around `(0, 0)` with shallowest wet input depth `0.56 ft` and connected inputs from `1752.2614` to `1759.6791 ft`), the plane fit produces `1486.1566162109375 ft`, which is `266.10 ft` below its lowest input (`1752.2613525390625 ft`); this second figure is a fitted corner value in the reconstruction, and we do not claim that a delivered pixel carries it [C-23].

Separately from those two public unit tests, the repository (`README.md:564`) records the author's unverified observation from one non-public rain-on-grid 2D model: on nine stored maps (4,690 wet pixels) written by RAS Mapper 6.6, the stored water surface matched the engine's plane-fit arithmetic bit for bit, with delivered pixel values up to `49.75 ft` above every same-minute input [C-22]. Because that model and its stored RAS Mapper 6.6 rasters are not identified or distributed in the public repository, bit equality with RAS Mapper 6.6 on that model and the `49.75 ft` figure cannot yet be verified independently, and no census of public models has been run.

### 6.2 Mechanism

A least-squares plane is well determined only when the application points spread in two directions. If they are nearly collinear and the vertex lies off their line, the fitted value is an extrapolation across the poorly determined direction. The following illustration is constructed for this paper and is not model data [C-24].

Let the vertex be at the origin, with three points at (−1, 1), (0, 1 + ε) and (1, 1), where ε > 0, carrying values h, h + δ and h, where δ > 0. The plane through them has value h − δ/ε at the origin. With δ = 0.1 ft and ε = 0.001, a 0.1 ft difference among the inputs produces a corner 100 ft below them. The native rule falls back to the mean only when the determinant is exactly zero, so nearly singular systems are solved as written.

### 6.3 A bound

The fitted value is a weighted sum v = Σ wᵢ zᵢ of the inputs zᵢ, and because a plane fit with an intercept reproduces constants, Σ wᵢ = 1. Let L = Σ |wᵢ|, a Lebesgue-type constant that depends only on geometry. The negative weights then sum in magnitude to (L − 1)/2. Writing v − max z = Σ wᵢ (zᵢ − max z), only negative weights can contribute positively, so v − max z ≤ (L − 1)/2 · (max z − min z). The same argument applies below the minimum. The bound holds in exact arithmetic for a nonsingular fit; it is not a statement about rounded results, and it is not a machine-checked theorem [C-25]. In the illustration above (ε > 0, δ > 0), L = 1 + 2/ε and the lower bound is attained.

Since interior pixel weights are clipped to be non-negative and renormalized, a painted value is, up to rounding, a convex combination of its cell's corners. A large excursion in a painted value therefore originates at a corner fit.

### 6.4 Bounded variant

The opt-in method `rasmapper-plain-sloping-bounded-corners/1` clamps a corner fit with three or more inputs to the interval from the smallest to the largest input, widened by a user tolerance, and replaces a non-finite fit by the mean of its inputs. Every other corner keeps its native value. The report counts clamped corners and the largest removed excursion [C-26].

The variant is deliberately not the default. Without the option, requests produce the same bits as before it was introduced [C-27]. The engine marks the variant as not native-parity qualified, and refuses it for velocity, derived products, maximum reduction, shear stress, boundary requests and the stored tile grid [C-26]. The hazard-map timings in Section 5 are therefore all for native behaviour.

### 6.5 What is not known

We do not know how common the condition is across models, which mesh features predict it, how it behaves in releases other than those compared, or whether it affects decisions in any study. We do not report any confirmation or response from the vendor.

**Open pre-journal gates** (`T3` **and upstream notification in** `data/BENCHMARK_REPRO_PLAN.md`): Prior to formal journal submission, running a `corner_fit_bound` census across at least three public HEC-RAS example models (reporting clamped-corner counts, the distribution of L, excursions in delivered pixels, and any models with zero overshoot) and transmitting the reproduction to the HEC-RAS team with recorded dates remain open.

## 7. Discussion

**Parity is a precondition for interpreting speed.** A mapping tool can be made faster by sampling less terrain, simplifying the water surface or lowering precision. Each may be reasonable if declared. A ratio quoted without an equality gate cannot distinguish better engineering from a different product. The gate also gives refactoring a cheap oracle: the data-layout rewrite behind the CPU gain could be checked against the previous version bit for bit.

**Faithful and safer behaviour need separate identifiers.** Reproducing the reference includes reproducing behaviour that looks wrong. Changing it silently would make comparisons with the reference meaningless; keeping it silently would pass a hazard on. Versioned method identifiers, a report of every clamp and an unchanged default keep both available. The engine exposes a machine-readable method record that distinguishes qualified from unqualified methods [C-39].

**Provenance and upstream credit.** As documented in `THIRD_PARTY_NOTICES.md`, the engine builds on open-source methods and components that account for its composite license: the `Step05` workflow and sample-preparation method originate in `RAS2FIM-2D` (University of Texas at Austin, `BSD-3-Clause`); the horizontal interpolation and Delaunay point-location/walk logic follow SciPy `v1.18.1` (`LinearNDInterpolator` and `_qhull.pyx`, `BSD-3-Clause`); raster I/O, approximate reprojection, and scanline polygon rasterization use `terrio` `0.10.0` (CLB fork of `opengeos/terrio`, adapting GDAL scanline rasterization under `MIT`); and polygon boundary clipping uses `clipper2-rust` `1.2.0` (`BSL-1.0`) and an adapted `solidmesh-clipper` `0.2.0` / Clipper `6.2.1` core (`BSD-2-Clause` and `BSL-1.0`) [C-05]. For the plain-sloping and derived-product mapping rules, the engine is a separate Rust implementation that is not described here as clean-room: repository notes record that some native rules were established from interoperability studies of the vendor's libraries and from black-box comparison with their outputs [C-31]. The notes are not yet consistent enough to support a single statement: one directory note says its rules came from RAS Mapper outputs only, while diagnostic scripts beneath it call methods in the vendor's `RasMapperLib` through .NET, and the change log cites interoperability studies and describes some behaviour as source-verified.

**Open pre-journal provenance and license gate** (`T13` **in** `data/BENCHMARK_REPRO_PLAN.md`): Before formal journal submission, the provenance of each reproduced rule (black-box output comparison, .NET interoperability calls, or other sources) remains to be tabulated per method, the repository notes under `feature_dev_notes/effective_terrain_modifications/` and `CHANGELOG.md` reconciled, and a human review of the applicable license terms—including those covering .NET interoperability—completed. No such per-rule provenance tabulation or legal license review has been completed for this working preprint.

**Generality.** The arithmetic lessons apply to any pipeline that requires CPU and GPU agreement: audit each multiply-add, do not assume `sqrt` or division accuracy, and test on each backend. The specific reconstruction rules apply to the HEC-RAS behaviour described.

## 8. What This Does NOT Show

- It does not show that HEC-RAS, or this engine, computes a physically correct water surface. Parity is agreement with a reference, not validation against observations.
- It does not show bit equality for all models, terrains, options or HEC-RAS releases. Evidence is per fixture and per version.
- It does not show GPU bit equality on DirectX 12, Metal, AMD, Intel or other NVIDIA devices. The measured GPU is one Quadro P2200 under Vulkan [C-29].
- It does not show that the repository's GPU tests ran on a GPU in continuous integration. Those tests return successfully when no adapter is present [C-21].
- It does not give a speed ratio for any other hardware, model, product or clock boundary. No cross-platform or Linux timing is reported.
- It does not establish the frequency or practical consequence of corner overshoot, nor independently verify RAS Mapper 6.6 output or the `49.75 ft` delivered-pixel figure on the non-public rain-on-grid model (public unit tests reproduce only the engine's plane-fit arithmetic on two recorded vertex neighbourhoods).
- It does not contain a formal verification of any part of the engine.
- It is not an engineering certification of any map, a P.E.-sealed product, or an endorsement for regulatory use.

### What Lean Does NOT Prove

This work contains no Lean proofs. No part of the engine, its shaders, its integer-rounding routines or the bound of Section 6.3 has a Lean 4 proof, whether of an exact-arithmetic model, of extracted source or of IEEE 754 behaviour. All parity results are tests of compiled programs on named inputs.

## 9. Conclusions

On the named public example workloads, the project's benchmark records report that `ras-commander-fast-map` reproduced RAS Mapper stored maps with zero mask and zero bit differences, and in version 0.25.0 reduced a 433-time derived-maximum mapping step from a 367 s reference median (launched under `memory_policy="warn"`) to 17.7 s on the same workstation, measured in separate sessions with two timed runs of the new version (pending a public rerun bundle). A portable GPU path matched the CPU bits after floating-point contraction was blocked and square root and quotient rounding were controlled; its contribution beyond the improved CPU path was modest on the discrete GPU tested. Analysis of the reimplemented sloping rule also demonstrated publicly, on two committed vertex-ring unit tests (`+46.00 ft` and `-266.10 ft`), that an unconstrained least-squares corner plane fit can leave the range of its inputs by a large amount, alongside an author-recorded, independently unverified observation of excursions up to `49.75 ft` in stored RAS Mapper 6.6 maps of one non-public model. An opt-in bounded variant is available without changing default results. The next steps are a public reproduction bundle, broader hardware testing, and a multi-model public overshoot census.

## Software and data availability

- **Software:** `ras-commander-fast-map` 0.25.0, [https://github.com/gpt-cmdr/ras-commander-fast-map](https://github.com/gpt-cmdr/ras-commander-fast-map) (tag `v0.25.0`, commit `1c5763a8ca6442b36f815b37c46b2bd876e6e316`); wheels and source distribution on PyPI ([https://pypi.org/project/ras-commander-fast-map/0.25.0/](https://pypi.org/project/ras-commander-fast-map/0.25.0/)). The crates.io listing stops at 0.23.0 because a dependency (`terrio`) is pinned by Git revision [C-04].
- **Language and requirements:** Rust 1.99 or later to build; Windows x86-64 (`18,967,925` bytes) or Linux x86-64 (`18,259,476` bytes) `py3-none` wheels (or `1,204,707`-byte `sdist`); a system graphics driver for optional GPU use.
- **License:** This FloodProofs submission folder carries `CC-BY-4.0` (manuscript text) and `MIT` (submission metadata/code in `metadata.json`). Separately, the external `ras-commander-fast-map` `v0.25.0` software package declares the composite SPDX license `MIT AND BSD-3-Clause AND BSD-2-Clause AND BSL-1.0` (`Cargo.toml`, `THIRD_PARTY_NOTICES.md`) [C-05], with per-rule provenance reconciliation and human legal review of `.NET` `RasMapperLib` diagnostic interoperability scripts remaining open under pre-journal gate `T13` (Section 7) [C-31].
- **Data:** The reference model (`BaldEagleCrkMulti2D`) is distributed publicly by HEC as an example project. HEC-RAS and its data are not redistributed by the engine repository. The rain-on-grid model of Section 6 is not public.
- **Reproduction package and archival DOI gate:** A standalone public reproduction bundle (`T1` in `data/BENCHMARK_REPRO_PLAN.md`) and a permanent Zenodo archival DOI for the tagged source and benchmark receipts are not yet published and remain open gates prior to formal journal submission.

## CRediT authorship contribution statement

**William M. Katzenmeyer:** Conceptualization, Methodology, Software, Validation, Formal analysis, Investigation, Writing – original draft, Writing – review and editing, Project administration.

## Declaration of competing interest

William M. Katzenmeyer is President and Principal Engineer of CLB Engineering Corporation, which develops and maintains the open-source `ras-commander`, `ras-commander-fast-map`, and `FloodProofs` software packages and provides commercial hydraulic and water-resources engineering services. Neither the author nor CLB Engineering Corporation is affiliated with, sponsored by, or endorsed by USACE or HEC.

## Funding

This work was supported internally by CLB Engineering Corporation and received no specific grant from any external funding agency in the public, commercial, or not-for-profit sectors.

## Declaration of generative AI and AI-assisted technologies in the writing process

During the preparation of this working preprint, Claude Sonnet 5.5 (Anthropic) drafted and revised the manuscript from the public repository, release assets, and continuous-integration log, and Google Gemini 4 Carbon (Google DeepMind) conducted Round-1 and Round-2 cross-family pre-submission quality-assurance audits (Audit 68 R2) and FloodProofs working-preprint packaging. Within `ras-commander-fast-map` itself, commits on the default branch carry co-author trailers naming Claude Opus 5.5 and Claude Sonnet 5.5 under human direction and CI verification. No AI system is listed as an author. The human author—William M. Katzenmeyer, P.E., C.F.M.—reviewed and approved this FloodProofs working preprint and accepts full responsibility for its content. See `AI_DISCLOSURE.md`.

## Independent project disclaimer

This is an independent project. It is not affiliated with, sponsored by, or endorsed by the Hydrologic Engineering Center (HEC) or the U.S. Army Corps of Engineers (USACE). HEC-RAS and RAS Mapper are referred to only to identify the software with which results were compared.

## References

Citation keys resolve to `references.bib`.

- **Bates, P. D., Horritt, M. S., & Fewtrell, T. J. (2010).** A simple inertial formulation of the shallow water equations for efficient two-dimensional flood inundation modelling (`@bates2010inertial`). *Journal of Hydrology*, 387(1–2), 33–45. [https://doi.org/10.1016/j.jhydrol.2010.03.027](https://doi.org/10.1016/j.jhydrol.2010.03.027)
- **CLB Engineering Corporation. (2026a).** *ras-commander* (`@rascommander`) [Software]. [https://github.com/gpt-cmdr/ras-commander](https://github.com/gpt-cmdr/ras-commander)
- **CLB Engineering Corporation. (2026b).** *ras-commander-fast-map: native Rust 2D flood inundation mapping* (Version 0.25.0, commit `1c5763a8ca6442b36f815b37c46b2bd876e6e316`, `@fastmap025`) [Software]. [https://github.com/gpt-cmdr/ras-commander-fast-map/releases/tag/v0.25.0](https://github.com/gpt-cmdr/ras-commander-fast-map/releases/tag/v0.25.0)
- **Demmel, J., & Nguyen, H. D. (2015).** Parallel reproducible summation (`@demmel2015reproducible`). *IEEE Transactions on Computers*, 64(7), 2060–2070. [https://doi.org/10.1109/TC.2014.2345391](https://doi.org/10.1109/TC.2014.2345391)
- **Floater, M. S. (2015).** Generalized barycentric coordinates and applications (`@floater2015barycentric`). *Acta Numerica*, 24, 161–214. [https://doi.org/10.1017/S0962492914000129](https://doi.org/10.1017/S0962492914000129)
- **gfx-rs developers. (2026).** *wgpu* (Version 30.0.2, `@wgpu`) [Software]. [https://github.com/gfx-rs/wgpu](https://github.com/gfx-rs/wgpu)
- **Goldberg, D. (1991).** What every computer scientist should know about floating-point arithmetic (`@goldberg1991`). *ACM Computing Surveys*, 23(1), 5–48. [https://doi.org/10.1145/103162.103163](https://doi.org/10.1145/103162.103163)
- **Hydrologic Engineering Center. (2026a).** *HEC-RAS 2D Modeling User's Manual* (`@hecras2d`). U.S. Army Corps of Engineers. [https://www.hec.usace.army.mil/confluence/rasdocs/r2dum/latest](https://www.hec.usace.army.mil/confluence/rasdocs/r2dum/latest)
- **Hydrologic Engineering Center. (2026b).** *HEC-RAS Mapper User's Manual* (`@hecrasmapper`). U.S. Army Corps of Engineers. [https://www.hec.usace.army.mil/confluence/rasdocs/rmum/latest](https://www.hec.usace.army.mil/confluence/rasdocs/rmum/latest)
- **Hydrologic Engineering Center. (2026c).** *HEC-RAS software and example projects, download page* (`@hecrasdownloads`). U.S. Army Corps of Engineers. [https://www.hec.usace.army.mil/software/hec-ras/download.aspx](https://www.hec.usace.army.mil/software/hec-ras/download.aspx)
- **IEEE. (2019).** *IEEE Standard for Floating-Point Arithmetic* (IEEE Std 754-2019, `@ieee754_2019`). [https://doi.org/10.1109/IEEESTD.2019.8766229](https://doi.org/10.1109/IEEESTD.2019.8766229)
- **Jung, R., Jourdan, J.-H., Krebbers, R., & Dreyer, D. (2018).** RustBelt: securing the foundations of the Rust programming language (`@jung2018rustbelt`). *Proceedings of the ACM on Programming Languages*, 2(POPL), 1–34. [https://doi.org/10.1145/3158154](https://doi.org/10.1145/3158154)
- **Meyer, M., Barr, A., Lee, H., & Desbrun, M. (2002).** Generalized barycentric coordinates on irregular polygons (`@meyer2002barycentric`). *Journal of Graphics Tools*, 7(1), 13–22. [https://doi.org/10.1080/10867651.2002.10487551](https://doi.org/10.1080/10867651.2002.10487551)
- **Monniaux, D. (2008).** The pitfalls of verifying floating-point computations (`@monniaux2008`). *ACM Transactions on Programming Languages and Systems*, 30(3), 1–41. [https://doi.org/10.1145/1353445.1353446](https://doi.org/10.1145/1353445.1353446)
- **Quinones, S. (2026).** *pulp* (Version 0.22.3, `@pulp`) [Software]. [https://github.com/sarah-quinones/pulp](https://github.com/sarah-quinones/pulp)
- **Rayon developers. (2026).** *Rayon* (`@rayon`) [Software]. [https://github.com/rayon-rs/rayon](https://github.com/rayon-rs/rayon)
- **Rouault, E., Warmerdam, F., Schwehr, K., Kiselev, A., et al. (2022).** *GDAL* (`@gdal`) [Software]. Zenodo. [https://doi.org/10.5281/zenodo.5884351](https://doi.org/10.5281/zenodo.5884351)
- **Smith, A. M., Niemeyer, K. E., Katz, D. S., Barba, L. A., et al. (2018).** Journal of Open Source Software (JOSS): design and first-year review (`@smith2018joss`). *PeerJ Computer Science*, 4, e147. [https://doi.org/10.7717/peerj-cs.147](https://doi.org/10.7717/peerj-cs.147)
- **Teng, J., Jakeman, A. J., Vaze, J., Croke, B. F. W., Dutta, D., & Kim, S. (2017).** Flood inundation modelling: A review of methods, recent advances and uncertainty analysis (`@teng2017floodreview`). *Environmental Modelling & Software*, 90, 201–216. [https://doi.org/10.1016/j.envsoft.2017.01.006](https://doi.org/10.1016/j.envsoft.2017.01.006)
- **W3C GPU for the Web Working Group. (2026).** *WebGPU Shading Language* (Candidate Recommendation Draft, Section 15.7, `@wgsl`). World Wide Web Consortium. [https://www.w3.org/TR/WGSL/](https://www.w3.org/TR/WGSL/)
