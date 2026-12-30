# Semi-Implicit 2D Subgrid Diffusion-Wave Hydrodynamics on GPUs: Unscaled Aggregation AMG, Two-Tier Casulli Matrix Reuse, and Formally Checked Exact-Arithmetic Model Properties

**William M. Katzenmeyer, P.E., C.F.M.** · CLB Engineering Corporation ([https://clbengineering.com/llm-forward](https://clbengineering.com/llm-forward)) · ORCID: [0009-0009-3288-8204](https://orcid.org/0009-0009-3288-8204)

> **v2 (2026-12-30) — UNANNOUNCED LIVING PREPRINT — REVIEW DRAFT**
>
> Live on GitHub for technical review. This draft will remain unannounced until reviewer feedback arrives. The Acknowledgments use anonymous placeholders pending permission to give credit.
>
> **Not for regulatory use.** `ras-commander-fast-unsteady` is **not** HEC-RAS, is not affiliated with, reviewed by, or endorsed by the U.S. Army Corps of Engineers Hydrologic Engineering Center (USACE HEC), carries no P.E. seal, and is not recognized for FEMA flood studies, permitting, or any submittal requiring official HEC-RAS.
>
> **Evidence and authorship.** The author approved v1 for submission on 2026-12-12 after three rounds of AI review. The v1 raw logs, matrix and 207-theorem Lean 4 archive remain private. Some benchmark drivers are unpublished (Section 7). The [v2 data extract](https://github.com/gpt-cmdr/floodproofs/blob/ac9c43277f5b6c25ceeb17c053a806b74dc47c8f/papers/multi_storm_ensemble_batched_engine/data/README.md) is public. The original plans, raw runs and full outputs are outside this submission. The checks described here do not constitute journal peer review.

---

## Abstract

In a semi-implicit two-dimensional diffusion-wave (DW) model, a changing wet front alters the pressure system between steps. We study when a GPU can reuse an algebraic multigrid (AMG) hierarchy across steps and update only its diagonal terms during inner Newton iterations. The v1 analysis (2026-12-12, `0.1.1-exp`, GPU commit `6fff80f7`) connects unscaled aggregation to exact-arithmetic properties checked in a private Lean 4 archive. On a GTX 1660 Ti, host-assembled GPU solves passed the stage test on six active DW cases. A synthetic dry start was 2.19× slower than a pre-wet start. The resident prototype rejected output on Chippewa when the warm-up and modeled intervals differed.

For v2 (2026-12-30), we evaluated the published `fast-unsteady` v0.7.0 (`e6fd5c8`) on quiet OCI E5.Flex CPUs and Lambda A10 and A100 SXM4 GPUs. The release fixes the Chippewa output defect and supports gridded rain and Courant row streaming on eligible DW plans. The full-VRAM Mode 1 solver (`--solver gpu-amg-vram`) ran real DW plans from 3,439 to 5,365,818 cells. On unedited Guadalupe, the A10 took 59.79 s versus 500.93 s for eight-core HEC-RAS 7.0.2. Both the A10 and the release CPU reproduced the native stage series bit for bit. Yet 151 of 152 outlets were closed. With all outlets open, the CPU retained bitwise agreement and both GPUs recorded a maximum stage difference of 0.192 ft, above the 0.01 ft tolerance. Comparing stages on the original input alone would have missed the boundary error.

---

## 1. Introduction

This paper examines how one semi-implicit DW plan uses GPU memory, reuses a pressure matrix and preserves hydraulic outputs. The [companion preprint](https://github.com/gpt-cmdr/floodproofs/blob/ac9c43277f5b6c25ceeb17c053a806b74dc47c8f/papers/multi_storm_ensemble_batched_engine/manuscript.md) [@ensembleStageC] covers multi-storm batching, ensemble cost and explicit GPU local time stepping.

Large unstructured flood models use two common time integration strategies.

1. **Explicit Matrix-Free GPU Engines:** Explicit finite-volume shallow-water engines eliminate global linear solves and stream local face fluxes through high-bandwidth GDDR/HBM memory. Representative open-source, research, and agency codes include **HEC-RAS 2025** (C#/.NET with CUDA 12.4 explicit finite volume using Kramer–Stelling advection and point-implicit friction, alongside an implicit CPU solver added in later 2026 builds [@hecras2025; @kramer2008]), **LISFLOOD-FP 8.1** (Bates local-inertial and discontinuous-Galerkin GPU solvers [@bates2010; @sharifian2023]), **SERGHEI v1.0** (Kokkos-portable FP64 finite volume on structured rasters [@caviedes2023]), **TRITON** (multi-GPU MPI+CUDA finite volume on DEM rasters [@morales2021]), **Iber+** and **IberSWMM+** (unstructured CUDA FP32/1D–2D [@iber2018; @sanudo2025]), and **BASEMENT v3/v4** (unstructured GPU finite volume [@vanzo2021; @vetsch2024]). In 1D–2D urban drainage, **OpenSWMM Engine, developed by HydroCouple** (`openswmm.engine` [@openswmm6]), pairs a data-oriented C++ SoA core with dynamically loaded GPU backends, while **SWMM5+** [@hodges2019; @hodges2024] adopts explicit RK2 finite-volume link-node stencils.

For workflows anchored to semi-implicit HEC-RAS 7.0.2 baselines, explicit GPU engines exhibit three structural trade-offs:

- *Global CFL Time-Step Constraint on GPUs:* GPU shallow-water engines commonly employ a single global adaptive time step on GPU. While Sanders (2008) [@sanders2008] introduced power-of-2 Local Time Stepping (LTS) and Dazzi et al. (2018) [@dazzi2018] demonstrated GPU LTS on structured rasters, HEC-RAS 2025 restricts LTS to its CPU backend [@hecras2025]. On unstructured floodplain meshes containing narrow breakline slivers or deep incised channels, a small subset of fine cells controls the global `Δt`.
- *FP32 Datum and Volume Precision Considerations:* Consumer and workstation GPUs commonly throttle FP64 throughput to 1:32 or 1:64 of FP32. Running explicit kernels in FP32 improves bandwidth utilization, but HEC-RAS 2025 Beta release notes document single-precision volume-accounting sensitivity in large-volume cells [@hecras2025], and Sim and Kim (2026) [@sim2026] quantify flat-gradient and depth differences across FP32/FP64 configurations. As noted in Section 3.4, because HEC-RAS 7.0.2 stores subgrid HTAB elevation knots in binary32, our engine's HTAB knots share this single-precision datum quantization while keeping state vectors, fluxes, and linear solves in FP64.
- *Discretization Differences:* Altering the temporal integrator, momentum formulation, and CFL regime produces different discrete solutions from semi-implicit HEC-RAS 7.0.2, preventing strict L2 (`<= 0.01 ft`) stage-parity reproduction across sharp fronts, steep drops, and hydraulic structures.

2. **Semi-Implicit Subgrid Solvers (HEC-RAS 7.0.2):** HEC-RAS 7.0.2 [@hecras702] solves Casulli's semi-implicit subgrid volume-balance equations [@casulli2009; @casulli2011; @casulli2013; @casulli2019]—within the broader Casulli–Stelling subgrid finite-volume hydrodynamics lineage [@volp2013; @sehili2014; @platzek2016; @kennedy2019; @stelling2022], including hierarchical subgrid discretizations [@platzek2016] and boosted-robustness flash-flood formulations [@stelling2022]—with Brugnano–Casulli inner Newton iterations [@brugnano2008; @brugnano2009], using Intel oneMKL PARDISO for the symmetric positive definite (SPD) pressure system. Implicit pressure coupling avoids both the gravity-wave CFL restriction and the parabolic `Δt ∝ Δx² / (4D)` explicit diffusive-wave limit [@hunter2005] (for explicit-versus-implicit GPU comparisons on structured shallow-water grids, see Buwalda et al. [@buwalda2023]). However, sparse direct Cholesky factorization on bounded-degree 2D planar graphs carries separator-based nested-dissection upper bounds of `O(N^1.5)` operations and `O(N log N)` fill [@lipton1979]—attaining tight `Θ(N^1.5)` operations and `Θ(N log N)` fill on regular `√N × √N` 2D finite-element grids [@george1973; @hoffman1973], though degenerate planar graphs such as path graphs admit linear `O(N)` work and storage—and measured direct refactorization costs grow superlinearly on 2D meshes (Section 5.3), making repeated refactorization across updated Casulli inner iterations expensive at `N ~ 5e5–1e6` cells.

### 1.1 Parity Charter, Provenance, and Scope

**Version boundary.** The v1 record covers the December 9–12, 2026 workstation study of `0.1.1-exp` and its GPU branch at `6fff80f7`. Sections 2–4 and 5.1–5.7 describe that design, its predecessors and the tests available then. Branch names, pull request status and file offsets in those sections refer to that snapshot. The engine reads HEC-RAS 7.0.2 pre-solve plan bundles (`*.tmp.hdf`) and writes `Results/Unsteady` trees. The v1 engine refused 2D gridded rainfall (`event.meteorology`) and rejected fixed-step output after a different warm-up step on Chippewa.

**Release scope.** The [published v0.7.0 source](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/releases/tag/v0.7.0) [@fastunsteady070] fixes `vram_dw.rs:499` by separating the step just taken from the modeled interval recorded at event start. The [resident DW driver](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-2d/src/model/vram_dw.rs#L2748-L2755) now supports [gridded rainfall](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-2d/src/model/vram_dw.rs#L2383) in admitted configurations. The [capability check](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-bundle/src/capability.rs#L1563) admits gridded precipitation on areas as `event.gridded_precipitation`. For full output on plans with at least 50,000 physical cells, the [output writer](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/docs/streaming-output.md) streams completed DW rows, including Courant runs, so large series can leave memory during the solve. [Step halving](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/docs/converged-steps.md) is the default on failed 2D steps unless `--follow-ras-exactly` is set. Section 5.8 tests this release on quiet cloud machines. No workstation measurement enters a cloud ratio.

**Provenance Disclosure.** The pure-Rust CPU Nested Dissection ordering (`nd.rs`), CPU pairwise-aggregation AMG solver (`amg.rs`), and zero-dependency CUDA AGMG and VRAM-resident DW kernels (`agmg_plugin.cu`, `dw_vram_engine.cu`) are original MIT-licensed Rust and CUDA C++ implementations based on the published Casulli subgrid and Notay aggregation-AMG literature [@casulli2000; @casulli2009; @casulli2011; @casulli2013; @casulli2019; @brugnano2008; @notay2010; @napov2012; @elhaman2022]. For the underlying base solver rules in `ras-commander-fast-unsteady`, we do not claim clean-room isolation from reference binaries: as documented on `main` (`README.md`, "How the rules were found", PRs `#40` and `#41`, commit `3e2dee1`), some HEC-RAS 7.0.2 compatibility rules were identified by inspecting HEC-RAS program files and its behavior while running, alongside the published Hydraulic Reference Manual [@hecras702], and then checked against official one-core Windows HEC-RAS 7.0.2 HDF outputs (`equivalence/evidence.json`).

In v1, agreement against one-core Windows HEC-RAS 7.0.2 is classified into three parity tiers (note that "L2" here denotes *Parity Level 2*, an `L_inf` maximum-difference criterion, distinct from an `L_2` vector norm and distinct from FloodProofs claim-ladder rung `L2`):

- **L1 (Bitwise):** Every compared result dataset and nonvolatile summary attribute is bitwise identical to one-core HEC-RAS 7.0.2.
- **L2 (Within** `0.01 ft`): Maximum absolute water-surface elevation (WSE) difference `max abs(ΔWSE) <= 0.01 ft`, together with discharge and volume checks.
- **L3 (Statistical):** Differences lie within documented statistical bounds (non-parity exploratory prototypes additionally target `<= 0.10 ft` on smooth floodplains).

**Solver admission and accuracy.** In v1, CPU `--solver amg` failed on Chippewa p02 SWE-ELM. The historical GPU branch predated the refusal added to the CPU route (Section 5.2). In v0.7.0, CPU `--solver amg` still refuses SWE-ELM with `solver.amg_route_unqualified`. The [routing tests](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-2d/src/route/admission.rs#L823-L899) admit standalone DW, SWE-ELM and SWE-LIA on `--solver gpu-amg-vram`. The GPU runs explicitly opted into `solver.gpu_dw_vram` or `solver.gpu_swe`. The Chippewa SWE-ELM A10 run passed the stage test, but its HDF accuracy tier remained `unqualified`. The [hybrid](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/docs/known-gaps.md#L1251-L1256) `--solver gpu-amg` and [resident](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-cli/src/dispatch.rs#L754-L756) `--solver gpu-amg-vram` paths report `unqualified`. The empirical stage verdicts in this paper do not change that tier.

### 1.2 Summary of Contributions

The first four contributions describe v1. The final contribution tests which findings carry over to the published release.

1. **CPU foundation.** We identify where repeated allocation, ordering and sparse pressure products cost time. Persistent workspaces, contiguous `MeshSoa` and `HtabSoa` layouts and nested dissection (`nd.rs`) address those costs. The `T2` model preserves the order of summation.
2. **Unscaled aggregation.** We compare the CPU (`amg.rs`) and CUDA (`agmg_plugin.cu`) solvers. The `T8` counterexample shows why rescaling a matrix before grouping cells can remove the scaled near-kernel vector from the range of boolean prolongation.
3. **Two-tier Casulli reuse.** Across time steps we keep the aggregation and recompute the coarse matrix. Within a Newton solve we update its diagonal. The private Lean 4 results (`T1`–`T10`, `B1`, `Stieltjes` and `HypsometricBridge`) delimit the exact-arithmetic claims. The opt-in `T10` safeguard still failed the real-plan maximum water-surface check in v1.
4. **Resident DW and GPU concurrency.** We trace two concurrency defects to memory ordering and aliasing assumptions. The v1 tests separate the host-assembled path from `dw_vram_engine.cu` and document the dry-start slowdown, the Chippewa output rejection and the limits of the archived evidence.
5. **Single-plan release evaluation.** We compare `--solver gpu-amg-vram` on Lambda A10 and A100 SXM4 with OCI CPU baselines under quiet conditions. We report wall time, memory and numerical agreement separately. Section 7.2 distinguishes the zero-FMA CPU, user-kernel PTX and host checks from hardware instruction counts. The Guadalupe boundary experiment tests whether identical stages can hide the same input error in both programs.

---

## 2. Governing Equations, Formal Analysis, and Baseline Audit

### 2.1 Casulli Subgrid 2D Diffusion Wave Formulation

Let an unstructured 2D polygonal mesh consist of `N` physical cells and `F ≈ 2N` faces [@casulli2000; @casulli2009; @casulli2011; @casulli2019; @volp2013; @sehili2014; @platzek2016; @kennedy2019; @stelling2022]. Each cell `i in {1, ..., N}` carries a continuous, non-decreasing, piecewise-linear subgrid volume–elevation curve `V_i(z_i)` derived from high-resolution terrain, with chord slope `A_i(z_i) >= 0` matching wetted surface area above the cell invert `z_{min,i}`. Over a time step `Δt` with implicit weighting `θ in [0.5, 1.0]`, discrete volume conservation (Eq. 1) is:

```text
V_i(z_i^{n+1}) - V_i(z_i^n) + Δt * Σ_{f in F(i)} s_{i,f} * Q_f^{n+θ} = Δt * S_i        (Eq. 1)
```

where `s_{i,f} in {+1, -1}` is the outward normal orientation of face `f` relative to cell `i`, and `S_i` is the volumetric source rate.

In the 2D Diffusion Wave (DW) approximation, inertial and advective momentum terms are neglected so that the barotropic free-surface gradient balances Manning bottom friction. For an interior face `f` separating cells `a` and `b` at center distance `Δx_f`, the face water-surface elevation `z_bar_f` is computed via the bed-limited upstream transition `interior_face_stage` (`forcing.rs`), and subgrid face HTABs yield cross-sectional area `A_f(z_bar_f)`, wetted perimeter `P_f(z_bar_f)`, hydraulic radius `R_f = A_f / P_f`, and scaled English-unit roughness `n_f` (using `0.3048^(1/3) ≈ 0.6729843849755062`). Combining the normal gradient `g_{perp,f} = (z_b^n - z_a^n) / Δx_f` with a least-squares tangential gradient stencil `g_{par,f} = Σ_{k in N_t(f)} c_{f,k} * g_{perp,k}` (`dw_gradient.rs`) gives (Eq. 2):

```text
r_f = max((g_{perp,f}^2 + g_{par,f}^2)^(1/4), r_min),   C_f = (A_f * R_f^(2/3)) / (n_f * r_f * Δx_f),   w_f = θ * Δt * C_f >= 0   (Eq. 2)
```

with floors `r_min = 1e-6` and `R_min = 1e-6 ft`. In standalone 2D DW (`crates/fast-unsteady-2d/src/dw.rs`), interior face conductances `w_f` are evaluated once per timestep at `z^n`.

Substituting `Q_f^{n+θ} = C_f * [θ * (z_a^{n+1} - z_b^{n+1}) + (1 - θ) * (z_a^n - z_b^n)]` into Eq. 1 yields, on a single outer iteration, the mildly nonlinear Casulli system (Eqs. 3–4):

```text
G(z) := V(z) + T * z - b = 0                                                           (Eq. 3)
T_ii  = Σ_{f in F_int(i)} w_f + m_{bc,i},    T_ij = -w_{f(i,j)} <= 0  (i != j)         (Eq. 4)
```

where `T` is assembled from symmetric non-negative interior edge weights `w_f >= 0` and non-negative stage-boundary diagonal conductances `m_{bc,i} = Σ_{f in B_z(i)} w_f >= 0`, and `b` absorbs `V_i(z_i^n)`, `Δt * S_i`, explicit `(1 - θ)` fluxes, prescribed flux/normal-depth boundaries, and stage-boundary Dirichlet terms `w_f * z_{bc,f}`. Note that on outer iteration `>= 2`, the implementation switches stage-boundary diagonal and right-hand-side terms to outer-iteration weights (`dw.rs:698-702`, `dw_vram_engine.cu:732-735, 1752`); thus Eqs. 3–5 describe a single outer-iteration problem rather than modified subsequent outer loops.

Applying Brugnano–Casulli inner Newton iteration [@brugnano2008; @brugnano2009] to Eq. 3 forms, at inner iteration `k`, the linear system (Eq. 5):

```text
A^(k) * Δz^(k) := (D(z^(k)) + T) * Δz^(k) = b - V(z^(k)) - T * z^(k),    z^(k+1) = z^(k) + Δz^(k)   (Eq. 5)
```

where `D(z^(k)) = diag(p_1(z_1^(k)), ..., p_N(z_N^(k)))` holds the evaluated table slopes (with a dry-cell diagonal floor `A_{cell,i}` whenever `p_i + T_ii = 0`). Convergence of Eq. 5 is tested on wet cells (`z_i > z_{min,i}`) using the area-weighted residual depth (Eq. 6):

```text
e_vol^(k) = max_{i: z_i > z_{min,i}}  abs(r_i^(k)) / max(A_i(z_i^(k)), 0.1 * A_{cell,i})  <  tol_vol   (Eq. 6)
```

followed by an outer wet-cell stage-correction check `max_{i: z_i > z_{min,i}} abs(z_i - z_i^outer) < tol_stage` and post-solve bed clamping `z_i^{n+1} <- max(z_i, z_{min,i})` *after* computing unclamped face discharges.

### 2.2 Formal Mathematical Hypotheses and Verified Edge Cases (Lean 4 — Private Archive Disclosure)

Classical descriptions of Eqs. 3–5 often assert SPD solvability, global monotone convergence, unconditional stability, and discrete mass conservation without stating the boundary, convexity, and dry-cell hypotheses required by the actual code. To make these conditions explicit and check them mechanically, we formalized a companion Lean 4 (`v4.36.0`, Mathlib `v4.36.0`) verification corpus. The engine-agnostic public verification harness is published at [https://github.com/gpt-cmdr/floodproofs](https://github.com/gpt-cmdr/floodproofs) (historical pre-rename commit `64532e66055a0ee1a0a70dd8da89dad00c6499fc`), whereas the 207-theorem HEC-RAS-specific formal modules (`RasFormal.*`, commit `4b08f665`, archive tree `5c15571d`) currently reside in an **unpublished private companion archive** pending public migration of `domains/hecras` into `gpt-cmdr/floodproofs` (Section 7). Because those Lean files are not attached to this submission folder and not yet public, all Lean 4 claims here are reported as recorded private-archive results.

This formalization builds on prior formal-numerics work including Boldo et al. (2014) [@boldo2014trusting], LAProof [@kellison2023laproof], Google DeepMind's `formal-papers` / `PaperLib` [@deepmind2026formalpapers], and TensorLean [@qiang2026tensorlean]. In particular, DeepMind's `PaperLib` already formalizes general aggregation-AMG Galerkin block-sum identities (`Aggregation.lean`), M-matrix/SPD inheritance, smoothed two-grid energy contraction (`Multigrid.lean`), and flexible CG (`FcgConvergence.lean`); accordingly, our `T1` algebraic identity is a specialization of `PaperLib`'s Galerkin block-sum framework (`Aggregation.lean`), while `T8` overlaps in algebraic setting (kept distinct here, as `PaperLib` modules were checked at header level only). Our two-tier frozen-aggregate diagonal refresh for time-marching Casulli subgrid systems, storage-independent first-pass pair-quality bound (`T5`), edge-weight SPD perturbation format (`T6`), sub-invert monotone and safeguarded Casulli Newton theorems (`T7`, `T10`), decidable rational HTAB convexity/reach checker (`T9`), and unified Casulli–Stelling subgrid + AMG + HTAB bundle remain distinct. We make no claim of being first to formalize aggregation AMG or GPU properties in Lean.

In the recorded private archive run on 2026-12-08 from a clean `git archive` of tree `5c15571d` (`FORMAL_TREE_SHA256` prefix `787da540c3e60d5c`, recorded at commit `4b08f665`), all Wave 1 and Wave 2 specifications (14 theorem families; 207 frozen theorems: 46 Wave 1, 159 Wave 2, and 2 examples) passed the 7-step verification gate (`formal/gate.sh`), with step 7 (`lake comparator --paranoid`) executing inside native `bubblewrap` 0.9.0 across all six kernel checks (Lean paranoid, `lean4lean`, `nanoda`, `con-leche`, `con-ron`, and Lean default; 0 errors, 0 warnings, `AxiomAudit` confirming only `propext`, `Classical.choice`, and `Quot.sound`, `oom_kill=0`, and negative tamper test verified). All theorems hold in **exact real arithmetic** on mathematical models of the solver; they do not verify floating-point rounding or compiled Rust/CUDA binaries.

**Table 1.** Summary of the 207 frozen Lean 4 `v4.36.0` theorems recorded in the unpublished private formal archive (commit `4b08f665`, tree `5c15571d`, `FORMAL_TREE_SHA256` prefix `787da540c3e60d5c`, not yet publicly posted). Exact-arithmetic models only.

| ID | Lean Module (`RasFormal.*`) | Checked Statement Scope, Key Hypotheses & Code Relevance |
| :--- | :--- | :--- |
| `Common` | `L0_Algebra.Common` | Quadratic form, symmetry, non-positive off-diagonals, and row sums of `assemble(K, m)`. |
| `Stieltjes` | `L0_Algebra.Stieltjes` | Inverse non-negativity and inverse monotonicity of SPD Z-matrices and weakly chained diagonally dominant matrices [@berman1994] (`inv_nonneg_of_posDef_of_offDiag_nonpos`, `inverseMonotone_of_zReach`). |
| `T1` | `L1_Graph.GalerkinRefresh` | Exact algebraic identity `P^T (A + diag d) P = P^T A P + diag(P^T d)` (`galerkin_diag_refresh`, `galerkin_refresh_two_level`); SPD preservation (`galerkin_refresh_posDef`) under `RefreshData` (SPD refreshed fine operator, nonempty aggregates). |
| `T2` | `L1_Graph.SummationTree` | Lean models of parallel and serial CPU symmetric pressure products share an identical summation tree for any binary `(+, *)` without assuming associativity (`pressureProductParallel_eq`). |
| `T3` | `L2_Casulli.VolumeDefect` | Pre-clamp algebraic volume defect `abs(ledger) <= Σ_i abs(r_i) = Σ_wet abs(r_i) + Σ_dry abs(r_i)` (`volume_defect_le_split`, `volume_error_le_residual`); necessity of dry-cell term (`dry_residual_term_necessary`). |
| `T4` | `L2_Casulli.EnergyDecay` | At `θ = 1` (frozen conductances, no sources, single boundary level), discrete energy is non-increasing for any `Δt >= 0` (`energy_nonincreasing_theta_one`); 2-cell counterexample at `θ = 0.5` (`theta_half_energy_can_increase`). |
| `T5` | `L1_Graph.StorageIndependentQuality` | Storage-independent first-pass pair quality bound `μ_ij(D) <= max(t_i, t_j) / w_ij` for `w_ij > 0` and all `D >= 0` (`pairMu_le`, `pairMu_sharp`, `codeQuality_le_storage_uniform`); blow-up counterexample under diagonal change (`diagonal_only_blowup`). |
| `T6` | `L0_Algebra.EdgeWeightSpd` | Rounding edge weights `K_e` and explicit masses `m_i` separately with relative error `< 1` preserves SPD at arbitrary contrast (`edge_perturb_posDef`); a small (`2^-24`) entrywise relative perturbation can lose SPD (`entry_rounding_loses_posDef`; binary32 rounding match checked outside Lean). |
| `B1` | `L1_Graph.GalerkinBridge{,Kron}` | Closure of edge-weight + mass class under boolean Galerkin coarsening (`galerkin_assemble`; `edgeMass_galerkin` under `NonemptyAggregates`), signed diagonal refresh, and 1-node Kron reduction (`kron_edgeMass`); unaggregated coupling enters coarse mass (`unaggregated_coupling_necessary`). |
| `T7` | `L2_Casulli.MonotoneNewton{,Convergence}` | Under `MassReaches` (every cell reaches a stage boundary), non-negative monotone storage, `UpperSlope`, and slope bound: existence and uniqueness (`exists_unique_solution`); under `InverseMonotone T`, a supersolution start, and *exact* linear solves: monotone convergence from iterate 1 onward (`first_step_super`, `newton_tendsto_solution`); one-cell finite-termination counterexample (`finite_termination_fails`, one-cell contraction `A / (A + t)` in `subinvert_contraction`). |
| `T8` | `L1_Graph.ScaledVsUnscaledProp1` | Theorem 1: energy, remedy, constant-on-aggregate commutation (`scaled_galerkin_of_const`), weak-approximation lower bound (`weakApprox_lower_bound_assemble`), negative row-sum existence (`scaled_rowSum_neg`), and `2` vs. `>= 10^6` separation (`obstruction_large`). |
| `T9` | `L3_Contract.CertifyModel{,Step}` | Decidable rational checker for HTAB convexity and positive-mass reach (`check_iff_valid`, `checked_jacobian`, `certified_exists_unique`, `certified_newton_converges`); opt-in Rust HTAB audit prototype in open unmerged PR `#25` (`ce84fe41`). |
| `Hyps.` | `L2_Casulli.HypsometricBridge{,Budget}` | Native binned HTAB bounds relative to pixel terrain: `V <= V_hat <= V(. + 2Δ)` and `(3/2) * Δ * A_wet` volume bound (`hyps_le_native`, `native_le_hyps_shift`; `three_halves_sharp` shows the constant cannot drop to `1.48` on a total-area witness); base-clamp breaks 2-bin shift (`baseClamp_breaks_shift`). |
| `T10` | `L2_Casulli.SafeguardedInexactNewton` | Under `SafeguardData` (one-sided slopes, non-positive off-diagonals, supersolution state) and a valid lift (requiring strictly positive row sums `p_i + Σ_j T_ij > 0`, `exists_min_lift`, `liftRate_pos_of_checked`; can fail, `no_valid_lift`): restores supersolution after an inexact solve (`first_step_lift_super` for `z^(0) >= z_min`, `safeguard_super`; `safeguarded_tendsto_solution` additionally requires iterates bounded below and bounded slopes); counterexamples `first_step_clip_fails`, `clip_only_fails`, `lift_only_fails`, `stall_possible`. |

### What Lean Does NOT Prove

To prevent over-interpretation of formal verification claims, Table 2 states explicitly what the Lean 4 corpus does *not* prove alongside the exact boundaries of each checked theorem family.

**Table 2.** Explicit scope boundary: what the recorded private Lean 4 formal corpus proves versus what Lean does **not** prove.

| Domain / Concern | Machine-Checked in Private Lean 4 Archive (`RasFormal.*`) | What Lean Does NOT Prove |
| :--- | :--- | :--- |
| Floating-point & IEEE-754 | Exact-real algebraic models (`T1`–`T10`, `B1`, `Hyps.`); abstract `2^-24` perturbation witness (`T6`); exact binary `(+, *)` summation-tree equality (`T2`). | IEEE-754 binary32/binary64/BF16 rounding, subnormals, overflow/underflow, FMA contraction, or cross-hardware bit-wise reproducibility. |
| Compiled binaries & public replay | Abstract Lean mathematical models of solver operators, HTAB convexity (`T9`), and Casulli updates (checked privately under `bubblewrap --paranoid`). | Semantic equivalence between Lean models and compiled Rust (`rustc`) or CUDA (`nvcc`/`ptxas`) binaries, C ABI marshalling, HDF5 I/O, or public CI replay (until `domains/hecras` is published in `gpt-cmdr/floodproofs`). |
| GPU concurrency | Sequential summation-tree equality of CPU `pressure_product` (`T2`). | Absence of CUDA shared/global memory races, warp-divergence bugs, `__restrict__`/`noalias` hoisting, or `bar.sync` ordering (checked externally via PTX and `compute-sanitizer`, Section 4). |
| AMG convergence & scaling | Two-level Galerkin closure (`T1`, `B1`), first-pass pair bound (`T5`), and weak-approximation lower bound under equilibration (`T8`). | Multi-level hierarchy induction beyond two levels, two-grid/multigrid contraction rates (`ρ < 1`), `O(1)` mesh-independent scaling, or Napov–Notay guarantees under pass-2 / relaxed retries. |
| Casulli nonlinear & inexact paths | Exact-solve monotone Newton under `MassReaches` (`T7`); one-sided lift invariant under `SafeguardData` (`T10`); pre-clamp defect split (`T3`). | Early dam-break steps where `checkReach` fails; outer iterations `>= 2`; accuracy or convergence of either shipped inexact AMG path (where `T10` is off by default); absence of dry-cell mass creation in default parity mode. |
| Parity & regulation | Exact-arithmetic mathematical properties of idealized subgrid operators. | L1/L2 parity against HEC-RAS 7.0.2 on any user model, 2D SWE-ELM qualification, or FEMA/USACE regulatory acceptance or P.E. sign-off. |

Six specific edge cases and missing hypotheses in the Casulli DW formulation are clarified directly by this formalization:

1. **Positive Definiteness and Reach** (`Stieltjes`, `T7`, `T9`): The Jacobian `D(z^(k)) + T` is SPD and inverse monotone if either every cell has a positive slope `p_i > 0` (`posDef_diagonal_add_assemble_of_pos`) or every connected component of positive conductances reaches a cell with positive slope or positive stage-boundary conductance (`MassReaches`). In the shipped code, the dry-cell floor fires only when the entire row vanishes (`p_i + T_ii = 0`), so an empty-table or zero-slope all-dry component with positive conductances would be singular. However, `htab.rs:318-344` and `dw_vram_engine.cu:148-182` return the *first-segment slope* below the cell invert rather than zero; under `Htab.StrictValid` (checked via a Python mirror of `T9` on all 18,066 non-empty cell tables of `BaldEagleDamBrk.g09.hdf`; 1,531 empty tables excluded; opt-in Rust audit in open PR `#25`), every non-empty table has `p_i > 0` everywhere, making the dry-cell diagonal floor unreachable on those tables. Crucially, the per-step stage-boundary reach check (`checkReach`) is **expected to fail on early dam-break steps**—a reservoir not yet connected to the downstream stage boundary forms a closed component, and dry cells with dry faces reach nothing—so the existence, uniqueness, and monotone-convergence theorems in items 2 and 3 below do *not* cover those steps. What survives under `check` alone (positive slopes without stage-boundary reach) is SPD and inverse-monotone Newton Jacobians, the supersolution invariant from the first exact iterate, and uniqueness of stored cell volumes (`solution_volume_unique`).
2. **Existence, Uniqueness, and Net Sinks** (`T7`, `T9`): Under `MassReaches` to a positive stage-boundary conductance (along with non-negative monotone storage, `UpperSlope`, and a slope bound), Eq. 3 admits a unique solution for every right-hand side (`exists_unique_solution`, `certified_exists_unique`). Without stage-boundary reach, an elementary observation (not machine-checked in Wave 2) is that a closed component with negative net right-hand side admits no solution, while `T7` proves that a closed dry component has non-unique stages (`closed_dry_nonunique`) though unique cell volumes (`solution_volume_unique`).
3. **Convexity, Sub-Invert Slope, and Loss of Finite Termination** (`T7`, `T9`, `HypsometricBridge`): Monotone Newton in `T7` applies to *exact linear solves* only and requires convex `V_i` (generalizations to non-convex free-surface/pressurized storage curves require Jordan-decomposition nested Newton [@casulli2013]). Because HTAB knots are stored in binary32 and slopes are evaluated as binary64 chord differences, convexity is an input condition rather than a code-enforced invariant (though checkable by `T9`). Moreover, returning the positive first-segment slope below the invert trades away textbook finite termination: in a *one-cell model*, `T7` (`finite_termination_fails`, `subinvert_contraction`) proves that a below-invert cell contracts geometrically by `A / (A + t)` without terminating in finitely many steps, while full-network exact Newton retains monotone convergence to the unique root under `MassReaches`, `InverseMonotone T`, and a supersolution start (`newton_tendsto_solution`). Additionally, `HypsometricBridge` proves that before area-ratio scaling and `trim_min_area`, the exact-arithmetic native binned HTAB never understates pixel storage and exceeds it by at most two bins in stage and `(3/2) * Δ * A_wet` in volume (`three_halves_sharp` shows the constant cannot be lowered to `1.48` on a witness in total-area form, while the native lowest-row base clamp breaks the two-bin stage shift, `baseClamp_breaks_shift`).
4. **Starting Point, Exact-Solve Scope, and Outer Restarts** (`T7`): Monotone descent under *exact linear solves* holds from the first Newton iterate onward whenever the initial guess satisfies `z_i^(0) >= z_{min,i}` for every cell (`first_step_super`, `newton_seq_invariant`; starting below an invert can yield a positive residual, `dry_start_not_super`). This applies to the first Newton solve of a time step after the previous step's bed clamp, does *not* cover subsequent outer iterations (which restart unclamped, `dw.rs:919`), and is *not* a property of either shipped inexact AMG solver path (both solve linear systems inexactly, and the `T10` safeguard of Section 5.6 is off by default).
5. **Wet-Only Stopping Test and Uncontrolled Dry-Cell Volume Defect** (`T3`, **Open PRs** `#19` **and** `#28`): Both Eq. 6 and the stage-correction check skip dry cells (`z_i <= z_{min,i}`). Theorem `T3` (`volume_defect_le_split`, `volume_error_le_residual`) proves that the pre-clamp global volume defect satisfies `abs(ledger) <= Σ_wet abs(r_i) + Σ_dry abs(r_i)`, where the dry sum is not bounded by `tol_vol`. Open PR `#19` (`74cc3e06`) adds an observe-only CPU volume ledger (`FAST_UNSTEADY_VOLUME_AUDIT=1`) and reproduces this edge case in the real Rust `DiffusionWave::step`: on a two-cell test (initial total volume `15,000 ft³`, `θ * Δt * C = 1000`), the wet-only stopping rule accepts a step creating `+1,026.654 ft³` (`375.518 ft³` at `θ * Δt * C = 3000`; `0 ft³` at `100`). Open unmerged PR `#28` (`96ccaec6`, `FAST_UNSTEADY_STRICT_VOLUME=1`, CPU full-grid and partial-grid DW only; explicitly outside HEC-RAS 7.0.2 parity, Section 5.6) pairs full wet+dry convergence checking (`T3`) with zero sub-invert storage tangents (`T7`), reducing both defects to `0.000 ft³` in 2–3 solves while leaving default-off parity mode bit-identical. Neither test was run on CUDA or compared against HEC-RAS, and neither is a claim of any defect in HEC-RAS.
6. **Time Weighting** `θ < 1` (`T4`): Implicit time weighting is *not* unconditionally energy-dissipative or positivity-preserving for `θ < 1`. Theorem `T4` (`energy_nonincreasing_theta_one`) establishes that at `θ = 1` (frozen conductances, zero sources, single boundary level), discrete energy is non-increasing for every `Δt >= 0` (noting no energy lower bound is frozen in `T4`), whereas `theta_half_energy_can_increase` gives a two-cell counterexample at `θ = 0.5` where discrete energy increases. Furthermore, explicit `(1 - θ)` outflows can deplete shallow cells when `θ < 1`. All benchmarks in this paper use `θ = 1.0`.

### 2.3 Baseline `0.1.1-exp` Benchmark Anchor vs. HEC-RAS 7.0.2

Table 3 summarizes the committed quiet-host baseline benchmark (`docs/benchmarks/2026-12-04-thread-scaling.md` on public `main`) comparing `fast-unsteady 0.1.1-exp` (oneMKL PARDISO 2026.1 and `faer-fast 0.24.401`) against official HEC-RAS 7.0.2 across nine qualified small-to-medium plans (12 cross-sections up to 5,391 2D cells) on an 8-core Intel Xeon W-1370P workstation.

**Table 3.** Published baseline comparison of `fast-unsteady 0.1.1-exp` (1 thread) vs. HEC-RAS 7.0.2 on an 8-core Intel Xeon W-1370P workstation (medians of `n = 5`; `docs/benchmarks/2026-12-04-thread-scaling.md`). Speedups compare `fast-unsteady` full process wall time against HEC-RAS unsteady compute time at default (8 cores).

| Case | Engine (Size) | RAS 1c / Def (unsteady, s) | FU `mkl` (wall, s) | FU `faer` (wall, s) | Spd vs. Def (`mkl` / `faer`) | Peak MiB (FU / RAS) | Parity (`mkl` / `faer`) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| JunctionHyd p04 | 1D FD (12 XS) | 0.44 / 0.38 | 0.025 | — | 15.0× / — | 9 / 292 | L1 / — |
| Canal p01 | 1D FD (775 XS) | 3.70 / 3.84 | 0.402 | — | 9.6× / — | 133 / 722 | L1 / — |
| MixedFlow p02 | 1D FV (153 XS) | 7.72 / 30.23 | 3.767 | — | 8.0× / — | 26 / 295 | L1 / refused |
| Chippewa p02 | 2D DW (354) | 12.73 / 34.69 | 10.300 | 2.995 | 3.4× / 11.6× | 38 / 271 | L1 / L2 |
| Chippewa p02 | 2D SWE (354) | 21.09 / 54.36 | 16.663 | 7.933 | 3.3× / 6.9× | 48 / 273 | L1 / Not qual. |
| BaldEagle p19 | 2D DW (3,439) | 73.94 / 62.05 | 62.152 | 20.553 | 1.0× / 3.0× | 150 / 427 | L1 / L2 |
| BaldEagle p19 | 2D SWE (3,439) | 142.41 / 151.27 | 110.962 | 53.795 | 1.4× / 2.8× | 122 / 434 | L1 / L2 |
| BaldEagle p18 | 2D DW (4,425) | 95.11 / 98.41 | 81.554 | 27.016 | 1.2× / 3.6× | 226 / 445 | L1 / L2 |
| Muncie p03 act. | 1D+2D (5,391) | 31.50 / 23.88 | 27.185 | 12.691 | 0.9× / 1.9× | 190 / 475 | L1 / L2 |

*Note:* `refused` indicates `faer` refuses MixedFlow; `Not qual.` indicates Chippewa 2D SWE is not L2-qualified under `faer`.

Two observations stand out from Table 3: (i) on Bald Eagle p19 DW (`N = 3,439`), replacing only the linear solver from MKL to `faer` reduces engine time from `61.97 s` to `20.40 s`, giving a lower bound of `(61.97 - 20.40) / 61.97 = 67.1%` for MKL linear-solve share even at `3,439` cells (and noting that swapping direct solvers from MKL to `faer` already produces `max abs(ΔWSE) <= 0.0066 ft` across the five `faer`-qualified L2 plans in `2026-12-04-thread-scaling.md`, consuming up to two-thirds of the `0.01 ft` L2 margin); and (ii) multi-threading SWE-ELM face loops at 354–3,439 cells regressed performance monotonically (`53.80 s` at 1t -> `79.02 s` at 8t under `faer`) because Rayon dispatch overhead exceeded small-mesh work.

### 2.4 Five Large-Mesh Scaling Bottlenecks in `0.1.1-exp`

Code inspection of `0.1.1-exp` targeting `N = 200k–1M` cells identified five bottlenecks:

1. **Superlinear Direct Cholesky Growth and AMD vs. Nested Dissection**: Under planar-separator and bounded-degree assumptions, Generalized Nested Dissection guarantees `O(N log N)` fill-in and `O(N^1.5)` factorization operations [@lipton1979] (attaining tight `Θ(N log N)` fill and `Θ(N^1.5)` work on regular `√N × √N` 2D grids [@george1973; @hoffman1973], whereas path-like planar graphs admit linear `O(N)` work and fill), while `faer_spd.rs` defaulted to Approximate Minimum Degree (AMD) ordering (empirical scaling slopes measured with `faer` on structured synthetic 2D 5-point systems in Table 6 are `~N^1.62` for `faer-amd` vs. `~N^1.45` for `faer-nd`, not direct measurements of HEC-RAS's MKL PARDISO). Moreover, `spd_reuse.rs` required bitwise equality across all upper entries before skipping refactorization, triggering a full numeric refactorization whenever any single wetting cell updated `A_i(z_i)`.
2. **256 MiB Pattern-Cache Cap and Per-Step Solver Drop:** The default per-thread LRU budget (`DEFAULT_BUDGET_BYTES = 256 MiB`) evicted symbolic/numeric handles above `~220k` cells (`OVERSIZE`), and `ActiveCache::park` dropped active-subgrid solvers each step (`dw_active.rs:79`), causing repeated symbolic analysis.
3. **30% Active-Domain Cutoff and** `dw_partial.rs` **Full-Mesh Work**: Both `ActiveDomain` and `PartialGrid` reverted to full-mesh solves above a 30% active-cell fraction after a 5-hop BFS halo. Even when `PartialGrid` triggered, `dw_partial.rs:186` cloned the full-mesh `CsrPattern` and ran `pressure_product` over all `N` cells, while `swe_elm/step.rs:386` evaluated `face_section` on excluded faces.
4. **Per-Step Heap Churn and AoS Memory Layouts:** `dw.rs` allocated and dropped 13 full-mesh vectors per step, `swe_elm/step.rs` allocated per-step scratch buffers, `Cell`/`Face` structs used 40/48 B AoS layouts with 16 B `OrientedFace` entries, DW lacked `StorageMemo`, `FaceMemo` used atomic acquire/release fences per lookup, and `forcing.rs` recomputed `R^(2/3)` on memo hits.
5. **Desktop DDR4 Memory-Bandwidth Constraint:** Sparse iterative solvers and HTAB lookups have low arithmetic intensity (`<= 0.25 FLOP/B`) and are memory-bandwidth bound. On a dual-channel DDR4-3200 desktop workstation (`~44 GB/s` STREAM peak on our Windows workstation testbed), high-contrast large-mesh AMG iterations remain limited by DRAM bandwidth, motivating VRAM-resident execution on discrete GPUs with higher memory bandwidth.

---

## 3. Algorithmic and Systems Design

```text
+---------------------------------------------------------------------------------------+
| Pure-Rust MIT Host (fast-unsteady CLI + fast-unsteady-2d + fast-unsteady-accel-abi)   |
|  [Stage 1 SoA Core: MeshSoa, HtabSoa, nd.rs, amg.rs]                                  |
|  [Zero-Dep Plugin Loader: dlopen / LoadLibraryW + MemoryBudget]                       |
|  [Host Boundary / Output: Compact BCs, HDF5 Results]                                  |
+---------------------+-------------------------------------------+---------------------+
                      | One-time upload (SoA + HTABs)             ^ Tiny BCs / step;
                      v                                           | 40 B summary & outputs
+---------------------+-------------------------------------------+---------------------+
| VRAM-Resident CUDA Plugin (libfast_unsteady_gpu_agmg.{so,dll} — only cudart linked)   |
|                                                                                       |
|  Static VRAM: [AoSoA-32 FP32 HTABs + u8 seg_hint] [Mesh/Grad CSRs] [Frozen-P AGMG]    |
|                                                                                       |
|  1. Face Forcing  --> 2. Assembly --> 3. Rows+SpMV+Red --> 4. In-VRAM AGMG --> 5. Fin |
|  (FP32 HTAB,          (Atomic-free    (40 B D2H            (V-PCG -> K-top2   (Q_f +  |
|   FP64 grad)           FP64 CSR)       DwReduceSummary)     FCG(1) + Graph)    clamp) |
|                                            ^                     |                    |
|                                            +--- Inner Casulli ---+                    |
|                                                 Newton Loop                           |
|  Two-Tier Reuse:                                                                      |
|   - Tier 1 (Cross-Step, 0 H2D): Frozen-P Galerkin gather (step+inner: 2.02 ms @ 500k) |
|   - Tier 2 (Inner Newton): O(N) Δd_{l+1} = P_l^T Δd_l + 1-block Cholesky (0.47 ms)   |
+---------------------------------------------------------------------------------------+
```

**Figure 1.** Architecture of the zero-dependency dynamic CUDA plugin and VRAM-resident 2D Diffusion Wave prototype (`dw_vram_engine.cu` + `agmg_plugin.cu`). Static SoA geometry and warp-interleaved `AoSoA-32` FP32 HTABs upload once; compact per-step boundary conditions and a 40-byte `DwReduceSummary` per Casulli Newton iteration cross PCIe during time stepping. Shown recorded idle-GPU timings at `N = 500k` are from post-fix commit `6fff80f7` under CUDA 12.4.1 (Tables 8 and 10A): `2.02 ms` combined Tier 1 + inner Tier 2 refresh per step and `0.47 ms` per Tier 2 diagonal refresh.

### 3.1 Stage 1 Bitwise-Safe Foundation and Multilevel Nested Dissection (`nd.rs`)

Stage 1 (`63d67147`–`cb8152c0`, merged in PR `#10` at `1dda84d0`) removes baseline CPU bottlenecks without changing default `--rust-mode strict` bitwise outputs:

- **Persistent Workspaces and Memoization:** Reusable `DwWorkspace` and `SweWorkspace` structures eliminate per-step vector allocations. DW adds bit-keyed `StorageMemo` with per-entity `u8` HTAB segment hints (saturating at 255 knots, falling back to binary search above segment 255), `FaceMemo` caches precomputed `R^(2/3)`/`R^(4/3)` powers, and `dw_partial.rs`/`swe_elm/partial.rs` use frontier BFS without full-mesh CSR cloning.
- **Cache Budget and Pure-Rust Nested Dissection** (`nd.rs`): The `spd_reuse` default cache rises from 256 MiB to 1 GiB, and `faer_spd.rs` adds opt-in Nested Dissection (`FAST_UNSTEADY_FAER_ORDERING=nd`). Implemented in zero-dependency Rust (`crates/fast-unsteady-linalg/src/nd.rs`), `nested_dissection` splits disconnected components, applies heavy-edge multilevel coarsening to `|V| <= 96`, computes balanced pseudo-peripheral BFS/GGGP bisections with 2-way edge-cut and Fiduccia–Mattheyses vertex-separator refinement (`BALANCE_FACTOR = 0.54`), orders separator chains by BFS, and orders leaves (`|V| <= 64`) by 64-bit bitmask Halo-Aware Minimum Degree.
- **Contiguous SoA Layout and Deterministic Parallel CPU DW** (`T2`): `MeshSoa` and `HtabSoa` (`soa.rs`) replace nested `Vec<Vec<_>>` structures and bit-pack each `(face, orientation)` entry into 4 bytes. For multi-threaded CPU DW, `LowerOffDiagIndex` (`dw.rs:113-162`) precomputes the strictly-lower symmetric transpose so each cell row accumulates `(P * z)_i` atomically-free in ascending neighbor order. Checked Lean theorem `T2` (`RasFormal.SummationTree.pressureProductParallel_eq`) establishes that the Lean models of `pressure_product_parallel` and serial `pressure_product` execute the same summation tree for arbitrary binary `(+, *)` without assuming associativity (providing fixed-schedule determinism on a given build rather than cross-hardware bit-wise reproducibility via error-free transformations such as Ozaki-scheme CG [@mukunoki2021]). Because the original rectangular-grid test never reached the 4-wide unrolled loop (`dw.rs:1117-1121`), open PR `#19` (`74cc3e06`) adds a bitwise `to_bits()` Rust test exercising row lengths 1–13, hub in-degrees `>= 1000`, and negative-control bucket reversals across 1–16 threads.

### 3.2 Two Distinct Unscaled AMG Solvers and Machine-Checked Equilibration Analysis (`T8`)

#### 3.2.1 Scaled vs. Unscaled Boolean Aggregation Analysis (`T8`)

In high-contrast hydraulic pressure systems (`κ ~ 10^10–10^12`), a tempting strategy to avoid low-precision exponent overflow is to apply symmetric Jacobi equilibration `A_hat = S^(-1/2) A S^(-1/2)` (`S_ii = a_ii`) *before* constructing an unsmoothed boolean aggregation hierarchy [@stuben2001; @notay2010]. While it is sometimes assumed informally that adjacent-cell conductance contrast destroys the M-matrix property of `A_hat` or unconditionally stalls convergence, the machine-checked Wave 2 theorem family `T8` (`RasFormal.ScaledVsUnscaledProp1`, recorded at commit `4b08f665` in the private formal archive) establishes the exact algebraic mechanism—showing that within-aggregate variation of `sqrt(a_ii)`, not inter-aggregate contrast, creates the obstruction.

**Theorem 1 (Scaled vs. Unscaled Boolean Aggregation — Recorded Lean 4** `T8`). Let `A = assemble(K, m)` in `R^(N×N)` be an SPD matrix assembled from symmetric non-negative edge weights `K_ij >= 0` and non-negative nodal masses `m_i >= 0` (combining cell storage and stage-boundary conductances), with `q` in `R^N` satisfying `q_i > 0` and `q_i^2 = A_ii` (`Equilibration`). Let `A_hat = diag(q)^(-1) A diag(q)^(-1)` be the Jacobi-equilibrated operator, and let `P` in `{0, 1}^(N × N_c)` be the unsmoothed boolean prolongation of any partial aggregation `a : {1, ..., N} -> Option {1, ..., N_c}` (allowing unaggregated sentinel cells `a(i) = none`). Then:

- (**a) Near-Kernel Energy and Exact Remedy** (`scaled_assemble_energy`, `scaled_remedy`): The scaled near-kernel vector `q` has `A_hat`-energy equal purely to the total nodal mass, `q^T A_hat q = Σ_{i=1}^N m_i`, and scaling the prolongation to `diag(q) P` recovers the unscaled Galerkin operator identically: `(diag(q) P)^T A_hat (diag(q) P) = P^T A P`.
- (**b) Commutation When Constant on Aggregates** (`scaled_galerkin_of_const`): If `q_i = q_{c,J}` is constant on every aggregate `J` (`a(i) = some J => q_i = q_{c,J}`), then equilibration and boolean coarsening commute identically, `P^T A_hat P = diag(q_c)^(-1) (P^T A P) diag(q_c)^(-1)`, regardless of arbitrarily large conductance contrast *between* aggregates.
- (**c) Within-Aggregate Spread Obstruction** (`weakApprox_lower_bound_assemble`, `weakApproxD_iff_weakApprox_of_unit_diag`, `spread_eq_zero_iff`): Define the within-aggregate spread of `q` as `spread(a, q) := Σ_{J=1}^{N_c} Σ_{i: a(i)=some J} (q_i - q_bar_J)^2 + Σ_{i: a(i)=none} q_i^2`, where `q_bar_J` is the arithmetic mean of `q_i` over aggregate `J`, so `spread(a, q) = 0` if and only if `q_i` is constant on every aggregate and every cell is aggregated (`spread_eq_zero_iff`). Then for every constant `C` in `R` satisfying the weak approximation property `forall v in R^N, exists c in R^{N_c}: ‖v - P c‖_2^2 <= C * (v^T A_hat v)` (which coincides with the diagonal-weighted `D`-norm form because `A_hat_ii = 1`, `scaled_diag`), `spread(a, q) <= C * Σ_{i=1}^N m_i` (Eq. 7). Hence every weak-approximation constant `C` is bounded below by `spread(a, q) / Σ_i m_i`; as an immediate corollary, `C` diverges as total nodal mass vanishes whenever the limiting spread stays strictly positive.
- (**d) M-Matrix Preservation vs. Possible Loss of Weak Diagonal Dominance** (`scaled_posDef`, `scaled_offDiag_nonpos`, `scaled_rowSum_neg`, `obstruction_large`): In general, the equilibrated matrix `A_hat` remains symmetric positive definite with non-positive off-diagonals—it does *not* cease to be an M-matrix—and preserves row-sum signs under constant scaling, whereas it **can lose weak diagonal dominance** when the diagonal varies: `scaled_rowSum_neg` establishes this via an explicit 3-cell existence witness having non-negative unscaled row sums and a negative equilibrated row sum (row-0 sum `-1/3` by direct computation). Furthermore, `obstruction_large` constructs a 3-cell, 2-aggregate system where unscaled `A` satisfies the `D`-norm weak approximation property with `C = 2`, whereas every weak-approximation constant of `A_hat` satisfies `C >= 10^6`.

*Proof sketch.* All parts are machine-checked in `RasFormal.L1_Graph.ScaledVsUnscaledProp1` (private archive commit `4b08f665`). Substituting `v = q` into `v^T A_hat v = 1^T A 1 = Σ_i m_i` yields (a); pulling the aggregate-constant scalar `q_{c,J}` through `P` yields (b); applying the weak approximation inequality to `v = q` and minimizing `‖q - P c‖_2^2` over `c` (attained at the aggregate means `q_bar_J`, `spread_le_coarseDist`) yields Eq. 7.

**Remark 1 (Scope of Theorem 1**, `PaperLib` **Overlap, and Non-Frozen Witness).** Theorem 1 proves a lower bound on the weak-approximation constant `C`, **not** a Lean-verified bound on a two-grid convergence factor (`ρ -> 1`). By standard two-grid theory (Falgout, Vassilevski, and Zikatanov [@falgout2005]; Napov and Notay [@napov2012]), an unbounded weak-approximation constant relative to a diagonal smoother obstructs two-grid convergence, motivating aggregation directly on the *unscaled* FP64 operator `A_0`. Relative to Google DeepMind's `PaperLib` [@deepmind2026formalpapers], `T8` overlaps in algebraic setting while quantifying the exact within-aggregate `sqrt(a_ii)` spread obstruction under Jacobi equilibration. Separately, a non-frozen non-vacuity lemma outside the 207 frozen `Challenge/` statements (`RasFormal/Witness/ScaledVsUnscaledProp1.lean`, `equilibration_witness`) exhibits a concrete instance of part (b) with `10^6×` conductance contrast across an inter-aggregate face and zero within-aggregate spread.

#### 3.2.2 Two Distinct AMG Implementations: CPU (`amg.rs`) vs. GPU (`agmg_plugin.cu`)

The codebase contains **two materially different** unscaled FP64 aggregation AMG implementations contrasted in Table 4: CPU `amg.rs` (Tables 6 and 7) and CUDA `agmg_plugin.cu` (Tables 8–10), which follows the GPU AGMG design lineage of El Haman Abdeselam, Napov, and Notay (2022) [@elhaman2022] while adding CUDA-Graph-valid two-tier frozen-aggregate refreshes for time-marching Casulli DW systems (we do not claim to be the first GPU aggregation-AMG implementation).

**Table 4.** Exact algorithmic comparison of the CPU AMG (`amg.rs`) and GPU CUDA AMG (`agmg_plugin.cu`) implementations.

| Aspect | CPU (`amg.rs`) | GPU (`agmg_plugin.cu`) |
| :--- | :--- | :--- |
| Smoother | 1 symmetric Gauss–Seidel sweep (sequential below `PAR_THRESHOLD = 65,536`; colored parallel above) | Degree-2 Chebyshev on `[0.25, 2.0]` (`cheb2`) or degree-3 4th-kind Chebyshev (`cheb4k3`), row-normalized FP32 or pure FP64 |
| Outer Krylov | `FCG(4)` (`fcg_window = 4`), default `tol = 1e-10` | Adaptive `V-PCG` escalating (sticky) to `K-top2 FCG(1)`; CLI default `tol = 1e-9` (`solver.rs:55`) |
| Pair quality test | None (two-sided strongest negative coupling only) | Harmonic-mean variant `μ_ij <= 4.0` (`β = 0.25`), with relaxed retry (`β = 0.10`, `μ_max = 10.0`) if coarsening is slow |
| Aggregation passes | 2 passes, plus 3rd pass if coarsening ratio is slow | 2 pairwise passes (pass 2 evaluated on intermediate Galerkin matrix) |
| Coarsest cutoff | `n_L <= 256` (dense Cholesky) | `n_L <= 64` (dense Cholesky, exact diagonal, or iterative Chebyshev fallback) |
| K-cycle policy | Every level with coarsening ratio `>= 2.0`, early exit `KCYCLE_T = 0.25` | Levels 1 and 2 only (`kcycle_mask = 0x6`), always 2 inner steps |
| Re-aggregation rule | `last_iters > max(12, 2*base)` or `freeze_steps = 20` | C ABI: `max(25, 2*base)`; VRAM device path: `max(30, 3*max(base, 5))`; plus `freeze_steps = 20` |

#### 3.2.3 Pair-Quality Variant, Smoothers, and Mixed-Precision Mechanics

Three technical points distinguish the GPU plugin (`agmg_plugin.cu`) from textbook descriptions:

1. **Harmonic-Mean Quality Variant and No Inherited Napov–Notay Guarantee:** During each GPU pairwise pass, `single_pairwise_pass` (`agmg_plugin.cu:318-325`) uses Notay's minimum-in-degree queue [@notay2010] with the harmonic-mean quality metric (Eq. 8):

```text
μ_ij = H(a_ii, a_jj) / (w_ij + H(s_i, s_j)) <= μ_max = 4.0,   H(x, y) = x*y / (x + y),   s_i = max(Σ_k A_ik, 0)   (Eq. 8)
```

with strong coupling `β = 0.25`. This is a **variant** of the published Napov–Notay [@napov2012; @napov2017] and Notay [@notay2012] pair-quality formulas (for a 2-node aggregate `A_ij = [[a_ii, -w_ij], [-w_ij, a_jj]]` with `s_i = a_ii - w_ij > 0`, `s_j = a_jj - w_ij > 0`, `D = diag(a_ii, a_jj)`, and `u = (1, -1)^T`, the diagonal-smoother two-grid quality quotient `sup_{v != 0} [v^T D (I - 1 (1^T D 1)^(-1) 1^T D) v] / (v^T A_ij v) = H(a_ii, a_jj) * (u^T A_ij^(-1) u)` evaluates identically to Eq. 8, attained at `v = (s_j, -s_i)^T`). Because pass 2 applies Eq. 8 to the intermediate Galerkin matrix rather than bounding fine-level 4-cell aggregate quality, because slow coarsening triggers a relaxed retry (`β = 0.10`, `μ_max = 10.0`), and because `amg.rs` omits the quality test entirely, **no Napov–Notay guaranteed convergence rate is claimed or inherited**.

2. **Polynomial Smoothers, Spectrum Conditions, and Isolated Dry Cells:** The GPU smoother assumes `λ(D_l^(-1) A_l) subset (0, 2)`. This bound is **conditional** on `A_l` being SPD with non-positive off-diagonals (preserved in exact arithmetic across boolean coarsening by checked `B1`, `RasFormal.GalerkinBridge.EdgeMass`); `agmg_plugin.cu` currently checks only finiteness and positive diagonals at analysis without asserting off-diagonal sign or using its computed Gershgorin row sums to bound `λ_max`. The lower endpoint `0.25` in `cheb2` (`[0.25, 2.0]`) is a heuristic interval chosen without power-iteration setup. In `cheb4k3`, the three inverse weights `w_k^(-1) = 1 - cos(2*k*π / 7)` (`k = 1, 2, 3`: `0.3765101981`, `1.2225209340`, `1.9009688679`) are the plain degree-3 fourth-kind Chebyshev polynomial roots scaled to `λ_max = 2` (not Lottes's separately tabulated optimized V-cycle weights [@lottes2023], and applied here inside a K-cycle rather than a V-cycle). Isolated dry cells (`agg[i] = -1`) are solved in one sweep only by the CPU Gauss–Seidel smoother; on the GPU, diagonal rows incur algebraic error factors of `-0.416` per pre-sweep (`0.173` per cycle) under `cheb2` and `-1/7` (`1/49` per cycle) under `cheb4k3`, so outer Krylov iterations eliminate their residual.
3. **Why Row-Normalized FP32 Smoothing Works—and What** `T6` **Proves**: On levels with `n_l > 512`, the GPU plugin stores **both** the FP64 Galerkin operator `A_l` and a row-normalized FP32 smoother copy `A_tilde_{l,ij} = fl_32(A_{l,ij} / A_{l,ii}) in [-1, 1]` (accounting for the slightly higher VRAM of `MP-SafeF32` over pure FP64 in Tables 8–9). Row normalization avoids FP32 exponent overflow/underflow down to the FP32 subnormal floor (`~10^-38`), but does **not** prevent FP32 diagonal absorption: at `d_i = 10^2` and `a_ii = 10^10`, `d_i / a_ii = 10^-8` falls below FP32 unit roundoff (`~6e-8`). Relatedly, in exact arithmetic, `T6` (`entry_rounding_loses_posDef`) proves that a symmetric matrix within relative `2^-24` entrywise of an unnormalized 2-cell SPD matrix (witness `W = 2^30` with unit nodal masses) is no longer positive definite (the match to IEEE-754 binary32 rounding is checked outside Lean). The shipped mixed-precision scheme works empirically because the FP32 smoother only damps high-frequency error, while **all** residual evaluations `r_l = b_l - A_l x_l`, restrictions, prolongations, K-cycle projections, coarsest dense Cholesky solves (`n_L <= 64`), and Krylov vectors remain in FP64 [@goeddeke2008; @carson2018; @mccormick2021; @tamstorf2021; @higham2022; @tsai2023; @agullo2026]. FP32 rounding makes the default `V-PCG` preconditioner slightly variable inside non-flexible PCG, guarded by true-residual verification and escalation to `FCG(1)` [@notay2000]. Theorem `T6` (`edge_perturb_posDef`, `edge_perturb_energy`) proves that rounding edge weights `K_e` and explicit nodal masses `m_i` separately with relative error `u < 1` preserves SPD at arbitrary contrast; open unmerged PR `#26` (`836ec03d`, `FAST_UNSTEADY_GPU_AMG_BF16=1`) implements this opt-in BF16 edge-weight smoother (off by default), passing all 4 recorded `compute-sanitizer` tools, matching L2 parity on Bald Eagle p18 (`6.10e-5 ft`, `81.693 s`) and Chippewa p02 (`0.0 ft`, `39.939 s`), trimming peak 500k VRAM from `968.0` to `963.2 MiB`, and yielding `-0.88%` to `-3.1%` step-time reductions on 500k VRAM DW (Section 5.5).

**Algorithm 1** (`agmg_plugin.cu`): **Zero-Dependency GPU AGMG-PCG/FCG(1) with** `MP-SafeF32` **and Two-Tier Reuse**

```text
Require: Upper-triangle CSR values u, RHS b, tolerance ε, switch threshold k_sw = 16
1. If hierarchy unbuilt OR steps_since_rebuild >= freeze_steps OR iteration/bad-diagonal guard fired:
     - Build unscaled FP64 double-pairwise hierarchy {A_l, P_l, src_ptr_l, src_idx_l} via Eq. 8
       (relaxed retry β = 0.10, μ_max = 10.0 if slow); select coarsest mode (Cholesky n_L <= 64, diag, or Cheb).
     - Upload FP64 A_l and row-normalized FP32 A_tilde_l; factor coarsest Cholesky in 1 thread block.
     - Capture CUDA Graph for V-cycle + cheb2; capture K-top2 + cheb4k3 lazily upon escalation.
   Else if off-diagonals bitwise unchanged (Casulli inner sweep):
     - Tier 2 (O(N)): Restrict Δd_{l+1} <- P_l^T Δd_l, update touched A_tilde_l rows, refactor coarsest Cholesky.
   Else (new timestep):
     - Tier 1 (O(nnz)): Gather A_{l,k} = Σ_{p in src(k)} A_{l-1,p}, update A_tilde_l, check diag > 0, refactor coarsest.
2. Run FP64 V-PCG up to k_sw iterations (unless sticky K-top2 flag is already set from a prior solve).
3. If not converged and ‖r‖_2^2 > 1e-11 * ‖b‖_2^2: set sticky K-top2 flag; escalate to FP64 FCG(1) (K-top2 + cheb4k3).
4. Compute true residual r = b - A_0 Δz; run up to 4 polish iterations if needed; accept if ‖r‖_2^2 <= 1.05 * ε^2 * ‖b‖_2^2.
5. If not converged after Tier 1 or Tier 2 refresh: trigger one full hierarchy rebuild and re-solve (since 6fff80f7).
```

### 3.3 Two-Tier Casulli Matrix Reuse and Frozen-`P` Caveats (`T1`, `T5`, `B1`)

Because both `amg.rs` and `agmg_plugin.cu` retain all static CSR pattern slots (including zero-weight dry faces), the CSR *sparsity pattern* of `A_0` and every coarse `A_l` remains invariant across advancing wetting fronts:

- **Tier 1 — Cross-Step Frozen-**`P` **Galerkin Refresh**: At build time, `build_galerkin_boolean` records a gather map `(coarse_src_ptr, coarse_src_idx)` mapping each coarse nonzero to its contributing fine slots. Across up to `freeze_steps = 20` timesteps, `refresh_coarse_galerkin_kernel` recomputes `A_l = P_{l-1}^T A_{l-1} P_{l-1}`, updates `A_tilde_l`, checks coarse diagonal positivity (`bad_diag`), and refactors the coarsest Cholesky without atomics or host transfers. In published GPU linear-algebra libraries, the nearest API analogue to Tier 1 is Ginkgo's `Pgm::generate_reuse` [@anzt2022], which retains aggregates and recomputes coarse Galerkin operators; our design pairs that frozen-aggregate step refresh with an atomic-free CSR gather at fixed VRAM addresses and adds a cheaper `O(N)` diagonal-only inner tier below. Checked `B1` (`galerkin_assemble`; `edgeMass_galerkin` under `NonemptyAggregates`) verifies in exact arithmetic that boolean Galerkin coarsening preserves the edge-weight + mass class, with unaggregated-cell couplings entering coarse nodal mass (`unaggregated_coupling_necessary`).
- **Tier 2 — Intra-Step** `O(N)` **Diagonal-Only Refresh**: Across Casulli inner Newton sweeps where `T` is unchanged, checked `T1` (`galerkin_diag_refresh`, `galerkin_refresh_two_level`; `galerkin_refresh_posDef` under `RefreshData`) establishes in exact arithmetic that `P^T (A + diag d) P = P^T A P + diag(P^T d)` (multi-level induction beyond two levels is not mechanized in Lean). Both Tier 1 and Tier 2 update device arrays in place at fixed VRAM addresses so captured CUDA Graphs remain valid without re-capture. Two implementation caveats apply at commit `6fff80f7`: (i) `refresh_diag_coarse_kernel` and CPU `Hierarchy::refresh_diagonals` applied incremental updates without a `bad_diag` positivity check—open unmerged PR `#27` (`d6af9706`) adds a race-free `atomicExch` `bad_diag` guard on `!(d > 0.0) || !isfinite(d)` across both CPU and CUDA Tier-2 kernels with automatic full-rebuild fallback; and (ii) the `newly_nonzero` guard in `agmg_plugin.cu:2545` is dead code because `upper_in_full` is initialized to 1 for all retained slots.
- **Pattern Invariance vs. Hierarchy Validity** (`T5`): Retaining zero-weight CSR slots keeps the *pattern* invariant, not the *coarse space* valid: cells that are dry with zero conductance at build time receive sentinel `agg[i] = -1` (zero row in `P`) and receive no coarse-grid correction after wetting until the next full rebuild. Moreover, build-time pair quality (Eq. 8) is not invariant under storage changes (`T5` `diagonal_only_blowup`). Checked theorem `T5` (`pairMu_le`, `pairMu_sharp`, `codeQuality_le_storage_uniform`) proves the sharp conductance-only uniform bound `μ_ij(D) <= κ_ij := max(t_i, t_j) / w_ij` for all `w_ij > 0`, `d_i, d_j >= 0`, where `t_i = Σ_{k != i} w_ik` (Eq. 9). Open PR `#19` (`74cc3e06`) adds an observe-only CPU diagnostic (`FAST_UNSTEADY_AMG_QUALITY_LOG=1`) logging `κ_ij` over pass-1 pairs (covering first-pass pairs only, not 4-cell aggregates, and implying no convergence rate).

### 3.4 Warp-Interleaved `AoSoA-32` FP32 HTABs and VRAM-Resident 2D DW

To reduce strided DRAM accesses across 30-knot subgrid tables, `dw_vram_engine.cu` packs 32 consecutive entities into warp tiles `g = floor(e / 32)` with lane `l = e mod 32`, storing knot `k` of entity `e` at `idx_AoSoA32(e, k) = (group_base[floor(e / 32)] + k) * 32 + (e mod 32)` (Eq. 10). Matching the CPU engine and HEC-RAS HDF binary32 source tables, HTAB arrays (`V(z)`, `A(z)`, `P(z)`, `n(z)`), cell minimum elevations, surface areas, hydraulic-radius division, and scaled roughness are stored and evaluated in **FP32** (`float`, so 32 warp lanes hitting segment `k` span one 128-byte cache line), while cell stages `z`, discharges `Q_f`, CSR matrix values, residuals, and Krylov vectors use **FP64**. Each entity stores a 1-byte `u8 seg_hint` (saturating at 255 knots, with binary-search fallback). Only compact per-step boundary conditions and a **40-byte** `DwReduceSummary` (three `double`, three `int32_t`, and one `int32_t` padding field, `dw_vram_engine.cu:64-72`) cross PCIe per Newton iteration.

**Algorithm 2** (`dw_vram_engine.cu`): **VRAM-Resident 2D Diffusion Wave Timestep** (`fu_gpu_dw_step`)

```text
Require: Device FP64 state z^n, static AoSoA-32 FP32 HTABs, compact step BCs, (Δt, θ, tol_vol, tol_stage)
1. Phase 1 (Face Forcing): dw_forcing_stage1_kernel (FP32 HTABs, FP64 cbrt(R)^2), compact BC kernels,
   and dw_forcing_stage2_kernel (4-unrolled + reversed-tail FP64 dw_gradient stencil).
2. Phase 2 (Assembly): dw_assemble_kernel (one thread per cell, atomic-free FP64 upper CSR + RHS).
3. Phases 3 & 4 (In-VRAM Casulli Newton Loop):
   Loop:
     - dw_rows_spmv_reduce_kernel + dw_reduce_finalize_kernel: evaluate (V_i, A_i), write A_ii <- A_i + T_ii,
       compute (P * z)_i in identical neighbor order to dw.rs, form r_i, and reduce DwReduceSummary.
     - Copy 40 bytes (DwReduceSummary) D2H via pinned memory; test wet-cell convergence (Eq. 6).
     - If converged: break.
     - Refresh embedded AGMG in VRAM from d_upper_values (Tier 1 on sweep 0, Tier 2 on sweeps > 0; 0 B H2D).
     - Execute Algorithm 1 in VRAM; apply z_i += Δz_i via dw_apply_delta_kernel.
4. Phase 5 (Finish): Evaluate unclamped face discharges, then clamp z_i <- max(z_i, z_{min,i}).
```

Following the dynamic plugin architecture of **OpenSWMM Engine, developed by HydroCouple** [@openswmm6], `crates/fast-unsteady-accel-abi` loads the CUDA plugin via `dlopen`/`LoadLibraryW` with zero CUDA SDK dependencies in the base Rust binary, enforcing a `120 GB/s` bandwidth floor and pre-allocation `MemoryBudget` admission guards (80% / 512 MiB reserve on discrete VRAM; 50% / 4 GiB reserve on unified memory).

---

## 4. GPU Concurrency Postmortem and Verification Lessons

Synthetic 900-cell testing did not catch two real GPU concurrency defects present in historical commit `44d21412` (originally built with `nvcc 12.9`). When host-assembled `--solver gpu-amg` was run on the first real watershed model—Bald Eagle p18 (`Upper 2D Area`, `N = 1,066`, coarsest size `n_c = 47`) built under CUDA 12.4—the run failed with `NaN` at `t = 3,140 s`. Root-cause analysis and kernel audit (`6fff80f7`) exposed two distinct defects:

1. **Back-to-Back Shared-Memory WAR Data Race in** `block_reduce_sum` (`agmg_plugin.cu:496-510`): Independent of compiler version, `block_reduce_sum` stored warp partial sums in a function-static `__shared__` array, synchronized once, and had warp 0 read them. Fused Krylov kernels invoked `block_reduce_sum` two or three times back-to-back; without a second `__syncthreads()` after warp 0's read, warps `> 0` could enter the next call and overwrite `smem[wid]` before warp 0 finished reading. Every GPU measurement at historical commit `44d21412` ran with this race present.
2. `__restrict__` **Contract Violation in** `coarsest_cholesky_factor_kernel` (`agmg_plugin.cu:1037-1104`): Marking cross-thread output parameters (`L_row`, `L_col`, `inv_diag`) as `__restrict__` follows C/C++ `restrict` semantics (ISO C11 §6.7.3.1) and emits LLVM `noalias`, promising the compiler that no other thread aliases or modifies that storage during the function [@cudaProgGuide; @llvmLangRef]. Under that broken contract, `nvcc 12.4`/`cicc` legally PRE-hoisted non-thread-0 global loads of `inv_diag[k]` above `__syncthreads()`, causing warps `>= 1` (triggered whenever `n_c >= 34`) to read uninitialized or stale VRAM values. This was a contract violation in our source that `nvcc 12.4` exploited and `nvcc 12.9` did not—not a compiler bug.

**Fixes and Recorded Hardware Verification Matrix (Minimum Validated Toolkit: CUDA 12.4.1).** Public commit `6fff80f7` (and post-hygiene merge `ab9d56c8`) added the trailing `__syncthreads()` in `block_reduce_sum`; removed `__restrict__` from all three cross-thread output pointers (`L_row`, `L_col`, `inv_diag`) and broadcast `inv_k` through `__shared__ s_inv_k` (and `y[j]` through `__shared__ s_vec[0]` in `sb_coarsest_solve`); replaced the fixed `1e-15` pivot floor with the proportional floor `max(1e-15 * abs(a_kk^(0)), 1e-30)` matching CPU `DenseCholesky`; added `isfinite()` guards across Krylov and K-cycle scalars; extended diagonal-refresh non-convergence rebuild fallback to both host and device paths (`agmg_plugin.cu:2728, 3061`); and added multi-warp regression `Test 3b` in `test_c_abi.cpp` (`n_c >= 34` and `n_c = 400 > 256`). On the recorded idle Linux GTX 1660 Ti host (CUDA 12.4.1 `V12.4.131`, NVIDIA Compute Sanitizer `2024.1.1.0 build 34043715`, `sm_75`; privately archived logs `02_ptx_audit.log` and `03_sanitizer_*.log`):

- **PTX Audit Across All Four GPU Commits** (`6fff80f7`, **PR** `#24` `c76b8c6d`, **PR** `#26` `836ec03d`, **PR** `#27` `d6af9706`): Both standalone `nvcc -ptx -O3 -std=c++17 -arch=sm_75` and `cuobjdump -ptx libfast_unsteady_gpu_agmg.so` report identical `coarsest_cholesky_factor_kernel` counts (5 `bar.sync`, 23 `ld.global`, 13 `st.global`) with **0 hoisted** `ld.global` **instructions before the first** `bar.sync`, with `ld.shared.f64` emitted after `bar.sync 0` (establishing CTA-scope memory ordering under the PTX memory consistency model [@lustig2019ptx]). File-wide `atom.add.f64` is 0 on all four builds; file-wide `red.add.f64` is 8 on `6fff80f7`/PR `#26`/PR `#27` and **0 on PR** `#24`.
- **27 Clean Sanitizer Invocations Across Four Tools (Recorded Idle-GPU Runs)**: Across all five build configurations (`6fff80f7`, PR `#24` `c76b8c6d`, PR `#26` BF16 OFF/ON `836ec03d`, and PR `#27` `d6af9706`), all four NVIDIA Compute Sanitizer tools [@computeSanitizer] (`memcheck`, `initcheck`, `synccheck`, and `racecheck --racecheck-report all`) passed with **exit 0, 0 errors, 0 shared-memory hazards, and 0 warnings** on a comprehensive kernel suite (`verify_all_kernels_san`, `5 × 4 = 20` tool invocations: 900-cell 12-step DW parity + 5-step strict volume conservation, multi-warp coarse Cholesky `N = 1,089`/`n_c >= 34` and `N = 400`/`n_c = 400 > 256`, `64 × 64` modes 0–3 across `V-PCG`/`K-top2` × `MP-SafeF32`/FP64/BF16 + Galerkin refresh, and `64 × 64` 15-step full-VRAM DW), plus `7` additional large-case invocations on unmodified 500k `test_dw_vram` under `synccheck` (all 5 configs, 30–33 s each) and `memcheck` (`6fff80f7` and PR `#27`, 126 s each)—totaling 27 clean sanitizer invocations across four tools. Because `racecheck` instruments shared memory only, global-memory barrier safety rests on PTX inspection and `memcheck`/`initcheck`.

**Deterministic Two-Pass GPU Reductions (Open Unmerged PR** `#24`, **Commit** `c76b8c6d`). At commit `6fff80f7`, five Krylov dot-product/norm kernels combined block partial sums via `atomicAdd` on `double` (8 `red.add.f64` PTX instructions), causing run-to-run drift across identical invocations: repeated Bald Eagle p18 runs differed on 75 of 202 HDF result datasets (127/202 identical; Krylov iterations 657,215 vs. 657,186). Open PR `#24` replaces `atomicAdd` with a fixed-schedule deterministic two-pass reduction (`sum_block_partials_kernel`, reducing `red.add.f64` to **0**), achieving **202/202 bit-identical HDF datasets** (0 differing; identical 657,237 Krylov iterations) on Bald Eagle p18, **84/84 bit-identical HDF datasets** (0 differing; identical 373,594 Krylov iterations) on Chippewa p02 DW, and **3/3 identical FNV-1a64 final-state hashes** on 500k VRAM DW (`b9bbfb224b3b498d` at `1e-6`, `545b26f21f220eb4` at `1e-9`) while passing all four recorded `compute-sanitizer` tools cleanly. This provides fixed-schedule single-GPU determinism on a given build, not cross-hardware CPU/GPU bit-wise reproducibility via Ozaki-scheme CG [@mukunoki2021].

---

## 5. Empirical Evaluation

Sections 5.1–5.7 retain the v1 results. Section 5.8 uses an independent release build, native baseline and timing population.

### 5.1 Hardware Testbeds and Recorded-Run Provenance

After the concurrency repairs at `6fff80f7`, the archived GTX 1660 Ti campaign recorded 27 clean sanitizer invocations across four tools. Section 4 describes their coverage.

All 2026-12-09 CPU and idle-GPU measurements in Tables 5–11 were collected on a single unified Linux host from clean detached Git worktrees (`dirty: false`) and archived privately in 50 SHA-256-hashed raw run logs plus 19 internal evidence records (not yet publicly posted):

- **Linux GTX 1660 Ti Host (Primary Unified Testbed, Recorded Idle-GPU Runs in Tables 5–11):** Debian 13, 11th Gen Intel Core i9-11900K (8 vCPU, AVX-512), NVIDIA GeForce GTX 1660 Ti (`sm_75` Turing, 24 SMs, 6,144 MiB GDDR6 at `288.0 GB/s` theoretical peak, 1:32 FP64), Driver `610.43.02`, CUDA `12.4.1` (`V12.4.131`), NVIDIA Compute Sanitizer `2024.1.1.0 build 34043715`, `rustc 1.99.1`. Before and after the recorded GPU timing suite, `nvidia-smi` recorded **0% GPU utilization**, **1 MiB / 6,144 MiB VRAM**, **0 compute processes**, and **0 active GPU queue jobs**. Tested public commits: `6fff80f7` (baseline concurrency fix; identical kernel/solver logic in post-hygiene merge `ab9d56c8`), open PR `#24` (`c76b8c6d`), open PR `#26` (`836ec03d`), open PR `#27` (`d6af9706`), and open PR `#21` (`9c58ec15`).
- **Historical Windows Workstations (Table 3 and Shelved Section 5.7):** Published baseline Table 3 (`docs/benchmarks/2026-12-04-thread-scaling.md` on public `main`) used an 8-core Intel Xeon W-1370P workstation; the shelved exploratory prototypes in Section 5.7 used an 8-core Intel Core i9-11900KF (64 GB DDR4-3200, `~44 GB/s` STREAM) and an NVIDIA Quadro P2200 (`sm_61`, 5 GiB GDDR5X at `200.2 GB/s`).

### 5.2 Real-Plan Parity Against One-Core HEC-RAS 7.0.2

The solver and qualification labels in this section apply to v1. See Section 5.8 for the released paths. The host-assembled solver passed L2 on six active DW cases with no CPU fallbacks or wet/dry disagreements.

Table 5 consolidates the committed CPU AMG real-plan qualification results against one-core Windows HEC-RAS 7.0.2 (`origin/main:equivalence/cpu-amg.json`, PRs `#12`, `#14`, `#15`, and `#18`) alongside the recorded idle-GPU host-assembled `--solver gpu-amg` runs across **six active Diffusion Wave cases (L2-qualified), one observational SWE-ELM case (not qualified), and two zero-solve controls over 5 HEC-RAS 7.0.2 plan files** (`--threads 1 --solver gpu-amg`, `FAST_UNSTEADY_GPU_AMG_MIN_N=0`, CLI default `tol = 1e-9`) and the full-VRAM `FAST_UNSTEADY_GPU_DW_VRAM=force` check.

**Table 5.** Real-plan comparisons against one-core HEC-RAS 7.0.2. Rows 1–6: committed public CPU AMG (`origin/main:equivalence/cpu-amg.json`, 1 thread). Rows 7–21: recorded idle-GPU host-assembled `--solver gpu-amg` (`MIN_N=0`, `tol = 1e-9`, Linux GTX 1660 Ti, CUDA 12.4.1; raw logs archived privately) across six active Diffusion Wave cases, one observational SWE-ELM case (not qualified), and two zero-solve controls, plus the full-VRAM Chippewa p02 fail-closed rejection.

| Plan (Route) | Solver / Build | Verdict | Wall (s) | Max abs(ΔWSE) (ft) | Max Rel. Q | Solves (Dense / FB) | Wet/Dry & Notes |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | :--- |
| Chippewa p02 DW (sed. off) | CPU `amg` (`main`) | L2 | — | 0.00e0 | 5.90e-8 | 24,972 (1 dense) | Qualified (`cpu-amg.json`) |
| Bald Eagle p18 DW (no br.) | CPU `amg` (`main`) | L2 | 185.65* | 6.10e-5 | 9.10e-7 | 39,361 (694 dense) | Qualified (`cpu-amg.json`) |
| Bald Eagle p19 DW (no br.) | CPU `amg` (`main`) | L2 | — | 6.10e-5 | 9.21e-13 | 22,076 (590 dense) | Qualified (`cpu-amg.json`) |
| Muncie p03 act./i3/i3t DW | CPU `amg` (`main`) | L2 | — | 6.10e-5 | 0.00e0 | 6,029–23,715 | Qualified (`cpu-amg.json`) |
| Bald Eagle p19 SWE-ELM | CPU `amg` (`main`) | L2 | — | 6.59e-3 | 4.18e-7 | 65,147 (39,791 d.) | Refused on `main` (PR `#18`) |
| **Chippewa p02 SWE-ELM** | **CPU** `amg` (`main`) | **FAIL** | — | **0.3712** | **4.43e-3** | **120,141** | **195 w/d; Refused** (`#18`) |
| Bald Eagle p18 DW | GPU `6fff80f7` r1 / r2 | L2 | 81.42 / 81.50 | 6.10e-5 | 3.67e-6 | 39,361 (0 FB) | 0/3.83M w/d; 127/202 rep. |
| Bald Eagle p18 DW | GPU PR `#24` r1 / r2 | L2 | 82.61 / 82.81 | 6.10e-5 | 9.10e-7 | 39,361 (0 FB) | **202/202 bit-identical** (`+1.5%`) |
| Bald Eagle p18 DW | GPU PR `#26` BF16 ON | L2 | 81.69 | 6.10e-5 | 9.10e-7 | 39,361 (0 FB) | 0/3.83M w/d; 659,762 it |
| Bald Eagle p18 DW | GPU PR `#27` hybrid | L2 | 81.23 | 6.10e-5 | 2.02e-6 | 39,361 (0 FB) | 0/3.83M w/d; 657,284 it |
| Chippewa p02 DW | GPU `6fff80f7` hybrid | L2 | 40.02 | **0.0** | 5.90e-8 | 24,972 (0 FB) | 0/578k w/d; 58/84 vs 7.0.2 |
| Chippewa p02 DW | GPU PR `#24` r1 / r2 | L2 | 41.03 / 41.09 | **0.0** | 5.90e-8 | 24,972 (0 FB) | **84/84 bit-identical** (`+2.5%`) |
| Chippewa p02 DW | GPU PR `#26` BF16 ON | L2 | 39.94 | **0.0** | 2.95e-8 | 24,972 (0 FB) | 0/578k w/d; 60/84 vs 7.0.2 |
| Chippewa p02 DW | GPU PR `#27` hybrid | L2 | 39.82 | **0.0** | 5.90e-8 | 24,972 (0 FB) | 0/578k w/d; 373,594 it |
| **Chippewa p02 DW** | `VRAM=force` (`6fff80f7` / `#24`) | **REFUSED** | 39.77 | — | — | *refused (exit 3)* | `vram_dw.rs:499` **bug†** |
| Bald Eagle p19 DW | GPU `6fff80f7` / `#24` / `#27` | L2 | 49.17–49.84 | 6.10e-5 | <= 1.11e-7 | 22,076 (0 FB) | 0/1.49M w/d; base 1.09e-10 |
| Muncie p03 active DW | GPU `6fff80f7` / `#24` | L2 | 17.38 / 17.67 | 6.10e-5 | 1.47e-7 | 6,029 (0 FB) | 0/1.56M w/d; `VRAM` -> hyb. |
| Muncie p03 i3 DW | GPU `6fff80f7` hybrid | L2 | 17.25 | 1.10e-3 | 1.81e-4 | 6,030 (0 FB) | 0/1.56M w/d; `VRAM` -> hyb. |
| Muncie p03 i3 tight DW | GPU `6fff80f7` hybrid | L2 | 55.01 | 4.94e-3 | 1.81e-4 | 23,730 (0 FB) | 0/1.56M w/d; `VRAM` -> hyb. |
| Muncie p03 & p04 DW (2) | GPU `6fff80f7` hybrid | L1 | 3.63 / 3.61 | 0.0 | 0.0 | 0 (0 FB) | 2D inactive (zero-solve ctrl) |
| Bald Eagle p19 SWE-ELM | GPU `6fff80f7` hybrid | L2 | 75.63 | 1.83e-3 | 2.98e-7 | 65,161 (0 FB) | 0/1.49M w/d (obs. only) |

*Notes:* `*` Bald Eagle p18 CPU `amg` wall time (`185.65 s`, `2.28×` slower than GPU-AMG `81.42 s`) was recorded on the same Linux host. `†` Forcing full-VRAM DW (`FAST_UNSTEADY_GPU_DW_VRAM=force`) on Chippewa p02 fails closed (`route.solve_rejected`, exit 3) due to `vram_dw.rs:499`; on Bald Eagle p19 and Muncie p03*, `VRAM=force` detects unsupported plan features and cleanly delegates to host-assembled GPU-AMG (`vram_dw_steps = 0`, L2 PASS). Committed `origin/main:equivalence/cpu-amg.json` combines 2026-12-08 sweep rows (`c860c215`) with Muncie correctness/timing and dense-solve rows (`5e0890d3` / `bdc187cc`).

Three critical caveats govern Table 5:

1. **SWE-ELM Refusal Policy (PRs** `#15` **and** `#18`) **and GPU-Branch Status**: On Chippewa p02 SWE-ELM (sediment off), CPU AMG failed L2 with `0.3712 ft` max `abs(ΔWSE)`, `0.443%` max relative discharge difference, 195 wet/dry cell disagreements, and `0.833 acre-ft` volume error (vs. `0.284 acre-ft` for both HEC-RAS 7.0.2 and the default solver, which matches HEC-RAS at L1). PR `#18` (`30b0549b`) therefore enforces fail-closed refusal (`solver.amg_route_unqualified`, exit code 3) for `--solver amg` on all 2D SWE-ELM routes on `main`. However, `feat/p06-gpu-dw-amg` (`6fff80f7` / `ab9d56c8` / `ec34af5`) predates PR `#18` and carries no SWE-ELM refusal on either `--solver amg` or `--solver gpu-amg`. Section 1.1 describes the release policy. Although host-assembled `--solver gpu-amg` ran unrefused and achieved an observational L2 pass on Bald Eagle p19 SWE-ELM (`65,161` GPU solves, `0` CPU fallbacks, `1.83e-3 ft` max `abs(ΔWSE)`, `2.98e-7` max rel. `Q`, `0 / 1,489,087` wet/dry diffs), v1 AMG qualification covered only 2D DW.
2. **Setup Rebuild Ratio, Muncie i3 GPU Gap, and Large-Mesh Parallel Smoother:** In the 2026-12-08 CPU sweep, CPU AMG triggered full hierarchy setup on 62%–98% of DW solves (26,535/39,361 on Bald Eagle p18 DW; 13,637/22,076 on p19 DW; 24,581/24,972 on Chippewa p02 DW). On Muncie p03 i3 and i3 tight DW, host-assembled `--solver gpu-amg` stays within the `0.01 ft` L2 budget (`1.10e-3` and `4.94e-3 ft`, max rel. `Q = 1.81e-4`), but is `18×` and `81×` larger in stage error than committed CPU AMG on those same two cases (`6.10e-5 ft`, rel. `Q = 0.0` in `equivalence/cpu-amg.json`), potentially reflecting the looser CLI default GPU tolerance (`tol = 1e-9`) and mixed-precision smoother on tighter inner-iteration controls. Additionally, all qualified real plans in Table 5 have `N < 65,536`, so the CPU colored parallel smoother (`PAR_THRESHOLD = 65,536`) has been verified bitwise deterministic on synthetic grids (`99,856` and `499,849` rows) but has not yet been qualified for L2 parity on a `> 65,536`-cell real plan.
3. **Host-Assembled** `--solver gpu-amg` (**Six Active DW Cases, One Observational SWE-ELM Case, and Two Zero-Solve Controls) vs. Full-VRAM** `dw_vram_engine.cu` (**Chippewa p02 Fail-Closed Rejection)**: Host-assembled `--solver gpu-amg` passes L2 across all **six active Diffusion Wave cases** (plus **one observational SWE-ELM case, which is not qualified**, and **two zero-solve 2D-inactive controls** over 5 plan files) with 0 CPU fallbacks and 0 wet/dry disagreements across `6fff80f7`, PR `#24`, PR `#26` BF16 ON, and PR `#27` (including `0.0 ft` max WSE difference on Chippewa p02 DW and `2.28×` faster wall time than 1-thread CPU AMG on Bald Eagle p18: `81.42 s` vs. `185.65 s`). **By contrast**, forcing the full-VRAM DW engine (`FAST_UNSTEADY_GPU_DW_VRAM=force`) on Chippewa p02 DW **fails closed** (`exit = 3`, `route.solve_rejected`) after `39.774 s` with `"2d_diffusion_wave: fixed-step 2D output received variable computation steps"` on both `6fff80f7` and PR `#24`. Root cause in `crates/fast-unsteady-2d/src/model/vram_dw.rs:499`: at `t = 0` following warmup, `vram_dw.rs` records `last_step_seconds` (`setup.warm_step_seconds`) into the fixed-step output cadence check instead of `base` (as `model.rs:963` does). The v1 team therefore limited the resident engine to synthetic and unit tests. Section 1.1 describes the fix and Section 5.8 reports real-plan results.

### 5.3 CPU Direct Ordering (`spd_scaling`) and CPU AMG (`amg_scaling`, `dw_step_bench`)

The CPU and GPU step benchmarks used different synthetic problems, so their times cannot establish a matched speedup. Tables 8 and 9 also use a different matrix generator from the CPU study.

Table 6 reports recorded timings on the unified Linux testbed (Intel Core i9-11900K, 8 vCPU, Rust `1.99.1`, commit `6fff80f7`; privately archived log `08_cpu_amg_scaling.log`) comparing `faer-amd`, `faer-nd` (`nd.rs`), and pure-Rust CPU `AmgSpdSolver` (`amg.rs`, `tol = 1e-10`).

**Table 6.** Recorded unified Linux host (Intel Core i9-11900K, 8 vCPU, `6fff80f7`) CPU scaling on randomly numbered 2D 5-point synthetic DW pressure systems (`tol = 1e-10` for CPU AMG; relative residuals `2.5–2.7e-16` for `faer` and `7.8e-14–3.3e-13` for AMG).

| Cells N (upper nnz) | `faer-amd` ref.+sol (ms) | `faer-nd` ref.+sol (ms) | `L_nnz` (M) ND vs. AMD | `amg-1t` gal / diag (ms) | `amg-8t` gal+sol (ms) | `amg-8t` diag+sol (ms) | AMG `C_op` (lvls / it) |
| :--- | ---: | ---: | :---: | ---: | ---: | ---: | :---: |
| 10,000 (29,800) | 4.44 | 4.81 | 0.238 vs. 0.213 | 2.19 / 1.92 | 2.17 | 1.93 | 1.443 (4 / 3) |
| 50,176 (150,080) | 35.42 | 28.39 | 1.945 vs. 2.034 | 10.53 / 9.30 | 10.62 | 9.41 | 1.452 (5 / 3) |
| 99,856 (298,936) | 163.92 | 107.61 | 4.254 vs. 4.514 | 23.01 / 20.43 | 26.83 | 15.52 | 1.456 (6 / 3) |
| 250,000 (749,000) | 928.64 | 494.26 | 11.617 vs. 13.218 | 72.17 / 64.30 | 50.63 | 38.44 | 1.456 (7 / 3) |
| **499,849 (1,498,133)** | **2,509.33** | **1,387.70** | **25.00 vs. 28.96** | **155.93 / 136.64** | **93.12** | **75.74** | **1.456 (7 / 3)** |

Key CPU observations from Table 6:

- **AMD to ND Crossover:** `nd.rs` crosses over AMD between 10k and 50k cells, reaching `1.52×` speedup at 100k (`107.61 ms` vs. `163.92 ms`) and `1.81×` at 500k (`1,387.70 ms` vs. `2,509.33 ms`, reducing factor nonzeros from `28.96M` to `25.00M`). Empirical slopes from 10k to 500k are `~N^1.62` for `faer-amd` and `~N^1.45` for `faer-nd`.
- **Well-Conditioned vs. High-Contrast CPU AMG:** On the strongly diagonally dominant `amg_scaling` 5-point matrix (3 FCG iterations to `1e-10`), `amg-8t` diagonal-refresh + solve runs in `75.74 ms` (`18.3×` faster than `faer-nd`). On 10-step perturbed off-diagonals at `N = 499,849` (`amg-8t`), frozen-`P` Galerkin refresh drops per-step median time from `423.59 ms` (`368.21 ms` setup + `55.38 ms` solve) to `92.36 ms` (`27.00 ms` setup + `65.36 ms` solve), a `4.59×` **speedup** (10-step sum `4,196.0 ms -> 925.3 ms`). **By contrast, on the Rust-generated high-contrast 500k synthetic matrix in** `amg_scaling.rs` (`generate_kt0b_500k`: `N = 500,000`, `6.31e10×` contrast, 10.1% dry, uniformly distributed background cell areas `2500 * (0.75 + 0.5u)` with sliver/channel/fringe/dry zone overrides, `tol = 1e-10`), pure-Rust CPU AMG requires 45 iters on 1 thread (`214.8 ms` setup + `2,366.0 ms` solve, `max abs(Δz) = 4.26e-8 ft`; inner diag refresh `6.58 ms` + `2,123.3 ms` in 41 iters) and 46 iters on 8 threads (`240.7 ms` setup + `1,701.4 ms` solve, `max abs(Δz) = 6.75e-8 ft`). Thus, 8-thread CPU AMG on `generate_kt0b_500k` (`1,701.4 ms`) takes longer than single-thread direct `faer-nd` does on the well-conditioned `499,849`-cell 5-point grid (`1,387.70 ms`; two different matrices). Note that `generate_kt0b_500k` in `amg_scaling.rs` draws background cell areas from a uniform distribution (with zone overrides) via Rust's PRNG, whereas `dw_500k.bin` in GPU Table 8 (`167.99 ms` at `tol = 1e-10`; `61.49 ms` at `1e-6`) comes from `gen_dw_matrix.py` (PR `#29`) drawing background cell areas from a lognormal distribution (with similar zone overrides) via NumPy's PRNG; accordingly, the CPU (`1,701.4 ms`) and GPU (`167.99 ms`) 500k high-contrast solve times are for **similar-size but non-identical matrices** and do **not** establish a matched-matrix CPU-to-GPU speedup ratio.

Table 7 reports recorded same-host 10-step 500k-cell (`800 × 625`, `1,001,425` faces) CPU 2D DW step timings (`dw_step_bench.rs`, `Δt = 10 s`, `θ = 1.0`, `tol_AMG = 1e-10`, 34 Casulli iterations across 11 steps; privately archived log `08_cpu_dw_step_bench.log`). Enabling 8-core Rayon reduces non-solve time from `125.86 ms` to `75.13 ms` (`1.68×`), and combining 8-core execution with frozen-`P` Galerkin refresh (`freeze = 20`) reduces total median step time from `3,886.63 ms` to `1,658.26 ms` (`2.34×`) with `max abs(WSE_8t - WSE_1t) = 1.46e-12 ft` (total AMG iterations across 34 Casulli solves: 549–705). Although the full-VRAM GPU DW prototype was timed on the same machine in Section 5.5 (`82.864 ms/step` at `tol = 1e-9` and `57.690 ms/step` at `1e-6` in public `test_dw_vram.cpp`; `91.521 ms/step` at `tol = 1e-10` in the unpublished Table 10B sweep driver), `dw_step_bench.rs` and `test_dw_vram.cpp` **solve different synthetic 500k problems**—differing in terrain slope, channel width, and bank height, initial wet area (`~90%` of rows seeded wet on CPU vs. `~53%` of cells on GPU), and boundary/forcing setup (distributed cell source with no stage or flow boundaries on CPU vs. channel flux inflow with downstream stage and normal-depth boundaries and a different Newton budget on GPU)—so the CPU and GPU step times are reported separately and **are not a like-for-like speedup**.

**Table 7.** Recorded unified Linux host (Intel Core i9-11900K, 8 vCPU, `6fff80f7`) 500k-cell CPU 2D DW full-step benchmark (`dw_step_bench`, 10 warm steps after cold step 0, `tol_AMG = 1e-10`, 34 Casulli iterations, 10 Galerkin refreshes, 23 inner diagonal refreshes).

| Configuration | Cold (ms) | Forcing (ms) | DW Non-Solve (ms) | AMG (ms) | Step (ms) | Spd vs. 1t | Max abs(ΔWSE) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| 1t + AMG-1t (`freeze=0`) | 1,849.0 | 53.73 | 72.13 | 3,762.60 | 3,886.63 | 1.00× | ref. |
| 1t + AMG-1t (`freeze=20`) | 1,830.5 | 54.60 | 72.80 | 2,072.60 | 2,199.55 | 1.77× | 1.29e-12 ft |
| 8t + AMG-8t (`freeze=0`) | 1,401.9 | 22.67 | 51.19 | 3,346.27 | 3,420.40 | 1.14× | — |
| **8t + AMG-8t** (`freeze=20`) | **1,436.5** | **22.89** | **52.24** | **1,584.07** | **1,658.26** | **2.34×** | **1.46e-12 ft** |

### 5.4 GPU Linear Solver Evaluation (Recorded Post-Fix `6fff80f7` Idle-GPU Results)

Tables 8 and 9 report recorded idle-GPU measurements collected on the Linux GTX 1660 Ti host under CUDA 12.4.1 (`V12.4.131`, medians of 5 runs; raw logs archived privately). **Driver and ABI provenance:** all post-fix `6fff80f7` AGMG rows in Tables 8 and 9 called `6fff80f7`**'s public C ABI** (`libfast_unsteady_gpu_agmg.so`) through an **unpublished C ABI benchmark sweep driver** (privately archived logs `07_table7_*.log`, not committed on any public branch or PR), paired with `kt0b_cusparse_pcg` for the `cuSPARSE` baseline rows. By contrast, unmodified public `test_c_abi` (`crates/fast-unsteady-gpu-dw-cuda/cuda/test_c_abi.cpp:570-578` at `6fff80f7`/`ab9d56c8`, log `04_test_c_abi_base_6fff80f.log`) runs only its hard-coded `std_dw` checks, `dw_500k.bin` single solves at `adapt 1e-8`, `adapt 1e-9`, and `K-top2 1e-9`, and the 10-step perturbed Galerkin refresh runs reported below Table 9—it does **not** run the Table 8 `V-PCG 1e-6`, `K-top2 1e-6`/`1e-8`/`1e-10` (`167.99 ms`), or Pure FP64 (`252.45 ms`) sweep rows or the full Table 9 matrix sweep, which are therefore labeled as privately recorded and not rerunnable from unmodified `test_c_abi`. At `6fff80f7` (and `ab9d56c8`), the auxiliary drivers `gen_dw_matrix.py`, `kt0b_cusparse_pcg.cu`, and standalone pre-`6fff80f7` `kt0b_cuda_agmg.cu` were unpublished private scripts (subsequently staged in unmerged open PR `#29` at earlier commit `02f211aa`, v1 head `973eb50a`, while the generated `dw_500k.bin` file with SHA-256 prefix `2e8aa6b5...` and the 50 raw logs remain privately archived). Table 8 compares CUDA AGMG against author-written FP64 CG, Jacobi-PCG, and IC(0)-PCG drivers built on `cuSPARSE 12.4.1` primitives on `dw_500k.bin` (`N = 500,000`, `nnz = 2,295,676`, 10.1% dry, `κ >= 4.89e10`; `cuSPARSE 12.4.1` SpMV roofline: FP64 `0.217 ms` [`173.3 GB/s`, 60.2% of peak], FP32 `0.125 ms` [`194.4 GB/s`, 67.5%]). No third-party GPU AMG library (such as AmgX [@naumov2015], BoomerAMG [@henson2002], AMGCL [@demidov2019], Ginkgo [@anzt2022], or GPU AGMG [@elhaman2022]) was benchmarked.

**Table 8.** Recorded idle Linux GTX 1660 Ti host (CUDA 12.4.1, post-fix `6fff80f7` via public C ABI called by an unpublished C ABI sweep driver—not unmodified `test_c_abi`—medians of 5 runs; raw logs archived privately) on `dw_500k.bin` (`N = 500,000`, `nnz = 2,295,676`, `κ >= 4.89e10`, `C_op = 1.520`, 8 levels). Baselines are author-written PCG drivers using `cuSPARSE 12.4.1` primitives, compared at equal relative 2-norm residual rather than equal stage error.

| Solver & Precision | Tol | VRAM (MiB) | Cold Iters | Solve (ms) | Diag Ref. (ms) | True ‖r‖ / ‖b‖ | Max abs(Δx) (ft) | L2(Δx) (ft) | Ratio (eq. res.) vs. Jac / IC(0) |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `cuSPARSE` Eq. Jac-PCG (FP64) | 1e-6 | 54.0 | 1,858 | 815.49 | — | 8.55e-7 | 2.15e-3 | — | 1.0× / 6.0× |
| `cuSPARSE` Raw CG (FP64) | 1e-6 | 54.0 | 2,000* | 870.72 | — | 5.89e-6 | 3.50e-1 | — | Stagnated |
| `cuSPARSE` Eq. IC(0)-PCG (FP64) | 1e-6 | 212.0 | 295 | 4,907.92 | — | 6.92e-7 | 1.46e-4 | — | 0.17× / 1.0× |
| `6fff80f7` `V-PCG` (`MP-SafeF32`) | 1e-6 | 185.0 | 50 | 84.94 | 0.463 | 7.80e-7 | 1.08e-3 | 1.25e-5 | 9.6× / 57.8× |
| `6fff80f7` `K-top2 cheb4k3` (`MP-SafeF32`) | 1e-6 | 191.5 | 15 | 61.49 | 0.467 | 8.03e-7 | 9.90e-4 | 1.24e-5 | 13.3× / 79.8× |
| `6fff80f7` `K-top2 cheb4k3` (FP64) | 1e-6 | 170.4 | 15 | 92.44 | 0.342 | 8.03e-7 | 9.90e-4 | 1.24e-5 | 8.8× / 53.1× (1.503× MP) |
| `6fff80f7` `K-top2 cheb4k3` (`MP-SafeF32`) | 1e-8 | 191.5 | 27 | 110.56 | 0.469 | 7.21e-9 | 2.21e-5 | 2.85e-7 | 1.504× vs. FP64† |
| `6fff80f7` `K-top2 cheb4k3` (`MP-SafeF32`) | 1e-10 | 191.5 | 41 | 167.99 | 0.468 | 6.77e-11 | 1.20e-6 | 1.10e-8 | 1.503× vs. FP64† |

*Notes:* `*` Raw CG stagnated at 2,000 iterations (`0.350 ft` max error). IC(0)-PCG attains tighter max error (`1.46e-4 ft`) than AGMG at `1e-6` (`9.90e-4 ft`). `†` Pure FP64 `6fff80f7` `K-top2 cheb4k3` timings in the same privately recorded C ABI sweep: `166.30 ms` (`1e-8`, `1.504×`) and `252.45 ms` (`1e-10`, `1.503×`). On a similar-size but non-identical 500k high-contrast matrix generated in Rust (`amg_scaling.rs` `generate_kt0b_500k`, uniformly distributed background cell areas with zone overrides vs. `gen_dw_matrix.py` NumPy lognormal background with zone overrides), same-host 8t CPU AMG solved to `1e-10` in `1,701.4 ms` (not an identical-matrix speedup).

**Table 9.** Recorded idle Linux GTX 1660 Ti host (CUDA 12.4.1, post-fix `6fff80f7` via public C ABI called by an unpublished C ABI sweep driver—not unmodified `test_c_abi`—medians of 5 runs; raw logs archived privately) structured 5-point 2D DW scaling (`10^4×` contrast, 100k / 500k / 1M).

| Grid (N, Lvls, `C_op`) | Cycle & Precision | Tol | Setup (ms) | VRAM (MiB) | Cold Iters | Solve (ms) | Diag Ref. (ms) | Max abs(Δx) (ft) |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100k (320 × 313, 7, 1.488) | `V-PCG (MP-SafeF32)` | 1e-6 | 41.85 | 37.3 | 13 | **6.52** | 0.214 | 4.94e-6 |
| 100k (320 × 313, 7, 1.488) | `V-PCG (FP64)` | 1e-6 | 38.86 | 33.0 | 13 | 8.01 | 0.181 | 4.94e-6 |
| 100k (320 × 313, 7, 1.488) | `K-top2 (MP-SafeF32)` | 1e-6 | 43.41 | 38.5 | 7 | 9.48 | 0.215 | 6.37e-6 |
| 100k (320 × 313, 7, 1.488) | `V-PCG (MP-SafeF32)` | 1e-9 | 43.39 | 37.3 | 21 | 10.53 | 0.216 | 3.96e-9 |
| 500k (800 × 625, 8, 1.487) | `V-PCG (MP-SafeF32)` | 1e-6 | 253.02 | 186.0 | 13 | **23.41** | 0.499 | 6.39e-6 |
| 500k (800 × 625, 8, 1.487) | `V-PCG (FP64)` | 1e-6 | 244.22 | 164.8 | 13 | 31.43 | 0.333 | 6.39e-6 |
| 500k (800 × 625, 8, 1.487) | `K-top2 (MP-SafeF32)` | 1e-6 | 250.25 | 192.3 | 7 | 27.50 | 0.443 | 9.16e-6 |
| 500k (800 × 625, 8, 1.487) | `V-PCG (MP-SafeF32)` | 1e-9 | 238.42 | 186.0 | 22 | 36.88 | 0.448 | 5.07e-9 |
| 1M (1000 × 1000, 9, 1.487) | `V-PCG (MP-SafeF32)` | 1e-6 | 530.27 | 372.1 | 13 | **41.15** | 0.778 | 9.89e-6 |
| 1M (1000 × 1000, 9, 1.487) | `V-PCG (FP64)` | 1e-6 | 525.38 | 329.7 | 13 | 60.11 | 0.549 | 9.89e-6 |
| 1M (1000 × 1000, 9, 1.487) | `K-top2 (MP-SafeF32)` | 1e-6 | 524.17 | 384.6 | 7 | 50.08 | 0.778 | 7.20e-6 |
| 1M (1000 × 1000, 9, 1.487) | `V-PCG (MP-SafeF32)` | 1e-9 | 547.63 | 372.1 | 22 | 69.48 | 0.782 | 6.07e-9 |

*Unmodified* `test_c_abi` *10-Step Perturbed Off-Diagonal GPU Galerkin Refresh (recorded idle-GPU log* `04_test_c_abi_base_6fff80f.log`): On `std_dw_500k` (`1e-6` / `1e-9`, `192.3 MiB`), 10/10 GPU refreshes succeeded with median H2D+refresh `4.225 / 4.203 ms` and solve `21.87 / 38.48 ms` (total `26.09 / 42.68 ms`, `13.2 / 22.8` avg iters, `max abs(Δx) = 8.75e-6 / 7.78e-9 ft`). On `dw_500k.bin` (`adapt` `1e-8` / `K-top2` `1e-9`, `191.5 MiB`), 10/10 GPU refreshes succeeded with median H2D+refresh `4.242 / 4.244 ms` and solve `114.36 / 138.86 ms` (total `118.61 / 143.10 ms`, `27.8 / 34.3` avg iters, `max abs(Δx) = 2.25e-5 / 5.12e-6 ft`).

Four caveats accompany Tables 8 and 9:

1. **Stopping-Rule Error Control at High** `κ`: At `κ ≈ 4.89e10` and `tol = 1e-6`, the standard relative-residual bound `κ * tol ≈ 5e4` is vacuous; the measured single-solve max error of `9.90e-4 ft` consumes roughly one-tenth of a `0.01 ft` L2 parity budget in a single solve (tightening to `2.21e-5 ft` at `1e-8` and `1.20e-6 ft` at `1e-10`, consistent with the CLI default `tol = 1e-9`). Moreover, Table 8 compares baselines at equal 2-norm residual rather than equal max error (IC(0)-PCG attains `1.46e-4 ft` vs. `9.90e-4 ft` for AGMG at `1e-6`). Note also that `T3`'s `volume_error_le_residual` gives a condition-number-free *sufficient* bound on global volume defect from the full wet+dry residual, establishing neither necessity nor a stage-error bound.
2. **Empirical Single-Decade Scaling (Not Proven** `O(1)`): Table 9 exhibits constant iteration counts (13 cold iters for `V-PCG` and 7 for `K-top2` at `tol = 1e-6`; 21–22 at `tol = 1e-9`) across one decade (`100k–1M` cells, 7–9 levels, `C_op = 1.487–1.488`) on structured 5-point quadrilateral grids with `10^4×` contrast. Neither V-cycles nor top-2 K-cycles on unsmoothed aggregation carry a theoretical level-independence proof [@notay2008], and extended scaling from 10k to 10M cells on unstructured sliver meshes with a Jacobi-PCG control remains future work.
3. **Mixed-Precision Observation:** Across the post-fix Pure FP64 vs. `MP-SafeF32` comparisons on `dw_500k.bin` and `std_dw_NxM` (Tables 8–9), `MP-SafeF32` matched pure FP64 iteration counts and max errors while running `1.23×` (100k), `1.34×` (500k), `1.46×` (1M), and `1.503×–1.504×` (`dw_500k.bin`) faster, using `~12%–13%` more VRAM to store both FP64 `A_l` and FP32 `A_tilde_l`.
4. **Optional Hardware Nsight Compute** (`ncu`) **Profiling**: Direct hardware `ncu` DRAM-traffic counters on `dw_vram_engine.cu` and `agmg_plugin.cu` kernels remain optional future profiling.

### 5.5 VRAM-Resident 2D DW Verification, Recorded Idle-GPU Timings, Matched-Tolerance Sweep, and 200-Step Dry-Start Analysis

**Synthetic 900-Cell In-Harness Verification** (`test_dw_vram.cpp`). Across all 6 tested build/precision configurations (`6fff80f7`, PR `#24`, PR `#26` BF16 OFF/ON/Pure FP64, and PR `#27`; privately archived logs `04_test_dw_vram_*.log`), `dw_vram_engine.cu` passes Test 1 (`30 × 30 = 900`-cell wetting-front mesh against the author-written in-harness FP64 CPU banded-Cholesky reference), Test 2 (`MemoryBudget` rejection at a 64 MiB cap), and Test 3 (500k 10-step wetting front, 10/10 Galerkin-reused, 3.00 avg. Newton iters/step):

- *12-step parity run* (`tol_AGMG = 1e-11`, `tol_vol = tol_stage = 0.005 ft`): `max abs(ΔWSE) = 6.821e-13 ft` on `6fff80f7`, PR `#24`, PR `#26` BF16 OFF, and PR `#27` (`<= 3.126e-13 ft` across three runs on PR `#26` BF16 ON; `4.832e-13 ft` on PR `#26` Pure FP64).
- *Separate 5-step tight-conservation run* (`tol_vol = tol_stage = 1e-11`, `tol_AGMG = 1e-13`, up to 40 Newton iters, `test_dw_vram.cpp:898-943`): maximum relative volume error `3.386e-14` on `6fff80f7`/PR `#24`/PR `#27` (`4.671e-14` on PR `#26` BF16 ON; `2.570e-14` on Pure FP64). At normal volume tolerance (`0.005 ft`), volume error is bounded only to the nonlinear residual tolerance (and dry-cell residual terms per `T3`), not `1e-14`.

**500k-Cell Recorded Idle-GPU Timings, Matched-Tolerance Sweep, and Honest 200-Step Dry-Start Slowdown.** Tables 10A, 10B, and 10C consolidate three recorded idle-GPU suites on the Linux GTX 1660 Ti host (CUDA 12.4.1, 30-knot `AoSoA-32`; raw logs archived privately): (10A) unmodified public 10-step `test_dw_vram.cpp` (`tol in {1e-6, 1e-9}` only) medians of 3 runs across all 6 configurations, (10B) a matched-tolerance sweep `tol in {1e-6, 1e-8, 1e-9, 1e-10}` calling `fu_gpu_dw_*` against each build's own `1e-10` final stage, and (10C) 200-step long runs (`tol = 1e-9`, `freeze_steps = 20`) comparing `~53%` pre-wet (`28.0%` central channel band + `25.0%` shallow ponding, matching `test_dw_vram.cpp:1116-1130`) versus pure dry-start (`0%` initial wet) with directly instrumented host rebuild cost. **Unpublished-driver disclosure:** the C ABI harness drivers that executed Table 10B (including the `91.521 ms/step` `1e-10` row) and Table 10C (the 200-step pre-wet and `2.19×` dry-start runs) are **not published on any public branch or open pull request**, so Tables 10B and 10C cannot be rerun from public code (public `test_dw_vram.cpp` runs 10 steps at `1e-6` and `1e-9` only). Three findings stand out:

1. **Major Negative Finding —** `2.19×` **Dry-Start Wetting-Front Slowdown (Table 10C, Unpublished 200-Step Driver)**: Across 201 total executed steps (cold step 0, included in total wall time and the 201-step mean denominator, plus 200 subsequent steps classified into rebuild vs. Galerkin columns) on the `~53%` pre-wet mesh (`53% -> 60.3%` wet, `301,291` wet cells), `6fff80f7` averages `111.57 ms/step` (`22.425 s` total over 201 steps; 9 post-step-0 rebuild steps with directly instrumented isolated `refresh_ms = 113.33 ms` and wall median `214.91 ms`; 191 Galerkin steps at `104.00 ms` wall / `2.05 ms` refresh; avg. 3.00 Newton / 55.4 Krylov iters; PR `#26` BF16 ON trims this by `-3.1%` to `108.09 ms/step`, `966.7 MiB`). **On a pure dry-start advancing wetting front** (`0% -> 13.4%` **wet**, `67,026` **wet cells)**, newly wetted cells outside the frozen aggregate hierarchy (`agg[i] = -1` at the previous rebuild) receive no coarse-grid correction until the next rebuild, inflating Newton iterations from **3.00 to 4.03** and Krylov iterations from **55.4 to 132.0**. Consequently, in this unpublished 200-step driver (not on any public branch or PR and not rerunnable from public code), Galerkin-reused steps become *slower* (`256.79 ms`) than rebuild steps (`184.22 ms`, isolated `refresh_ms = 47.10 ms`), raising the amortized mean to `244.65 ms/step` (`2.19×` **slower than pre-wet**; `247.18 ms/step` **on PR** `#24`). Adaptive wetting-front-triggered rebuilds (shorter than `freeze_steps = 20`) are therefore a priority follow-up hypothesis to test for dry-start dam-break fronts (only a fixed cadence was measured here).
2. **Matched-Tolerance Accuracy vs. Speed (Table 10B):** Across `tol in {1e-6, 1e-8, 1e-9, 1e-10}` on the 500k 10-step pre-wet mesh, all four builds maintain identical nonlinear Newton counts (30 solves across 10 steps) and steady Krylov progression (`350 -> 474 -> 540 -> 602` iters; `475` for BF16 at `1e-8`), with steady medians rising from `57.933 ms` (`1e-6`) to `74.849 ms` (`1e-8`), `83.243 ms` (`1e-9`), and `91.521 ms` (`1e-10`) on `6fff80f7`. Accumulated 10-step `max abs(ΔWSE)` against `1e-10` stays `<= 5.82e-12 ft` (logged max `5.812e-12 ft`) across all builds, with max residual depth `1.954e-4 ft` and max global volume residual `5.53e-8`–`1.90e-7 ft³`.
3. **PR** `#24` **Determinism, PR** `#26` **BF16, and PR** `#27` **Console Hygiene (Table 10A)**: Deterministic two-pass reductions (PR `#24`) add only `+0.67%` (`1e-6`) / `+0.79%` (`1e-9`) while producing 3/3 identical FNV-1a64 final-state hashes (`b9bbfb224b3b498d` / `545b26f21f220eb4`). Opt-in `T6` BF16 edge weights (PR `#26`) beat `MP-SafeF32` by `-0.88%` (`57.181 ms`) at `1e-6` and `-1.56%` (`81.574 ms`) at `1e-9` while saving `4.8 MiB` VRAM (`963.2` vs. `968.0 MiB`; pure FP64 is `+26.0%`–`+27.4%` slower at `72.716` / `105.575 ms`). Note transparently that public `test_dw_vram.cpp:1078-1085` at `6fff80f7` (and `ab9d56c8`) still prints legacy retracted comparison constants and datacenter GPU projections superseded by this paper's tables; open PR `#27` (`d6af9706`) removes those stdout lines (verified 0 occurrences in the PR `#27` run log) while matching `6fff80f7` within `0.07%` (medians `57.678` / `82.923 ms`) and passing 32/32 `linalg` unit/integration tests. Because each Krylov iteration synchronizes with the host (`agmg_plugin.cu:2246-2252`), we report only measured GTX 1660 Ti timings without bandwidth-scaled projections.

**Table 10A.** Recorded idle Linux GTX 1660 Ti host (CUDA 12.4.1, 500k cells, `1,001,425` faces, 30-knot `AoSoA-32`) unmodified 10-step `test_dw_vram` (`~53%` pre-wet, 3-run medians; zero rebuilds inside 10-step median; raw logs archived privately).

| Build / Mode | Tol | Upload (ms) | Cold 0 (ms) | Steady Med. (ms/step) | Forc. (ms) | Assem. (ms) | Refr. (ms) | Rows (ms) | Solve (ms) | Fin. (ms) | VRAM (MiB) |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `base` (`6fff80f7`) | 1e-6 | 332.9 | 159.7 | **57.690** | 1.047 | 0.416 | 2.018 | 2.385 | 51.012 | 0.122 | 968.0 |
| `base` (`6fff80f7`) | 1e-9 | 342.6 | 176.8 | **82.864** | 1.047 | 0.415 | 2.016 | 2.391 | 76.205 | 0.122 | 968.0 |
| PR `#24` (`c76b8c6d`)* | 1e-6 | 337.7 | 160.9 | 58.075 (+0.67%) | 1.047 | 0.416 | 2.012 | 2.383 | 51.394 | 0.122 | 968.0 |
| PR `#24` (`c76b8c6d`)* | 1e-9 | 349.6 | 182.6 | 83.523 (+0.79%) | 1.048 | 0.416 | 2.012 | 2.390 | 76.858 | 0.122 | 968.0 |
| PR `#26` BF16 OFF | 1e-6 | 336.8 | 164.3 | 57.652 (-0.07%) | 1.047 | 0.416 | 2.016 | 2.388 | 50.985 | 0.122 | 968.0 |
| PR `#26` BF16 OFF | 1e-9 | 343.0 | 175.9 | 82.968 (+0.13%) | 1.047 | 0.416 | 2.016 | 2.388 | 76.290 | 0.122 | 968.0 |
| PR `#26` BF16 ON | 1e-6 | 350.1 | 156.5 | 57.181 (-0.88%) | 1.047 | 0.416 | 3.154 | 2.391 | 49.386 | 0.122 | **963.2** |
| PR `#26` BF16 ON | 1e-9 | 344.7 | 171.7 | 81.574 (-1.56%) | 1.050 | 0.416 | 3.161 | 2.394 | 73.790 | 0.122 | **963.2** |
| PR `#26` Pure FP64 | 1e-6 | 333.5 | 168.6 | 72.716 (+26.0%) | 1.048 | 0.416 | 1.964 | 2.390 | 66.106 | 0.121 | 949.5 |
| PR `#26` Pure FP64 | 1e-9 | 331.9 | 197.8 | 105.575 (+27.4%) | 1.046 | 0.416 | 1.966 | 2.391 | 98.945 | 0.122 | 949.5 |
| PR `#27` (`d6af9706`) | 1e-6 | 343.9 | 172.3 | 57.678 (-0.02%) | 1.047 | 0.416 | 2.036 | 2.390 | 51.005 | 0.121 | 968.0 |
| PR `#27` (`d6af9706`) | 1e-9 | 358.8 | 182.6 | 82.923 (+0.07%) | 1.047 | 0.416 | 2.030 | 2.388 | 76.244 | 0.122 | 968.0 |

*Note:* `*` PR `#24` achieves 3/3 identical repeat-run FNV-1a64 hashes (`b9bbfb224b3b498d` at `1e-6`, `545b26f21f220eb4` at `1e-9`). Independent per-phase medians sum to `~0.7 ms` less than total step time due to uninstrumented host dispatch / 40 B D2H summary copy and median non-additivity.

**Table 10B.** Recorded matched-tolerance sweep calling the public C ABI (`tol in {1e-6, 1e-8, 1e-9, 1e-10}`, 10 steps, `~53%` pre-wet; the sweep driver is not published on any public branch or PR and these figures cannot be rerun from public code; raw logs archived privately).

| Build | Tol | Cold 0 (ms) | Steady Med. (ms/step) | 10-Step N / K | Solve (ms) | Max abs(ΔWSE) (ft) | L2(ΔWSE) (ft) | Max Res. Depth (ft) | Vol Res. (ft³) |
| :--- | :---: | ---: | ---: | :---: | ---: | ---: | ---: | ---: | ---: |
| `base` (`6fff80f7`) | 1e-6 | 167.9 | **57.933** | 30 / 350 | 51.205 | 4.647e-12 | 2.668e-13 | 1.954e-4 | 1.309e-7 |
| `base` (`6fff80f7`) | 1e-8 | 181.3 | **74.849** | 30 / 474 | 68.161 | 8.242e-13 | 6.365e-14 | 1.954e-4 | 8.781e-8 |
| `base` (`6fff80f7`) | 1e-9 | 181.3 | **83.243** | 30 / 540 | 76.548 | 6.395e-13 | 6.252e-14 | 1.954e-4 | 6.782e-8 |
| `base` (`6fff80f7`) | 1e-10 | 185.4 | **91.521** | 30 / 602 | 84.848 | 0 (ref) | 0 (ref) | 1.954e-4 | 9.733e-8 |
| PR `#24` (`c76b8c6d`) | 1e-6 / 1e-9 / 1e-10 | 161.5–188.9 | 58.26 / 83.73 / 92.19 | 30 / 350–602 | 51.57–85.52 | <= 4.377e-12 | <= 2.634e-13 | 1.954e-4 | <= 1.139e-7 |
| PR `#26` BF16 ON | 1e-6 / 1e-9 / 1e-10 | 162.6–181.1 | 57.32 / 81.79 / 90.19 | 30 / 350–602 | 49.50–82.32 | <= 5.812e-12 | <= 2.654e-13 | 1.954e-4 | <= 1.901e-7 |
| PR `#27` (`d6af9706`) | 1e-6 / 1e-9 / 1e-10 | 161.6–186.1 | 57.87 / 83.24 / 91.53 | 30 / 350–602 | 51.18–84.84 | <= 4.420e-12 | <= 2.606e-13 | 1.954e-4 | <= 1.129e-7 |

*Note:* Table 10B `1e-8` steady medians for PR `#24`, PR `#26` BF16 ON, and PR `#27` are `75.207`, `73.801`, and `74.827 ms/step`, respectively.

**Table 10C.** Recorded 201-step long runs (cold step 0 included in `Total` and `Mean`, plus 200 subsequent classified rebuild/Galerkin steps; `tol = 1e-9`, `freeze_steps = 20`) contrasting `~53% -> 60.3%` pre-wet vs. `0% -> 13.4%` pure dry-start with directly instrumented rebuild `refresh_ms` (the 200-step driver is not published on any public branch or PR and these figures cannot be rerun from public code; raw logs archived privately).

| Build & Initial State | Final Wet | Total (s) | Mean (ms/step) | Median (ms/step) | Rebuilds (Cnt / Wall / `refresh_ms`) | Galerkin (Cnt / Wall / `refresh_ms`) | Avg. Newton / Krylov | VRAM (MiB) |
| :--- | ---: | ---: | ---: | ---: | :---: | :---: | :---: | ---: |
| `base` (`6fff80f7`) Pre-Wet | 60.3% | 22.425 | **111.57** | 104.01 | 9 / 214.91 / **113.33 ms** | 191 / 104.00 / 2.05 ms | 3.00 / 55.4 | 971.5 |
| `base` (`6fff80f7`) **Dry-Start (0%)** | **13.4%** | **49.174** | **244.65 (2.19×)** | **243.14** | 12 / 184.22 / **47.10 ms** | 188 / **256.79** / 1.28 ms | **4.03 / 132.0** | 944.9 |
| PR `#24` (`c76b8c6d`) Pre-Wet | 60.3% | 22.631 | 112.59 | 104.87 | 9 / 213.34 / 113.52 ms | 191 / 104.73 / 2.05 ms | 3.00 / 55.5 | 971.6 |
| PR `#24` (`c76b8c6d`) Dry-Start (0%) | 13.4% | 49.683 | 247.18 | 246.31 | 12 / 187.47 / 46.64 ms | 188 / 260.54 / 1.28 ms | 4.03 / 131.9 | 944.9 |
| PR `#26` BF16 ON Pre-Wet | 60.3% | 21.726 | **108.09 (-3.1%)** | 101.88 | 9 / 205.66 / 109.17 ms | 191 / 101.85 / 3.20 ms | 3.00 / 55.5 | 966.7 |

### 5.6 Safeguarded Inexact Newton Prototype (`T10`, Open Unmerged PR `#21`) and Strict Volume Mode (PR `#28`)

Because inexact Newton iterations controlled by relative linear-residual forcing terms [@eisenstat1996] can overshoot on piecewise-linear storage curves and break the Brugnano–Casulli supersolution invariant, Wave 2 theorem `T10` (`RasFormal.SafeguardedInexactNewton`) analyzes a safeguarded update in exact arithmetic. Let `r(z) := b - V(z) - T z` denote the nonlinear residual of Eq. 3, and let `d_hat` be any trial linear correction with linear residual `e = (diag p(z) + T) d_hat - r(z)`. Under `SafeguardData` (one-sided storage slopes, non-positive off-diagonals of `T`, and a supersolution state `z`) together with a valid lift—which exists whenever every Newton row sum `p_i(z_i) + Σ_j T_ij` is strictly positive (`exists_min_lift`, `liftRate_pos_of_checked`), and can otherwise fail to exist (`no_valid_lift`)—computing the uniform lift (Eq. 11):

```text
a = max(0, max_i [ -e_i / (p_i(z_i) + Σ_j T_ij) ])                                      (Eq. 11)
```

(dividing by the Newton row sum, *not* the acceptance area `max(A_i, 0.1 * A_{cell,i})`) and applying `d_hat + a * 1` on the first solve from a start at or above every cell invert (`z^(0) >= z_min`, `first_step_lift_super`; clipping on step 0 can fail, `first_step_clip_fails`) and `min(d_hat + a * 1, 0)` on subsequent solves (`safeguard_super`) restores the supersolution invariant after an inexact solve. Convergence (`safeguarded_tendsto_solution`) additionally requires a uniform lower bound on the iterates, bounded storage slopes, and vanishing linear residuals along accepted steps; both halves of the safeguard are necessary (`clip_only_fails`, `lift_only_fails`), and stalls remain possible (`stall_possible`).

Open unmerged PR `#21` (`9c58ec15`, opt-in `FAST_UNSTEADY_NEWTON_SAFEGUARD=1` on CPU DW only; off by default, incorporating eight implementation choices beyond the exact `T10` specification) passes **10/10** `dw_safeguard::*` unit tests, verifying opt-in activation, minimal uniform lift, monotone supersolution preservation on synthetic inexact Newton, and iteration-cap stall handling. However, both synthetic loose-tolerance tests and **recorded real-plan CPU AMG checks** (Table 11; raw logs archived privately) demonstrate empirically why `T10` must remain strictly opt-in:

- **Synthetic Loose-Tolerance Regression:** On the `30 × 30`, 12-step synthetic AMG-vs-`faer` test (reported in PR `#21`), safeguard ON matches `faer` to `1.6e-13 ft` at default `tol = 1e-10` (29/46 solves lifted), but at loose `tol = 1e-4` is *less* accurate than unsafeguarded (`1.8e-4 ft` vs. `2.7e-10 ft`) because approaching monotonically from above terminates earlier inside the `0.005 ft` acceptance tolerance.
- **Negative Finding — Real-Plan L2 Failure on** `Computations/Max Water Surface`: On real HEC-RAS 7.0.2 plans (`--threads 1 --solver amg`), Bald Eagle p18 with safeguard OFF passes L2 in `185.65 s` (`max abs(ΔWSE) = 6.10e-5 ft`). Enabling `FAST_UNSTEADY_NEWTON_SAFEGUARD=1` runs cleanly with 0 restarts, 0 fallbacks, 0 stalls, 0 wet/dry disagreements, tiny physical lifts (`~1e-11` to `3.3e-10`), and matching discharge (`max rel Q = 9.10e-7` on Bald Eagle p18, `5.90e-8` on Chippewa p02), **yet FAILS L2 parity** (`not at parity`) **on both plans**: `max abs(ΔWSE) = 177.44 ft` on Bald Eagle p18 (`BaldEagleCr/Computations/Max Water Surface`, with `20,778 / 21,075` + `17,884 / 17,889` solves lifted and `124,763 + 12,850` clipped cells) and `1.963 ft` on Chippewa p02 (`Perimeter 1/Computations/Max Water Surface`, `24,971 / 24,971` solves lifted, 0 clipped cells). The root cause of the isolated `Computations/Max Water Surface` discrepancy under tiny lifts and matching discharge is not yet diagnosed; empirically, keeping `T10` default-OFF is mandatory for HEC-RAS parity.

**Table 11.** Opt-in `T10` uniform-lift safeguard evaluation (open unmerged PR `#21`, commit `9c58ec15`). Rows 1–4: synthetic `30 × 30`, 12-step CPU DW (reported in PR `#21`). Rows 5–7: recorded real-plan CPU AMG checks (`--threads 1 --solver amg`; raw logs archived privately).

| Case / AMG Tolerance | Safeguard | Solves Lifted | Max Lift | Max abs(ΔWSE) (ft) | Verdict / Notes |
| :--- | :---: | ---: | ---: | ---: | :--- |
| Synthetic 30 × 30 (`1e-10`) | Off | — | — | 1.4e-13 | vs. `faer` (PR `#21`) |
| Synthetic 30 × 30 (`1e-10`) | On | 29 / 46 | 1.7e-10 | 1.6e-13 | vs. `faer` (PR `#21`) |
| Synthetic 30 × 30 (`1e-4`) | Off | — | — | 2.7e-10 | vs. `faer` (PR `#21`) |
| Synthetic 30 × 30 (`1e-4`) | On | 42 / 42 | 3.7e-4 | 1.8e-4 | Less accurate at loose tolerance |
| Bald Eagle p18 DW (CPU `amg`) | Off | — | — | 6.10e-5 | **L2 PASS** (`185.65 s`, 0 w/d) |
| **Bald Eagle p18 DW (CPU** `amg`) | **On** | 38,662 / 38,964* | 3.292e-10 | **177.44** | **L2 FAIL** (`Computations/Max WSE`†) |
| **Chippewa p02 DW (CPU** `amg`) | **On** | 24,971 / 24,971 | 1.226e-10 | **1.963** | **L2 FAIL** (`Computations/Max WSE`†) |

*Notes:* `*` Bald Eagle p18: `BaldEagleCr` 20,778/21,075 lifted (`124,763` clipped, max lift `3.292e-10`) + `Upper 2D Area` 17,884/17,889 lifted (`12,850` clipped, `1.247e-11`). `†` Both real-plan safeguard-ON runs had 0 restarts/fallbacks/stalls, 0 wet/dry diffs, and matching rel. `Q` (`9.10e-7` / `5.90e-8`), yet failed L2 on `Computations/Max Water Surface`.

**Opt-In Strict Volume Conservation Mode** (`T3` + `T7`, **Open Unmerged PR** `#28`). Open unmerged PR `#28` (`96ccaec6`, gated on `FAST_UNSTEADY_STRICT_VOLUME=1`) implements an opt-in strict mass-conservation mode for CPU full-grid and partial-grid DW (`dw.rs`, `dw_partial.rs`), combining zero sub-invert storage tangents (`slope = 0.0`), dry-cell residual inclusion across all physical cells in Eq. 6, and a positive diagonal safeguard applied exclusively to isolated dry cells and completely-dry disconnected components. On the PR `#19` two-cell drying test (reported in PR `#28`, 159/159 workspace unit tests passing; no separate raw log in the 50-log GPU archive), `FAST_UNSTEADY_STRICT_VOLUME=1` eliminates the volume defect from `+1,026.654 ft³` (13 solves) to `+0.000 ft³` (2 solves) at `w = 1000` and from `+375.518 ft³` (18 solves) to `+0.000 ft³` (3 solves) at `w = 3000` (`-5.457e-12 ft³` in 2 solves at `w = 100`), while keeping default-off output bit-identical. Because strict mode intentionally alters iteration counts and accepted stages on drying steps, it is outside HEC-RAS 7.0.2 parity; GPU VRAM support is deferred.

### 5.7 Shelved Non-Parity Exploratory Prototypes (`P05-A` and `P08`)

Two non-parity (`<= 0.10 ft` smooth-floodplain exploratory target) prototypes reside on separate branches off the main parity line:

- `P05-A` **CPU Spatial IMEX** (`feat/stage2-cpu-spatial-imex`, `d47b541` / `b5edf6d`): Couples explicit Local-Inertial updates on 97.7% of cells with an implicit Casulli patch on 2.3% (`11,312`) sliver cells. On the historical Windows workstation (`imex_bench`, 500k cells, `Δt = 2 s`; recorded in draft commit `cabc602` without a committed raw stdout log), 8-core Spatial IMEX ran in `37.96 ms/step` vs. DW-AMD (`993.58 ms`) and DW-ND (`848.71 ms`), with `0.0893 ft` synthetic `max abs(ΔWSE)`. Subsequent audit uncovered negative-volume limiter failures under leaking circulations (`-521.8 ft³`) and negative sinks (`-9,000 ft³`), remediated in open unmerged PR `#22` (`894554d7`).
- `P08` **Cross-Vendor** `wgpu` **Explicit Local-Inertial** (`feat/stage3-wgpu-gpu-explicit`, `509a245`): Uses Hilbert renumbering, `AoSoA-32` HTABs, de Almeida inertial stabilization [@dealmeida2012], and 64-bit fixed-point (`Fixed64`, quantum `2^-16 ft³`) volumes to avoid WGSL contraction drift. Subsequent audit identified quantization/clamp water-creation edge cases on overdrawn cells, remediated via single-quantization integer face transfers with sub-quantum remainder carry in open unmerged PR `#23` (`4d936258`; Quadro P2200 Vulkan 500k step `1.48 ms` with limiter on vs. `1.35 ms` base, `672 MiB` VRAM, paired with open PR `#30` `ddf9e289`).

Both prototypes remain shelved off the main parity branch because changing the governing equations from semi-implicit DW to explicit LIA/IMEX introduces `0.07–0.09+ ft` synthetic WSE differences, outside the `0.01 ft` L2 parity tier.

### 5.8 Release `v0.7.0` Quiet-Cloud Full-VRAM GPU and CPU Evaluation

**Single-plan comparison.** Stage C ran one process at a time on each machine. Native Linux HEC-RAS 7.0.2 and the published CPU executable ran on OCI VM.Standard.E5.Flex with physical core pinning. The release used `faer` for DW and Jacobi-PCG for SWE-ELM. Lambda ran `--solver gpu-amg-vram` from the same tag on A10 and A100 SXM4. We include only default-policy `corpus` runs on each GPU. Here `swe` and `elm` denote SWE-ELM. The [case dictionary](https://github.com/gpt-cmdr/floodproofs/blob/ac9c43277f5b6c25ceeb17c053a806b74dc47c8f/papers/multi_storm_ensemble_batched_engine/data/README.md) identifies the model, equation, step and duration in each key. The A10 covers the full 3.4k to 5.37M DW range. The A100 SXM4 subset starts at 18,066 cells. The smaller Chippewa case uses SWE-ELM.

**Table 12A. Whole-process wall time and time ratio.** Each engine entry gives wall seconds followed by the ratio of native time to engine time. Values below unity mean the engine took longer. Native and CPU values are means of the available repeats at eight requested cores. Bald Eagle p19 DW and Muncie DW reported four CPU threads. Each GPU entry is a single run with four host threads. A dash means no corresponding run. CPU ratios use unrounded means. GPU ratios use the published native means rounded to milliseconds. The [timing extract](https://github.com/gpt-cmdr/floodproofs/blob/ac9c43277f5b6c25ceeb17c053a806b74dc47c8f/papers/multi_storm_ensemble_batched_engine/data/single_storm.csv) gives repeat counts and the other CPU core settings. The DW times use explicit `faer` runs, matching the shipped default. No alternate solver or kernel-only timing enters the ratios.

| Case | Cells | Native s | CPU s / ratio | A10 s / ratio | A100 SXM4 s / ratio |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `be19-dw-3d` | 3,439 | 12.509 | 14.764 / 0.847× | 31.576 / 0.40× | — |
| `mun-dw-1s-60m` | 7,257 | 7.471 | 2.618 / 2.854× | 5.174 / 1.44× | — |
| `be06-dw-5d` | 18,066 | 155.042 | 122.260 / 1.268× | 160.715 / 0.96× | 143.746 / 1.08× |
| `tuo-dw-1s-60m` | 25,462 | 15.210 | 6.901 / 2.204× | 10.033 / 1.52× | — |
| `kz-dw-10s-6h` | 48,124 | 90.335 | 45.306 / 1.994× | 68.745 / 1.31× | — |
| `wa2-dw-2s-60m` | 138,005 | 93.008 | 73.264 / 1.269× | 17.250 / 5.39× | — |
| `upgu3-dw-60s-3h` | 292,677 | 29.142 | 11.658 / 2.500× | 4.574 / 6.37× | 4.722 / 6.17× |
| `mid-dw-60s-4h` | 507,853 | 601.425 | 322.727 / 1.864× | 106.796 / 5.63× | 85.854 / 7.01× |
| `egb-dw-30s-10m` | 1,133,288 | 165.822 | 18.970 / 8.741× | 11.789 / 14.07× | 9.630 / 17.22× |
| `cum-dw-30s-3h` | 1,511,766 | 111.041 | 35.649 / 3.115× | 14.750 / 7.53× | 15.440 / 7.19× |
| `guad-dw-20m` | 5,365,818 | 500.926 | 147.716 / 3.391× | 59.794 / 8.38× | 66.323 / 7.55× |
| `guad-dw-20m-nodeidx1`† | 5,365,818 | 884.918 | 149.540 / 5.918× | 63.602 / 13.91× | 64.528 / 13.71× |
| `chip-p02-elm-20s-6h` | 354 | 0.536 | 0.364 / 1.474× | 2.469 / 0.22× | — |
| `mun-swe-1s-60m` | 7,257 | 7.723 | 2.969 / 2.601× | 9.282 / 0.83× | — |
| `tuo-swe-02s-60m` | 25,462 | 76.210 | 35.273 / 2.161× | 47.454 / 1.61× | — |
| `kz-swe-2s-30m` | 48,124 | 346.173 | 218.122 / 1.587× | 118.439 / 2.92× | 80.792 / 4.28× |
| `be01-swe-5s-1h` | 87,039 | 26.911 | 12.259 / 2.195× | 16.148 / 1.67× | — |
| `be01-swe-5s-72h` | 87,039 | 2602.916 | 1283.255 / 2.028× | — | — |
| `wa2-swe-t06-2s-10m` | 138,005 | 41.609 | 14.896 / 2.793× | 7.130 / 5.84× | — |
| `upgu3-swe-2s-3h` | 292,677 | 437.231 | 194.997 / 2.242× | 90.274 / 4.84× | 66.992 / 6.53× |
| `mid-swe-2s-36m` | 507,853 | 398.120 | 147.300 / 2.703× | 50.929 / 7.82× | 36.023 / 11.05× |
| `gal-swe-1s-6m` | 533,639 | 157.654 | 42.865 / 3.678× | 16.150 / 9.76× | 12.285 / 12.83× |
| `egb-swe-t06-1s-10m` | 1,133,288 | 502.468 | 160.385 / 3.133× | 46.018 / 10.92× | 33.273 / 15.10× |
| `cum-swe-2s-10m` | 1,511,766 | 591.320 | 181.756 / 3.253× | 60.496 / 9.77× | 44.087 / 13.41× |

† The edited Guadalupe ratios are raw timing diagnostics only. The native start took 458.067 s of 884.918 s. The companion extract withholds its GPU ratios from performance comparisons. Here we show the quotients to document the startup effect. Both GPUs failed the stage check.

**Table 12B. Peak memory and parity for the same settings.** The first two memory columns show maximum host resident set size (RSS) over the timed repeats in GiB. GPU columns give host RSS in GiB / device peak in MiB. Stage verdicts are ordered CPU / A10 / A100. The CPU verdict refers to the graded first run. `Bit` means bitwise CPU stage agreement. A dash means no comparison.

| Case | Native RSS | CPU RSS | A10 RSS / VRAM | A100 RSS / VRAM | Stage | Full `faer` |
| :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| `be19-dw-3d` | 0.110 | 0.111 | 0.181 / 245 | — | Pass / Pass / — | Pass |
| `mun-dw-1s-60m` | 0.110 | 0.117 | 0.141 / 247 | — | Bit / Pass / — | Pass |
| `be06-dw-5d` | 0.430 | 2.062 | 2.150 / 277 | 2.158 / 465 | Pass / Pass / Pass | Pass |
| `tuo-dw-1s-60m` | 0.200 | 0.311 | 0.188 / 271 | — | Bit / Pass / — | Pass |
| `kz-dw-10s-6h` | 0.430 | 0.273 | 0.311 / 337 | — | Pass / Pass / — | Pass |
| `wa2-dw-2s-60m` | 1.360 | 0.659 | 0.666 / 545 | — | Bit / Pass / — | Pass |
| `upgu3-dw-60s-3h` | 3.330 | 1.722 | 1.701 / 883 | 1.723 / 1,069 | **Fail** / **Fail** / **Fail** | **Fail** |
| `mid-dw-60s-4h` | 5.300 | 2.700 | 2.163 / 1,283 | 2.174 / 1,471 | **Fail** / **Fail** / **Fail** | **Fail** |
| `egb-dw-30s-10m` | 9.750 | 3.693 | 2.984 / 1,949 | 2.971 / 2,137 | Pass / Pass / Pass | Pass |
| `cum-dw-30s-3h` | 15.390 | 7.559 | 6.425 / 2,595 | 6.364 / 2,783 | Bit / Pass / Pass | Pass |
| `guad-dw-20m` | 55.540 | 21.391 | 19.382 / 9,641 | 19.354 / 9,821 | Bit / Pass / Pass | Pass |
| `guad-dw-20m-nodeidx1`† | 55.600 | 21.157 | 19.429 / 9,603 | 19.371 / 9,783 | Bit / **Fail** / **Fail** | — |
| `chip-p02-elm-20s-6h` | 0.110 | 0.029 | 0.127 / 241 | — | Pass / Pass / — | — |
| `mun-swe-1s-60m` | 0.110 | 0.053 | 0.150 / 251 | — | Pass / Pass / — | Pass |
| `tuo-swe-02s-60m` | 0.220 | 0.120 | 0.217 / 285 | — | Pass / Pass / — | Pass |
| `kz-swe-2s-30m` | 0.490 | 0.256 | 0.331 / 355 | 0.349 / 543 | Pass / Pass / Pass | Pass |
| `be01-swe-5s-1h` | 0.670 | 0.466 | 0.524 / 435 | — | Pass / Pass / — | — |
| `be01-swe-5s-72h` | 0.760 | 3.198 | — | — | **Fail** / — / — | — |
| `wa2-swe-t06-2s-10m` | 1.460 | 0.667 | 0.753 / 593 | — | Pass / Pass / — | Pass |
| `upgu3-swe-2s-3h` | 3.570 | 1.974 | 2.084 / 1,001 | 2.086 / 1,189 | Bit / Pass / Pass | Pass |
| `mid-swe-2s-36m` | 5.660 | 2.835 | 2.571 / 1,439 | 2.583 / 1,627 | Pass / Pass / Pass | NG |
| `gal-swe-1s-6m` | 5.000 | 2.072 | 2.029 / 1,425 | 2.036 / 1,613 | Pass / Pass / Pass | Pass |
| `egb-swe-t06-1s-10m` | 10.500 | 4.405 | 4.090 / 2,511 | 4.104 / 2,699 | Pass / Pass / Pass | Pass |
| `cum-swe-2s-10m` | 16.350 | 8.691 | 8.193 / 3,571 | 8.067 / 3,751 | Pass / Pass / Pass | Pass |

**How to read the grades.** The [CPU stage check](https://github.com/gpt-cmdr/floodproofs/blob/ac9c43277f5b6c25ceeb17c053a806b74dc47c8f/papers/multi_storm_ensemble_batched_engine/data/cpu.csv) compares the saved series with compact OCI output. Both stage tests use the same tolerance. The [GPU check](https://github.com/gpt-cmdr/floodproofs/blob/ac9c43277f5b6c25ceeb17c053a806b74dc47c8f/papers/multi_storm_ensemble_batched_engine/data/mode1.csv) requires finite stages and maximum absolute differences at or below 0.01 ft in both the series and peaks. The final column is the strict full L2 verdict on the corresponding eight-core `faer` run, including flows, volume and wet/dry checks. On SWE-ELM that is a separate forced run. Full native files came from an earlier Lambda session and supply no timings. No full GPU grade is available. `NG` means the comparator returned `not graded`. On MIDG02 SWE-ELM, cells and flows passed but stage differed on inactive boundary faces.

The default CPU beat native in 23 of 24 settings at eight requested cores. Bald Eagle p19 was the exception. A10 passed stage in 20 of 23 settings and A100 SXM4 in 10 of 13. All resident GPU runs in these tables retained the `unqualified` HDF tier. Only Muncie, Tuolumne and Kalamazoo DW reported an L2 CPU tier. Among DW cases with a stage pass, EastGalvBay reached 14.07× on A10 and 17.22× on A100 SXM4. The A10 took longer than native on both Bald Eagle DW cases.

**Stage failures.** On MIDG02 DW the maximum GPU series difference was 1.913483 ft even though the maximum peak difference was only 0.008545 ft. A peak-only check would have missed this failure. Both GPUs also missed UPGU3 DW at 0.021362 ft. The default CPU failed the stage test on those two DW plans and on the longer Bald Eagle breach run, where the maximum difference reached 5.56 ft. The shorter breach window passed. These cases limit any claim based on speed alone.

**Guadalupe outlet audit.** The original 5,365,818-cell deck numbered its boundary lines sequentially. Only the first value referred to the flow area. That left 151 of 152 outlets shut, and native reported no outflow. On this input the CPU took 147.72 s and the A10 took 59.79 s (8.38×). Both reproduced the native stage series bit for bit (0.0 ft maximum difference). The original CPU run also passed full L2.

Setting `Node Index = 1` on each line opened all 152 outlets. Native outflow rose to 5.77 acre-ft. Against that edited native run, the CPU retained bitwise stage agreement (0.0 ft). The A10 took 63.60 s and used 19.4 GiB of peak host memory compared with 55.6 GiB for native. Both GPUs reached a maximum series difference of 0.191833 ft (0.192 ft) and a peak difference of 0.122498 ft. No full grade exists for the edit. The [individual timings](https://github.com/gpt-cmdr/floodproofs/blob/ac9c43277f5b6c25ceeb17c053a806b74dc47c8f/papers/multi_storm_ensemble_batched_engine/data/guadalupe.csv) keep the separate native startup control outside the baseline. The comparison shows why boundary discharge must be inspected even when stages agree.

**Where the time went.** On the open deck the A100 SXM4 device solve took 5.916 s versus 14.493 s on A10, yet its process finished later. The device solve excludes host work such as reading geometry and constructing the session. Optimizing only the pressure solve cannot recover that time.

**Table 12C. Setup including ramp-up / unsteady loop.** Each cell gives seconds before the event / seconds during the event. Parentheses give native time divided by release time for that phase. These are estimates for the same inputs, repeats and simulated windows as Table 12A. The dagger retains the edited-deck warning. A faster loop on a failed row does not establish an equivalent solution.

| Case | Native setup / loop | CPU setup / loop | A10 setup / loop | A100 SXM4 setup / loop |
| :--- | ---: | ---: | ---: | ---: |
| `be19-dw-3d` | 0.504 / 11.885 | 0.162 (3.10×) / 14.495 (0.82×) | 0.650 (0.78×) / 30.740 (0.39×) | — |
| `mun-dw-1s-60m` | 0.201 / 7.215 | 0.024 (8.44×) / 2.535 (2.85×) | 0.150 (1.34×) / 4.907 (1.47×) | — |
| `be06-dw-5d` | 0.754 / 153.775 | 0.307 (2.46×) / 120.336 (1.28×) | 0.296 (2.55×) / 158.307 (0.97×) | 0.394 (1.91×) / 140.001 (1.10×) |
| `tuo-dw-1s-60m` | 0.352 / 14.760 | 0.109 (3.23×) / 6.724 (2.20×) | 0.246 (1.43×) / 9.671 (1.53×) | — |
| `kz-dw-10s-6h` | 67.558 / 22.585 | 30.379 (2.22×) / 14.796 (1.53×) | 63.595 (1.06×) / 4.976 (4.54×) | — |
| `wa2-dw-2s-60m` | 2.692 / 90.060 | 4.659 (0.58×) / 68.420 (1.32×) | 1.154 (2.33×) / 15.872 (5.67×) | — |
| `upgu3-dw-60s-3h` | 7.381 / 21.230 | 2.057 (3.59×) / 9.303 (2.28×) | 1.429 (5.16×) / 2.805 (7.57×) | 1.767 (4.18×) / 2.403 (8.83×) |
| `mid-dw-60s-4h` | 10.397 / 590.160 | 2.362 (4.40×) / 319.812 (1.85×) | 1.361 (7.64×) / 104.913 (5.63×) | 1.739 (5.98×) / 83.299 (7.08×) |
| `egb-dw-30s-10m` | 130.282 / 34.055 | 4.272 (30.50×) / 13.770 (2.47×) | 1.601 (81.37×) / 9.154 (3.72×) | 2.213 (58.87×) / 5.832 (5.84×) |
| `cum-dw-30s-3h` | 22.142 / 86.640 | 6.446 (3.44×) / 27.957 (3.10×) | 3.156 (7.02×) / 10.395 (8.33×) | 4.341 (5.10×) / 9.090 (9.53×) |
| `guad-dw-20m` | 82.244 / 410.635 | 22.960 (3.58×) / 120.115 (3.42×) | 11.234 (7.32×) / 44.496 (9.23×) | 15.576 (5.28×) / 43.959 (9.34×) |
| `guad-dw-20m-nodeidx1`† | 458.067 / 418.570 | 22.968 (19.94×) / 121.571 (3.44×) | 11.368 (40.29×) / 46.883 (8.93×) | 15.620 (29.33×) / 41.476 (10.09×) |
| `chip-p02-elm-20s-6h` | 0.252 / 0.250 | 0.084 (3.01×) / 0.253 (0.99×) | 0.658 (0.38×) / 1.689 (0.15×) | — |
| `mun-swe-1s-60m` | 0.202 / 7.440 | 0.036 (5.57×) / 2.887 (2.58×) | 0.141 (1.43×) / 9.022 (0.82×) | — |
| `tuo-swe-02s-60m` | 0.377 / 75.720 | 0.092 (4.11×) / 35.093 (2.16×) | 0.148 (2.55×) / 47.201 (1.60×) | — |
| `kz-swe-2s-30m` | 329.169 / 16.815 | 206.027 (1.60×) / 12.006 (1.40×) | 114.894 (2.86×) / 3.379 (4.98×) | 78.175 (4.21×) / 2.353 (7.15×) |
| `be01-swe-5s-1h` | 15.827 / 10.880 | 6.177 (2.56×) / 5.922 (1.84×) | 10.294 (1.54×) / 5.606 (1.94×) | — |
| `be01-swe-5s-72h` | 15.779 / 2586.540 | 6.204 (2.54×) / 1274.853 (2.03×) | — | — |
| `wa2-swe-t06-2s-10m` | 2.840 / 38.490 | 3.730 (0.76×) / 10.999 (3.50×) | 2.026 (1.40×) / 4.894 (7.87×) | — |
| `upgu3-swe-2s-3h` | 7.633 / 429.020 | 2.630 (2.90×) / 192.002 (2.23×) | 2.713 (2.81×) / 87.113 (4.92×) | 3.377 (2.26×) / 62.894 (6.82×) |
| `mid-swe-2s-36m` | 10.596 / 386.640 | 2.649 (4.00×) / 143.801 (2.69×) | 3.166 (3.35×) / 46.766 (8.27×) | 4.308 (2.46×) / 30.120 (12.84×) |
| `gal-swe-1s-6m` | 38.111 / 118.807 | 1.598 (23.85×) / 40.734 (2.92×) | 1.989 (19.16×) / 13.590 (8.74×) | 2.788 (13.67×) / 8.667 (13.71×) |
| `egb-swe-t06-1s-10m` | 131.984 / 368.940 | 4.239 (31.14×) / 154.812 (2.38×) | 5.037 (26.20×) / 39.403 (9.36×) | 7.016 (18.81×) / 23.720 (15.55×) |
| `cum-swe-2s-10m` | 23.348 / 565.630 | 8.215 (2.84×) / 171.964 (3.29×) | 9.494 (2.46×) / 49.490 (11.43×) | 13.345 (1.75×) / 28.197 (20.06×) |

Native `init_s` runs to the first `Unsteady Flow Computations` marker. Native `time_loop_s` ends at the first overall volume report. The monitor samples at 0.05 s, so short phases have appreciable timing uncertainty. For the release we sum the [nonoverlapping times](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-cli/src/timing.rs) for startup, bundle opening, admission, geometry, model construction and [session initialization](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-2d/src/phases.rs), including any initial-conditions ramp. We compare `loop_s` with the native event loop. Step counts can change with retries or an adaptive clock. The ratios measure time to traverse an event, with no adjustment per step.

The process clock also includes work outside these intervals. Reading HDF input, preparing geometry, initializing the flow field, streaming results and writing HDF and DSS all affect turnaround. Some output work overlaps stepping. Subtracting the two phases from wall time would not isolate I/O. The public extracts retain only part of this breakdown. The extra phase timings come from archived native progress records and release receipts.

**Kalamazoo SWE-ELM.** Initialization took 329.17 s of the native 346.17 s. The 6 h ramp at 2 s spans 10,800 nominal intervals. The [endpoint rule](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-2d/src/model.rs#L4988-L5008) stops just short of event time. Both cards recorded 10,799 warm-up advances and 900 event steps. The A100 SXM4 session took 78.04 s including ramp-up, and the event loop took 2.35 s. The measured setup, loop and end-to-end ratios were approximately 4.21×, 7.15× and 4.28× respectively. Dividing the native process time by the GPU loop alone would omit most of the work.

**Guadalupe DW.** On the unedited input the A10 loop ran 9.23× faster than native and the process ran 8.38× faster. Opening the outlets raised native initialization from 82.244 s to 458.067 s while its loop changed from 410.635 s to 418.570 s. The edited A10 loop took 46.883 s inside the 63.60 s process. This is the stage-failing comparison, separate from the unedited CPU and GPU result.

**Convergence and output.** By default a failed 2D step is retried in halves down to 1/16 of the original step. The engine warns if the smallest piece remains unsettled. `--follow-ras-exactly` accepts the capped iterate. Across 13 paired CPU runs, retrying cost 5–21% more wall time and left 0 unsettled steps. The [pairs](https://github.com/gpt-cmdr/floodproofs/blob/ac9c43277f5b6c25ceeb17c053a806b74dc47c8f/papers/multi_storm_ensemble_batched_engine/data/convergence.csv) use first runs at eight cores, including forced solvers. They do not establish convergence on every input. Retrying changes the integration history and caps the reported tier at `unqualified`.

All measured OCI CPU runs (144/144) exited 0 and wrote HDF and HEC-DSS 7 using the pure-Rust DSS writer. Five earlier threaded MKL loader failures preceded installation of `libgomp1` and are excluded. Successful output does not certify parity.

**Related work.** The [companion study](https://github.com/gpt-cmdr/floodproofs/blob/ac9c43277f5b6c25ceeb17c053a806b74dc47c8f/papers/multi_storm_ensemble_batched_engine/manuscript.md) [@ensembleStageC] estimates MIDG02 compute cost at USD 9.62 per 100 storms from a complete A10 campaign and projects USD 6.25 per 100 from a 10-storm A100 sample. Batch members omitted DSS. Its separate explicit Mode 2b GPU local time stepping study reached 1,077× real time on 24 h Tuolumne and a 47.9× wall-time ratio on Kalamazoo against eight-core native 7.0.2 SWE-ELM, a cross-physics comparison with no parity implication.

---

## 6. Architectural Trade-Offs, Limitations, and What This Does NOT Show

### 6.1 Design choices in the original study

The original design set aside four approaches for the reasons below. These qualitative judgments describe the prototype. The release has since added resident SWE support and a separate explicit local time stepping implementation.

1. **Hot-Cell-Only GPU Offload:** Offloading only small bottleneck pockets from CPU to GPU pays PCIe transfer and launch latency while real incised channels form contiguous multi-thousand-cell pockets exceeding per-block shared-memory capacity for dense FP64 factorizations. Keeping the full 2D domain in VRAM while leaving 1D networks/structures on CPU follows established hybrid architectures [@casulli2013; @sanudo2025; @sim2026].
2. **GPU Local Time Stepping + Dynamic IMEX Patch:** Unstructured meshes with wetting-front tier churn complicate static CUDA Graph reuse and 2:1 grading halos, and single-pass explicit/implicit coupling requires positivity limiting (confirmed by PR `#22` and PR `#23`).
3. **GPU Port of SWE-ELM Characteristic Backtracking:** Direct inspection of `swe_elm/advection.rs:253` shows collinearity tests against `0.999_999_999_999`, which rounds to `1.0f32` in single precision, necessitating FP64 polygon ray-tracing with irregular warp divergence. Together with the CPU AMG L2 failure on Chippewa p02 SWE-ELM (PR `#15`/`#18`), this led us to focus the early GPU work on 2D DW.
4. **Shared-DDR4 Integrated GPUs:** Because shared-memory integrated GPUs share the host DDR4 memory controller without native FP64, `fast-unsteady-accel-abi` enforces a `120 GB/s` bandwidth floor, reserving unified-memory acceleration for wide-bus architectures (e.g., via HIP/Ginkgo [@anzt2022] or Metal).

### 6.2 What This Does NOT Show

- **Not Regulatory Software, Not HEC-RAS, and Not Physical Validation:** `ras-commander-fast-unsteady` is experimental open-source software, not affiliated with or endorsed by USACE or HEC, carries no P.E. seal, and is not recognized for FEMA flood studies or regulatory submittals. L1/L2 parity against one-core HEC-RAS 7.0.2 on five benchmark plan files measures numerical agreement with a reference discretization, not physical validation against field observations or parity on arbitrary user models.
- **No Clean-Room Claim for Base Solver Compatibility Rules:** While the Rust Nested Dissection/AMG solvers and CUDA AGMG/VRAM kernels are original MIT-licensed implementations, `ras-commander-fast-unsteady` `main` (`README.md`, commit `3e2dee1`) documents that some base HEC-RAS 7.0.2 rules were identified by inspecting HEC-RAS program files and runtime behavior before verifying against HEC-RAS outputs.
- **v1. No Like-for-Like 500k CPU-vs.-GPU Speedup, Unpublished Sweep/Long-Run Drivers, and Privately Archived Logs/Proofs:** No matched-workload 500k CPU-to-GPU step or matrix speedup is shown here (`dw_step_bench.rs` and `test_dw_vram.cpp` solve different synthetic problems, and `amg_scaling.rs` `generate_kt0b_500k` vs. `gen_dw_matrix.py` generate non-identical 500k matrices). The 50 SHA-256-hashed idle-GPU/CPU run logs, 19 internal evidence records, `dw_500k.bin`, and 207-theorem HEC-RAS Lean 4 formal archive (`4b08f665` / `5c15571d`) are archived privately and not yet publicly posted; the auxiliary matrix scripts (`gen_dw_matrix.py`, `kt0b_cusparse_pcg.cu`, pre-`6fff80f7` `kt0b_cuda_agmg.cu`) were staged in PR `#29` (earlier commit `02f211aa`, v1 head `973eb50a`); and the C ABI drivers for the Table 10B tolerance sweep (`91.521 ms/step`) and Table 10C 200-step dry-start runs (`2.19×`) are **not published on any public branch or PR** and cannot be rerun from public code.
- **v1. 200-Step Dry-Start Wetting-Front** `2.19×` **Slowdown**: Under `freeze_steps = 20` (recorded via the unpublished Table 10C driver), a pure dry-start advancing wetting front (`0% -> 13.4%` wet) runs `2.19×` slower than `~53%` pre-wet (`244.65` vs. `111.57 ms/step`), with Galerkin-reused steps (`256.79 ms`) slower than full rebuild steps (`184.22 ms`) because newly wetted `agg[i] = -1` cells lack coarse-grid correction until rebuild.
- **Release accuracy.** The fixed-step output repair and gridded rainfall support expand the plans the solver can run. MIDG02 DW, UPGU3 DW and edited Guadalupe still missed the stage criterion on both devices. The full comparison needs additional flow, volume and wetting or drying data.
- **Solver selection.** The release default for SWE-ELM uses Jacobi-PCG on CPU. Neither that choice nor the opt-in resident GPU measurements resolve the v1 Chippewa failure of CPU AMG.
- **v1. Opt-In** `T10` **Safeguard Fails Real-Plan** `Computations/Max Water Surface` **L2**: Enabling `FAST_UNSTEADY_NEWTON_SAFEGUARD=1` (open PR `#21`, `9c58ec15`) produces `177.44 ft` (Bald Eagle p18) and `1.963 ft` (Chippewa p02) L2 failures on `Computations/Max Water Surface` (root cause undiagnosed) and must remain default-OFF.
- **Hardware scope.** The GTX 1660 Ti results belong to the v1 study. The cloud comparison measures complete systems with different hosts, storage and accelerators. It cannot isolate the GPU contribution, predict multi-GPU scaling or rank other AMG libraries.
- **Exact-Arithmetic Lean Scope** (`What Lean Does NOT Prove`): As detailed in Section 2.2 and Table 2, the 207 recorded Lean 4 theorems verify exact-real mathematical models only—never IEEE-754 rounding, compiled Rust/CUDA binaries, CUDA memory races, multi-level hierarchy induction beyond two levels, `O(1)` AMG iteration bounds, early dam-break steps where `checkReach` fails, or regulatory fitness.

### 6.3 Conclusions

Unscaled aggregation allows the solver to retain the pressure couplings while updating storage terms within a Newton solve. On the v1 dry-start mesh, new wet cells lacked coarse correction until the next rebuild. Reuse then cost more than rebuilding. An adaptive rebuild rule should be tested against both wetting-front error and total step time.

The release moves the resident method from a synthetic benchmark to complete plan runs. The [explicit resident backend](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-2d/src/model/vram_dw.rs#L2596-L2598) refuses unsupported plans without silently falling back to the hybrid path. The historical `FAST_UNSTEADY_GPU_DW_VRAM=force` setting cannot replace explicit selection and opt-in. Separating the modeled step from the warm-up step removes the output rejection. Gridded rainfall support extends the test to plans with spatially variable forcing. The fastest system depends on the plan and the time spent outside the device solve. On Guadalupe, an outlet check changed the interpretation of a bitwise match. A useful next test would locate the first divergent cell and time on the open deck, then compare boundary fluxes and cumulative volume with a full native output before attributing the difference to a solver component.

---

## 7. Reproducibility and Artifact Provenance

### 7.1 Historical v1 evidence (2026-12-12)

The branch and pull request descriptions below record availability at v1. Pure-Rust CPU benchmarks (`spd_scaling`, `amg_scaling`, `dw_step_bench`), the CUDA plugin (`agmg_plugin.cu`, `dw_vram_engine.cu`), `test_dw_vram`, `test_c_abi` (including `Test 3b`), `equivalence/cpu-amg.json`, and `docs/benchmarks/2026-12-04-thread-scaling.md` are openly available under the MIT License in [https://github.com/gpt-cmdr/ras-commander-fast-unsteady](https://github.com/gpt-cmdr/ras-commander-fast-unsteady). On `feat/p06-gpu-dw-amg`, commit `6fff80f7` is the recorded idle-GPU benchmark baseline; PR `#33` (`ab9d56c8`) unified internal-hostname scrubbing and `cargo fmt` formatting across Rust, C++, and TeX files without altering solver arithmetic; and PR `#36` (`ec34af5`) added refusal of enabled flow and seasonal roughness flags. Two pre-existing hygiene/driver items on `6fff80f7` are addressed in open unmerged PRs:

1. **Open PR** `#27` (`d6af9706`): Adds race-free CPU/CUDA Tier-2 `bad_diag` guards with automatic rebuild fallback (32/32 `linalg` tests passing) and removes the legacy retracted speedup constants and datacenter GPU projection `printf` lines still present in `test_dw_vram.cpp:1078-1085` at `6fff80f7`/`ab9d56c8`.
2. **Open PR** `#29` (earlier commit `02f211aad913d4fba0908aa1d79b4fcf41df2534`; v1 head `973eb50a4a35357d114adf2ff9cc4dddfbc61f62` after hostname cleanup): Stages `benchmarks/gpu-dw-agmg/` containing `gen_dw_matrix.py` (which generates `dw_500k.bin`, SHA-256 prefix `2e8aa6b5...`), `kt0b_cusparse_pcg.cu`, and `kt0b_cuda_agmg.cu` (which reproduces the original standalone pre-`6fff80f7` benchmark harness), and removes a hardcoded default filesystem path at `test_c_abi.cpp:403`. At v1 these drivers were absent from `main` and `feat/p06-gpu-dw-amg` (`6fff80f7`/`ab9d56c8`); all post-fix `6fff80f7` AGMG measurements in Tables 8 and 9 called `6fff80f7`'s public C ABI (`libfast_unsteady_gpu_agmg.so`) via an unpublished C ABI sweep driver (whereas unmodified public `test_c_abi` runs only its hard-coded `std_dw` checks, `dw_500k.bin` `adapt 1e-8`/`1e-9` and `K-top2 1e-9` solves, and 10-step perturbed Galerkin refreshes).

**Unpublished Sweep/Long-Run Drivers, Privately Archived Logs, and Lean 4 Corpus (Not Yet Publicly Posted).** In addition to PR `#29`'s unmerged matrix drivers, the C ABI benchmark drivers used to run the Table 8–9 AGMG tolerance/precision sweeps (beyond unmodified `test_c_abi`'s hard-coded cases), the Table 10B tolerance sweep (`tol in {1e-6, 1e-8, 1e-9, 1e-10}`, including the `91.521 ms/step` `1e-10` reference and `57.933 ms/step` `1e-6` comparison), and the Table 10C 201-step pre-wet and pure dry-start runs (`2.19×` slowdown) are **not published on any public branch or open pull request** and cannot be rerun from public code (public `test_c_abi.cpp` runs its hard-coded `std_dw` and `dw_500k.bin` `adapt 1e-8`/`1e-9` and `K-top2 1e-9` checks, and public `test_dw_vram.cpp` runs 10 steps at `1e-6` and `1e-9` only). Likewise, the 50 SHA-256-hashed idle-GPU/CPU raw run logs (`logs/00_telemetry_pre.log` through `09_telemetry_post.log`), the 19 internal `registry/evidence/` run records, the generated `dw_500k.bin` binary matrix, and the 207-theorem HEC-RAS-specific Lean 4 formal corpus (commit `4b08f6658346fd7ac1de8a2e9e780646f1952dd9`, tree `5c15571d22438e7e417e9ec60e14e63f7f041758`, `FORMAL_TREE_SHA256` prefix `787da540c3e60d5c`) reside in private staging pending migration of `domains/hecras` into public [https://github.com/gpt-cmdr/floodproofs](https://github.com/gpt-cmdr/floodproofs) and archival Zenodo DOI minting. Table 13 records v1 source provenance.

**Table 13.** Full 40-character Git commit SHAs, branch/PR status, and public vs. private provenance for the historical study.

| Ref / Full 40-Character SHA | Repository / Branch | Scope & Public / Private Status |
| :--- | :--- | :--- |
| `v0.1.1-exp` tag: `e249027693fa2a23588e0a20abdd88243e851145`; PR `#6`: `dd90116cd363f6a491071ff35ee64cc98070b504` | `ras-commander-fast-unsteady` (`main`, public) | Baseline `0.1.1-exp` release source (9 qualified parity plans vs. HEC-RAS 7.0.2, Table 3); PR `#6` is the subsequent merge on `main`. |
| Stage 1 / PR `#10` (merged): `63d67147715178e09614a370fe5553bc5a75ef2c` .. `cb8152c0e1700d796e35ced4c5d79c529a25350b`; merge `1dda84d03b203b11f487e73fd92ab828363ec9aa` | `ras-commander-fast-unsteady` (`main`, public) | Stage 1 `nd.rs`, 1 GiB cache, `MeshSoa`/`HtabSoa`, `accel-abi` (merge commit `1dda84d0`). |
| PRs `#12`, `#14`, `#15`, `#18` (merged): `e391325efe7fd291807a09fe0d97f504386d6d42`, `c860c215bc6d0e227c7d1d934c139fcb4098ae15`, `e9231b2b1a99ff487e27489448b9355f4669a20e`, `30b0549bcb731029b0a2709cf08bed12d15b047f`, `bdc187ccc4d2c039049cce38dad89c98d427051d` | `ras-commander-fast-unsteady` (`main`, public) | CPU AMG fail-closed checks, DW sweep (`equivalence/cpu-amg.json`), SWE-ELM refusal (`30b0549b`, Table 5); `bdc187cc` is Muncie timing revision. Subsequent `main` provenance docs: PR `#40` (`7d93152`) and PR `#41` (`3e2dee1`). |
| Pre-fix GPU commits: `228ebad364669174c9eef865a66d4b73e072ae9a`, `9617dcc507ac2009416736bbd3774de6acda406e`, `44d2141206d855d4137bbf0339161469c0a1793d` | `feat/p06-gpu-dw-amg` (public) | Historical pre-fix CUDA AGMG plugin, 8c Rayon DW, VRAM DW (carried two concurrency defects superseded by `6fff80f7`; Section 4). |
| Concurrency fix (idle-GPU baseline): `6fff80f74930978d448269e799720bb038f036b4`; PR `#33` hygiene merge: `ab9d56c8fb8865e42949e31392d6aa3f6a5b4c16` | `feat/p06-gpu-dw-amg` (public) | `__restrict__` removal, `block_reduce_sum` barrier, `Test 3b`, recorded PTX / 27 sanitizer invocations across 4 tools / 6 active DW + 1 obs. SWE-ELM + 2 zero-solve ctrl `gpu-amg` / 500k baseline (`6fff80f7`); unified hostname scrub & `cargo fmt` (`ab9d56c8`), followed by PR `#36` roughness refusal (`ec34af5`). |
| Open PR `#19`: `74cc3e06a40082137baa93e0b12a980509cadec2` | `-> feat/p06-gpu-dw-amg` (public PR, unmerged) | Wave 1 guardrails: `T2` bitwise test, `T3` volume ledger (`+1,026.654 ft³`), `T5` quality log. |
| Open PR `#20`: `313085a2f0f3372f5fd91eeeb5668f175cf53075` | `-> feat/p06-gpu-dw-amg` (public PR, unmerged) | `cargo fmt --all` formatting alignment. |
| Open PR `#21`: `9c58ec1548a09e52fe4c11110436daf6e081597e` | `-> feat/p06-gpu-dw-amg` (public PR, unmerged) | Opt-in `T10` Newton safeguard (10/10 unit tests PASS; recorded real-plan `Computations/Max Water Surface` L2 FAIL `177.44 ft` / `1.963 ft`, Table 11). |
| Open PR `#22`: `894554d7600b6ab67524673904a381d5c5a5ddbf`; PR `#23`: `4d936258e734f90079e6bd04402d817ce0bbefc5`; PR `#30`: `ddf9e28947e5d3542ea7acf179627bb8215dc1aa` | `-> feat/stage2-*` & `feat/stage3-*` (public PRs, unmerged) | Positivity/Fixed64 limiter fixes and no-FMA prep for shelved non-parity `P05-A` Spatial IMEX and `P08` `wgpu` prototypes (Section 5.7). |
| Open draft PR `#24`: `c76b8c6d8fe02c164b80b53bf2781e0e05cce3f1` | `-> feat/p06-gpu-dw-amg` (public draft PR, unmerged) | Deterministic two-pass GPU reductions (0 `red.add.f64`, recorded 4-tool sanitizers clean, `202/202` & `84/84` bit-identical repeats, `3/3` 500k hashes). |
| Open PR `#25`: `ce84fe41551bcbe8c85f720474a5fca949e491a3` | `-> feat/p06-gpu-dw-amg` (public PR, unmerged) | Opt-in Wave 2 `T9` rational HTAB convexity/reach checker and load-time audit prototype. |
| Open PR `#26`: `836ec03dd8c9dc033f2fc8c936702f539fbb63e3` | `-> feat/p06-gpu-dw-amg` (public PR, unmerged) | Opt-in `T6` BF16 edge-weight CUDA smoother (recorded 4-tool sanitizers clean, L2 PASS on BE p18/Chippewa, `-0.88%` to `-3.1%` 500k). |
| Open PR `#27`: `d6af9706796e769533e960acc66a2485d0d4da16` | `-> feat/p06-gpu-dw-amg` (public PR, unmerged) | CPU/CUDA Tier-2 `bad_diag` guard (32/32 tests, recorded 4-tool sanitizers clean, L2 PASS) + cleaned `test_dw_vram.cpp` stdout (0 retracted strings). |
| Open PR `#28`: `96ccaec630c3a4df995decc230dc123d39b4c4ab` | `-> feat/p06-gpu-dw-amg` (public PR, unmerged) | Opt-in CPU `T3`+`T7` strict volume conservation mode (`FAST_UNSTEADY_STRICT_VOLUME=1`; outside 7.0.2 parity; GPU VRAM deferred). |
| Open PR `#29`: earlier `02f211aad913d4fba0908aa1d79b4fcf41df2534`; v1 head `973eb50a4a35357d114adf2ff9cc4dddfbc61f62` | `-> feat/p06-gpu-dw-amg` (public PR, unmerged) | Stages `benchmarks/gpu-dw-agmg/` (`gen_dw_matrix.py`, `kt0b_cusparse_pcg.cu`, standalone pre-`6fff80f7` `kt0b_cuda_agmg.cu`), removes hardcoded path at `test_c_abi.cpp:403`, and updates head to `973eb50a` for hostname cleanup. |
| Public Tier A Verification Harness (`64532e66055a0ee1a0a70dd8da89dad00c6499fc` and `main`) | `gpt-cmdr/floodproofs` (public) | Public MIT + DCO engine-agnostic Lean 4 Tier A SLSA-attested verification framework ([https://github.com/gpt-cmdr/floodproofs](https://github.com/gpt-cmdr/floodproofs)). |
| Private Formal Archive (`4b08f6658346fd7ac1de8a2e9e780646f1952dd9`, tree `5c15571d22438e7e417e9ec60e14e63f7f041758`) & 50-Log Idle-GPU Archive | Private companion staging (**not yet public**) | 207 frozen Lean 4 `v4.36.0` theorems (`FORMAL_TREE_SHA256` prefix `787da540c3e60d5c`) and 50 SHA-256-hashed idle-GPU/CPU run logs; archived privately pending public release. |

#### Build and verification commands for v1 (minimum validated CUDA Toolkit 12.4.1)

```bash
# 1. Pure-Rust CPU build and synthetic benchmarks (Rust 1.99.1, branch feat/p06-gpu-dw-amg @ ab9d56c8)
git clone https://github.com/gpt-cmdr/ras-commander-fast-unsteady.git
cd ras-commander-fast-unsteady && git checkout ab9d56c8fb8865e42949e31392d6aa3f6a5b4c16
cargo build --release -p ras-commander-fast-unsteady-cli --features faer
cargo run --release -p ras-commander-fast-unsteady-linalg --features faer --example spd_scaling
FAST_UNSTEADY_FAER_ORDERING=nd cargo run --release -p ras-commander-fast-unsteady-linalg --features faer --example spd_scaling
cargo run --release -p ras-commander-fast-unsteady-linalg --features faer --example amg_scaling
cargo run --release -p ras-commander-fast-unsteady-2d --example dw_step_bench

# 2. Build MIT CUDA plugin & C++ harnesses (>= commit 6fff80f7 / ab9d56c8; requires CUDA >= 12.4.1 and g++ in PATH)
bash crates/fast-unsteady-gpu-dw-cuda/cuda/build_plugin.sh

# 3. Run emitted C ABI / Test 3b & 10-step VRAM DW binaries + Sanitizer (dw_500k.bin is private/PR #29; Table 10B/10C drivers unpublished)
./crates/fast-unsteady-gpu-dw-cuda/cuda/test_c_abi
./crates/fast-unsteady-gpu-dw-cuda/cuda/test_dw_vram
compute-sanitizer --tool racecheck --racecheck-report all --error-exitcode 1 ./crates/fast-unsteady-gpu-dw-cuda/cuda/test_c_abi
```

### 7.2 Release build, checks and rerun limits

[Release v0.7.0](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/releases/tag/v0.7.0) resolves to `e6fd5c8aa7b6b4181ac049bff0941779f5e54db2`. The pre-release verification candidate (`ff3c4e3b`) differs from the tag only in a CI workflow. Its recorded checks passed 1,914 workspace tests and 87 selected GPU tests, including 18 normally ignored device tests. The device tests included a bitwise comparison of streamed and synchronous Courant output after step subdivision. These were build checks, separate from the cloud performance study. The release incorporates deterministic reductions (PR `#24`), the HTAB audit (PR `#25`) and optional strict volume checking (PR `#28`). The BF16 smoother from PR `#26` was experimental and did not ship.

**Arithmetic.** The [release notes](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/CHANGELOG.md) describe the fused multiply-add (FMA) checks. Disassembly of the OCI CPU executable found 0 FMAs. With `-fmad=false` and `-ffp-contract=off`, each Lambda multigrid plugin had 0 user-kernel PTX FMAs and 0 host FMAs. The audit counted 39 PTX FMAs separately in NVIDIA libdevice helpers per build. Division and square root also produce fused device instructions in SASS. These checks cannot establish bitwise agreement.

**Example for a standalone DW bundle.** Set `CPU_BIN` to the absolute path of the published Linux executable and `PLAN` to an absolute path for a prepared pre-solve HDF. The distributed CPU binary lacks `gpu-amg`, so build the GPU CLI and matching plugin from the tag. Check the printed revision against the one above. Use `sm_86` for A10 or `sm_80` for A100 SXM4. Use separate output directories for independent runs when plans share a DSS filename.

```bash
git clone --branch v0.7.0 --depth 1 https://github.com/gpt-cmdr/ras-commander-fast-unsteady.git
cd ras-commander-fast-unsteady
git rev-parse HEAD
"$CPU_BIN" solve "$PLAN" --out cpu.hdf --threads 8 --solver faer --faer-threads 8
cargo build --locked --release -p ras-commander-fast-unsteady-cli --features release,gpu-amg
cu=crates/fast-unsteady-gpu-dw-cuda/cuda
CUDA_ARCH=sm_86 bash "$cu/build_plugin.sh"
export FAST_UNSTEADY_GPU_AMG_LIB="$PWD/$cu/libfast_unsteady_gpu_agmg.so"
target/release/fast-unsteady solve "$PLAN" --out gpu.hdf --threads 4 --solver gpu-amg-vram --allow-unqualified-feature solver.gpu_dw_vram
```

For the SWE-ELM comparison, omit `--solver faer --faer-threads 8` on CPU and replace the GPU feature key with `solver.gpu_swe`. Some plans need additional explicit feature opt-ins. Use `--follow-ras-exactly` only for the paired policy control. The [companion archive at `ac9c4327`](https://github.com/gpt-cmdr/floodproofs/blob/ac9c43277f5b6c25ceeb17c053a806b74dc47c8f/papers/multi_storm_ensemble_batched_engine/data/README.md) supplies the extracted records, source manifest digests and [verification procedure](https://github.com/gpt-cmdr/floodproofs/blob/ac9c43277f5b6c25ceeb17c053a806b74dc47c8f/papers/multi_storm_ensemble_batched_engine/REVIEW_GUIDE.md). The examples illustrate invocation. Reproducing the timings and full grades requires the prepared plans, native references and comparable hardware.

---

## Acknowledgments

We thank two independent domain reviewers. Their names and affiliations remain private pending written permission. Both are invited to be credited as contributors or in acknowledgments upon review. Acknowledgment does not imply endorsement.

## CRediT Authorship Contribution Statement

**William M. Katzenmeyer:** Conceptualization, Methodology, Software, Validation, Formal analysis, Investigation, Resources, Data curation, Writing – original draft, Writing – review & editing, Visualization, Supervision, Project administration.

## Competing Interests and Funding

**Competing Interests:** William M. Katzenmeyer is President and Principal Engineer of CLB Engineering Corporation, which develops and maintains the open-source `ras-commander`, `ras-commander-fast-unsteady`, and `FloodProofs` projects and provides commercial hydraulic and hydrological engineering services. Neither the author nor CLB Engineering Corporation is affiliated with, sponsored by, or endorsed by USACE or HEC. **Funding:** Supported internally by CLB Engineering Corporation; this research received no specific grant from external funding agencies in the public, commercial, or not-for-profit sectors.

## Declaration of Generative AI and AI-Assisted Technologies

Anthropic Claude and Google Gemini assisted with the v1 engineering, private Lean 4 model proofs, review and manuscript preparation. OpenAI Codex assisted with the v2 source review, analysis of archived runs, writing and consistency checks. The author approved v1 on 2026-12-12. This revision awaits review. The human author retains responsibility for all claims. See the [AI disclosure](AI_DISCLOSURE.md).

---

## References

The [BibTeX file](references.bib) includes the cited literature, software release and companion data source.

- **fast-unsteady project (2026).** [`fast-unsteady` v0.7.0](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/releases/tag/v0.7.0) (`@fastunsteady070`).
- **Katzenmeyer, W. M. (2026).** [Multi-storm flood ensembles on one GPU](https://github.com/gpt-cmdr/floodproofs/blob/ac9c43277f5b6c25ceeb17c053a806b74dc47c8f/papers/multi_storm_ensemble_batched_engine/manuscript.md) (`@ensembleStageC`). Review draft and Stage C data.
- **Agullo, E., Anciaux-Sedrakian, A., Buttari, A., & Vacek, P. (2026).** Mixed-precision algebraic multigrid with Jacobi and FSPAI smoothing on GPUs (`@agullo2026`). *ACM Transactions on Mathematical Software*, article 3873122. [https://doi.org/10.1145/3873122](https://doi.org/10.1145/3873122)
- **Anzt, H., Cojean, T., Flegar, G., Göbel, F., Grützmacher, T., et al. (2022).** Ginkgo: A modern linear operator algebra framework for high performance computing (`@anzt2022`). *ACM Transactions on Mathematical Software*, 48(1), 2:1–2:33. [https://doi.org/10.1145/3480935](https://doi.org/10.1145/3480935)
- **Bates, P. D., Horritt, M. S., & Fewtrell, T. J. (2010).** A simple inertial formulation of the shallow water equations for efficient two-dimensional flood inundation modelling (`@bates2010`). *Journal of Hydrology*, 387(1–2), 33–45. [https://doi.org/10.1016/j.jhydrol.2010.03.027](https://doi.org/10.1016/j.jhydrol.2010.03.027)
- **Berman, A., & Plemmons, R. J. (1994).** *Nonnegative Matrices in the Mathematical Sciences* (`@berman1994`). SIAM. [https://doi.org/10.1137/1.9781611971262](https://doi.org/10.1137/1.9781611971262)
- **Boldo, S., Clément, F., Filliâtre, J.-C., Mayero, M., Melquiond, G., & Weis, P. (2014).** Trusting computations: A mechanized proof from partial differential equations to actual program (`@boldo2014trusting`). *Computers & Mathematics with Applications*, 68(3), 325–352. [https://doi.org/10.1016/j.camwa.2014.06.004](https://doi.org/10.1016/j.camwa.2014.06.004)
- **Brugnano, L., & Casulli, V. (2008).** Iterative solution of piecewise linear systems (`@brugnano2008`). *SIAM Journal on Scientific Computing*, 30(1), 463–472. [https://doi.org/10.1137/070681867](https://doi.org/10.1137/070681867)
- **Brugnano, L., & Casulli, V. (2009).** Iterative solution of piecewise linear systems and applications to flows in porous media (`@brugnano2009`). *SIAM Journal on Scientific Computing*, 31(3), 1858–1873. [https://doi.org/10.1137/08072749X](https://doi.org/10.1137/08072749X)
- **Buwalda, F. J. L., De Goede, E., Knepflé, M., & Vuik, C. (2023).** Comparison of an explicit and implicit time integration method on GPUs for shallow water flows on structured grids (`@buwalda2023`). *Water*, 15(6), 1165. [https://doi.org/10.3390/w15061165](https://doi.org/10.3390/w15061165)
- **Carson, E., & Higham, N. J. (2018).** Accelerating the solution of linear systems by iterative refinement in three precisions (`@carson2018`). *SIAM Journal on Scientific Computing*, 40(2), A817–A847. [https://doi.org/10.1137/17M1140819](https://doi.org/10.1137/17M1140819)
- **Casulli, V. (2009).** A high-resolution wetting and drying algorithm for free-surface hydrodynamics (`@casulli2009`). *International Journal for Numerical Methods in Fluids*, 60(4), 391–408. [https://doi.org/10.1002/fld.1896](https://doi.org/10.1002/fld.1896)
- **Casulli, V. (2019).** Computational grid, subgrid, and pixels (`@casulli2019`). *International Journal for Numerical Methods in Fluids*, 90(3), 140–155. [https://doi.org/10.1002/fld.4715](https://doi.org/10.1002/fld.4715)
- **Casulli, V., & Stelling, G. S. (2011).** Semi-implicit subgrid modelling of three-dimensional free-surface flows (`@casulli2011`). *International Journal for Numerical Methods in Fluids*, 67(4), 441–449. [https://doi.org/10.1002/fld.2361](https://doi.org/10.1002/fld.2361)
- **Casulli, V., & Stelling, G. S. (2013).** A semi-implicit numerical model for urban drainage systems (`@casulli2013`). *International Journal for Numerical Methods in Fluids*, 73(6), 600–614. [https://doi.org/10.1002/fld.3817](https://doi.org/10.1002/fld.3817)
- **Casulli, V., & Walters, R. A. (2000).** An unstructured grid, three-dimensional model based on the shallow water equations (`@casulli2000`). *International Journal for Numerical Methods in Fluids*, 32(3), 331–348.
- **Caviedes-Voullième, D., Morales-Hernández, M., Norman, M. R., & Özgen-Xian, I. (2023).** SERGHEI (SERGHEI-SWE) v1.0 (`@caviedes2023`). *Geoscientific Model Development*, 16(3), 977–1008. [https://doi.org/10.5194/gmd-16-977-2023](https://doi.org/10.5194/gmd-16-977-2023)
- **Dazzi, S., Vacondio, R., Dal Palù, A., & Mignosa, P. (2018).** A local time stepping algorithm for GPU-accelerated 2D shallow water models (`@dazzi2018`). *Advances in Water Resources*, 111, 274–288. [https://doi.org/10.1016/j.advwatres.2017.11.023](https://doi.org/10.1016/j.advwatres.2017.11.023)
- **de Almeida, G. A. M., Bates, P., Freer, J. E., & Souvignet, M. (2012).** Improving the stability of a simple formulation of the shallow water equations for 2-D flood modeling (`@dealmeida2012`). *Water Resources Research*, 48(5), W05528. [https://doi.org/10.1029/2011WR011570](https://doi.org/10.1029/2011WR011570)
- **Demidov, D. (2019).** AMGCL: An efficient, flexible, and extensible algebraic multigrid implementation (`@demidov2019`). *Lobachevskii Journal of Mathematics*, 40(5), 535–546. [https://doi.org/10.1134/S1995080219050056](https://doi.org/10.1134/S1995080219050056)
- **Eisenstat, S. C., & Walker, H. F. (1996).** Choosing the forcing terms in an inexact Newton method (`@eisenstat1996`). *SIAM Journal on Scientific Computing*, 17(1), 16–32. [https://doi.org/10.1137/0917003](https://doi.org/10.1137/0917003)
- **El Haman Abdeselam, A., Napov, A., & Notay, Y. (2022).** Porting an aggregation-based algebraic multigrid method to GPUs (`@elhaman2022`). *Electronic Transactions on Numerical Analysis*, 55, 687–705. [https://doi.org/10.1553/etna_vol55s687](https://doi.org/10.1553/etna_vol55s687)
- **Falgout, R. D., Vassilevski, P. S., & Zikatanov, L. T. (2005).** On two-grid convergence estimates (`@falgout2005`). *Numerical Linear Algebra with Applications*, 12(5–6), 471–494. [https://doi.org/10.1002/nla.437](https://doi.org/10.1002/nla.437)
- **An accelerated tool for flood modelling based on Iber (2018).** (`@iber2018`). *Water*, 10(10), 1459. [Article and author list](https://doi.org/10.3390/w10101459)
- **George, A. (1973).** Nested dissection of a regular finite element mesh (`@george1973`). *SIAM Journal on Numerical Analysis*, 10(2), 345–363. [https://doi.org/10.1137/0710032](https://doi.org/10.1137/0710032)
- **Göddeke, D., Strzodka, R., Mohd-Yusof, J., McCormick, P., Wobker, H., Becker, C., & Turek, S. (2008).** Using GPUs to improve multigrid solver performance on a cluster (`@goeddeke2008`). *International Journal of Computational Science and Engineering*, 4(1), 36–55. [https://doi.org/10.1504/IJCSE.2008.021111](https://doi.org/10.1504/IJCSE.2008.021111)
- **Google DeepMind. (2026).** *formal-papers and PaperLib (Lean 4)* (Commit `e40841e`, `@deepmind2026formalpapers`). [https://github.com/google-deepmind/formal-papers](https://github.com/google-deepmind/formal-papers)
- **Henson, V. E., & Yang, U. M. (2002).** BoomerAMG: A parallel algebraic multigrid solver and preconditioner (`@henson2002`). *Applied Numerical Mathematics*, 41(1), 155–177. [https://doi.org/10.1016/S0168-9274(01)00115-5](https://doi.org/10.1016/S0168-9274(01)00115-5)
- **Higham, N. J., & Mary, T. (2022).** Mixed precision algorithms in numerical linear algebra (`@higham2022`). *Acta Numerica*, 31, 347–414. [https://doi.org/10.1017/S0962492922000022](https://doi.org/10.1017/S0962492922000022)
- **Hodges, B. R. (2019).** Conservative finite-volume forms of the Saint-Venant equations for hydrology and urban drainage (`@hodges2019`). *Hydrology and Earth System Sciences*, 23(3), 1281–1304. [https://doi.org/10.5194/hess-23-1281-2019](https://doi.org/10.5194/hess-23-1281-2019)
- **Hodges, B. R., Sharior, S., Tiernan, E. D., Jenkins, E., Riaño-Briceño, G., et al. (2024).** Introducing SWMM5+ (`@hodges2024`). *Journal of Environmental Engineering*, 150(10), 02524003. [https://doi.org/10.1061/JOEEDU.EEENG-7680](https://doi.org/10.1061/JOEEDU.EEENG-7680)
- **Hoffman, A. J., Martin, M. S., & Rose, D. J. (1973).** Complexity bounds for regular finite difference and finite element grids (`@hoffman1973`). *SIAM Journal on Numerical Analysis*, 10(2), 364–369. [https://doi.org/10.1137/0710033](https://doi.org/10.1137/0710033)
- **Hunter, N. M., Horritt, M. S., Bates, P. D., Wilson, M. D., & Werner, M. G. F. (2005).** An adaptive time step solution for raster-based storage cell modelling of floodplain inundation (`@hunter2005`). *Advances in Water Resources*, 28(9), 975–991. [https://doi.org/10.1016/j.advwatres.2005.03.007](https://doi.org/10.1016/j.advwatres.2005.03.007)
- **HydroCouple. (2026).** *OpenSWMM Engine, developed by HydroCouple* (`@openswmm6`) [Software]. [https://github.com/HydroCouple/openswmm.engine](https://github.com/HydroCouple/openswmm.engine)
- **Kellison, A. E., Appel, A. W., Tekriwal, M., & Bindel, D. (2023).** LAProof: A library of formal proofs of accuracy and correctness for linear algebra programs (`@kellison2023laproof`). *2023 IEEE 30th Symposium on Computer Arithmetic (ARITH)*, 36–43. [https://doi.org/10.1109/ARITH58626.2023.00021](https://doi.org/10.1109/ARITH58626.2023.00021)
- **Kennedy, A. B., Wirasaet, D., Begmohammadi, A., Sherman, T., Bolster, D., & Dietrich, J. C. (2019).** Subgrid theory for storm surge modeling (`@kennedy2019`). *Ocean Modelling*, 144, 101491. [https://doi.org/10.1016/j.ocemod.2019.101491](https://doi.org/10.1016/j.ocemod.2019.101491)
- **Kramer, S. C., & Stelling, G. S. (2008).** A conservative unstructured scheme for rapidly varied flows (`@kramer2008`). *International Journal for Numerical Methods in Fluids*, 58(2), 183–212. [https://doi.org/10.1002/fld.1722](https://doi.org/10.1002/fld.1722)
- **Lipton, R. J., Rose, D. J., & Tarjan, R. E. (1979).** Generalized nested dissection (`@lipton1979`). *SIAM Journal on Numerical Analysis*, 16(2), 346–358. [https://doi.org/10.1137/0716027](https://doi.org/10.1137/0716027)
- **LLVM Project. (2026).** *LLVM Language Reference Manual — Parameter Attributes (noalias)* (`@llvmLangRef`). [https://llvm.org/docs/LangRef.html](https://llvm.org/docs/LangRef.html)
- **Lottes, J. (2023).** Optimal polynomial smoothers for multigrid V-cycles (`@lottes2023`). *Numerical Linear Algebra with Applications*, 30(6), e2518. [https://doi.org/10.1002/nla.2518](https://doi.org/10.1002/nla.2518)
- **Lustig, D., Sahasrabuddhe, S., & Giroux, O. (2019).** A formal analysis of the NVIDIA PTX memory consistency model (`@lustig2019ptx`). *ASPLOS 2019*, 257–270. [https://doi.org/10.1145/3297858.3304043](https://doi.org/10.1145/3297858.3304043)
- **McCormick, S. F., Benzaken, J., & Tamstorf, R. (2021).** Algebraic error analysis for mixed-precision multigrid solvers (`@mccormick2021`). *SIAM Journal on Scientific Computing*, 43(5), S392–S419. [https://doi.org/10.1137/20M1348571](https://doi.org/10.1137/20M1348571)
- **Morales-Hernández, M., Sharif, M. B., Kalyanapu, A., Ghafoor, S. K., Dullo, T. T., et al. (2021).** TRITON: A multi-GPU open source 2D hydrodynamic flood model (`@morales2021`). *Environmental Modelling & Software*, 141, 105034. [https://doi.org/10.1016/j.envsoft.2021.105034](https://doi.org/10.1016/j.envsoft.2021.105034)
- **Mukunoki, D., Ozaki, K., Ogita, T., & Iakymchuk, R. (2021).** Conjugate gradient solvers with high accuracy and bit-wise reproducibility between CPU and GPU using Ozaki scheme (`@mukunoki2021`). *HPC Asia 2021*, 100–109. [https://doi.org/10.1145/3432261.3432270](https://doi.org/10.1145/3432261.3432270)
- **Napov, A., & Notay, Y. (2012).** An algebraic multigrid method with guaranteed convergence rate (`@napov2012`). *SIAM Journal on Scientific Computing*, 34(2), A1079–A1109. [https://doi.org/10.1137/100818509](https://doi.org/10.1137/100818509)
- **Napov, A., & Notay, Y. (2017).** An efficient multigrid method for graph Laplacian systems II: Robust aggregation (`@napov2017`). *SIAM Journal on Scientific Computing*, 39(5), S379–S403. [https://doi.org/10.1137/16M1071420](https://doi.org/10.1137/16M1071420)
- **Naumov, M., Arsaev, M., Castonguay, P., Cohen, J., Demouth, J., et al. (2015).** AmgX: A library for GPU accelerated algebraic multigrid and preconditioned iterative methods (`@naumov2015`). *SIAM Journal on Scientific Computing*, 37(5), S602–S626. [https://doi.org/10.1137/140980260](https://doi.org/10.1137/140980260)
- **Notay, Y. (2000).** Flexible conjugate gradients (`@notay2000`). *SIAM Journal on Scientific Computing*, 22(4), 1444–1460. [https://doi.org/10.1137/S1064827599362314](https://doi.org/10.1137/S1064827599362314)
- **Notay, Y. (2010).** An aggregation-based algebraic multigrid method (`@notay2010`). *Electronic Transactions on Numerical Analysis*, 37, 123–146. [https://etna.ricam.oeaw.ac.at/vol.37.2010/pp123-146.dir/pp123-146.pdf](https://etna.ricam.oeaw.ac.at/vol.37.2010/pp123-146.dir/pp123-146.pdf)
- **Notay, Y. (2012).** Aggregation-based algebraic multigrid for convection-diffusion equations (`@notay2012`). *SIAM Journal on Scientific Computing*, 34(4), A2288–A2316. [https://doi.org/10.1137/110835347](https://doi.org/10.1137/110835347)
- **Notay, Y., & Vassilevski, P. S. (2008).** Recursive Krylov-based multigrid cycles (`@notay2008`). *Numerical Linear Algebra with Applications*, 15(5), 473–487. [https://doi.org/10.1002/nla.542](https://doi.org/10.1002/nla.542)
- **NVIDIA Corporation. (2024a).** *CUDA C++ Programming Guide (Toolkit 12.4.1), Section: restrict* (`@cudaProgGuide`). [https://docs.nvidia.com/cuda/archive/12.4.1/cuda-c-programming-guide/index.html](https://docs.nvidia.com/cuda/archive/12.4.1/cuda-c-programming-guide/index.html)
- **NVIDIA Corporation. (2024b).** *NVIDIA Compute Sanitizer User Manual (CUDA 12.4.1 / 2024.1 series)* (`@computeSanitizer`). [https://docs.nvidia.com/compute-sanitizer/ComputeSanitizer/index.html](https://docs.nvidia.com/compute-sanitizer/ComputeSanitizer/index.html)
- **Platzek, F. W., Stelling, G. S., Jankowski, J. A., Patzwahl, R., & Pietrzak, J. D. (2016).** An efficient semi-implicit subgrid method for free-surface flows on hierarchical grids (`@platzek2016`). *International Journal for Numerical Methods in Fluids*, 80(12), 715–741. [https://doi.org/10.1002/fld.4172](https://doi.org/10.1002/fld.4172)
- **Qiang, W., Yang, G., Rong, Y., & Gu, R. (2026).** TensorLean: Formal verification of production GPU kernels (`@qiang2026tensorlean`). arXiv:2612.05654. [https://arxiv.org/abs/2612.05654](https://arxiv.org/abs/2612.05654)
- **Sanders, B. F. (2008).** Integration of a shallow water model with a local time step (`@sanders2008`). *Journal of Hydraulic Research*, 46(4), 466–475. [https://doi.org/10.3826/jhr.2008.3243](https://doi.org/10.3826/jhr.2008.3243)
- **Sañudo, E., et al. (2025).** IberSWMM+: A high-performance computing solver for 2D-1D pluvial flood modelling in urban environments (`@sanudo2025`). *Journal of Hydrology*, 651, 132603. [https://doi.org/10.1016/j.jhydrol.2024.132603](https://doi.org/10.1016/j.jhydrol.2024.132603)
- **Sehili, A., Lang, G., & Lippert, C. (2014).** High-resolution subgrid models: background, grid generation, and implementation (`@sehili2014`). *Ocean Dynamics*, 64(4), 519–535. [https://doi.org/10.1007/s10236-014-0693-x](https://doi.org/10.1007/s10236-014-0693-x)
- **Sharifian, M. K., Kesserwani, G., Chowdhury, A. A., Neal, J., & Bates, P. (2023).** LISFLOOD-FP 8.1: new GPU-accelerated solvers for faster fluvial/pluvial flood simulations (`@sharifian2023`). *Geoscientific Model Development*, 16(9), 2391–2413. [https://doi.org/10.5194/gmd-16-2391-2023](https://doi.org/10.5194/gmd-16-2391-2023)
- **Sim, S.-B., & Kim, H.-J. (2026).** Numerical differences and computational performance across floating-point precision configurations in a GPU-accelerated 1D–2D urban flood model (`@sim2026`). *Water*, 18(20), 2555. [https://doi.org/10.3390/w18202555](https://doi.org/10.3390/w18202555)
- **Stelling, G. S. (2022).** Boosted robustness of semi-implicit subgrid methods for shallow water flash floods in hills (`@stelling2022`). *Computers & Fluids*, 247, 105645. [https://doi.org/10.1016/j.compfluid.2022.105645](https://doi.org/10.1016/j.compfluid.2022.105645)
- **Stüben, K. (2001).** A review of algebraic multigrid (`@stuben2001`). *Journal of Computational and Applied Mathematics*, 128(1–2), 281–309. [https://doi.org/10.1016/S0377-0427(00)00516-1](https://doi.org/10.1016/S0377-0427(00)00516-1)
- **Tamstorf, R., Benzaken, J., & McCormick, S. F. (2021).** Discretization-error-accurate mixed-precision multigrid solvers (`@tamstorf2021`). *SIAM Journal on Scientific Computing*, 43(5), S420–S447. [https://doi.org/10.1137/20M1349230](https://doi.org/10.1137/20M1349230)
- **Tsai, Y.-H. M., Beams, N., & Anzt, H. (2023).** Three-precision algebraic multigrid on GPUs (`@tsai2023`). *Future Generation Computer Systems*, 149, 280–293. [https://doi.org/10.1016/j.future.2023.07.024](https://doi.org/10.1016/j.future.2023.07.024)
- **U.S. Army Corps of Engineers, Hydrologic Engineering Center. (2026a).** *HEC-RAS 2025 Beta Documentation: GPU Solver and Release Notes (through build 0.1.0.5048-dev)* (`@hecras2025`). [https://www.hec.usace.army.mil/confluence/hecras/latest/gpu-solver](https://www.hec.usace.army.mil/confluence/hecras/latest/gpu-solver) and [https://www.hec.usace.army.mil/confluence/hecras/latest/release-notes](https://www.hec.usace.army.mil/confluence/hecras/latest/release-notes)
- **U.S. Army Corps of Engineers, Hydrologic Engineering Center. (2026b).** *HEC-RAS River Analysis System, Version 7.0.2, Hydraulic Reference Manual and Release Notes* (`@hecras702`). [https://www.hec.usace.army.mil/confluence/rasdocs/rasrn/latest](https://www.hec.usace.army.mil/confluence/rasdocs/rasrn/latest)
- **Vanzo, D., Peter, S., Vonwiller, L., Bürgler, M., Weberndorfer, M., et al. (2021).** BASEMENT v3: A modular freeware for river process modelling over multiple computational backends (`@vanzo2021`). *Environmental Modelling & Software*, 143, 105102. [https://doi.org/10.1016/j.envsoft.2021.105102](https://doi.org/10.1016/j.envsoft.2021.105102)
- **Vetsch, D. F., Frei, S., Halso, M. C., Schierjott, J. C., Bürgler, M., & Vanzo, D. (2024).** BASEMENT v4—A multipurpose modelling environment for simulation of flood hazards and river morphodynamics across scales (`@vetsch2024`). *Advances in Hydroinformatics — SimHydro 2023*, Vol. 1, 125–138. [https://doi.org/10.1007/978-981-97-4072-7_8](https://doi.org/10.1007/978-981-97-4072-7_8)
- **Volp, N. D., van Prooijen, B. C., & Stelling, G. S. (2013).** A finite volume approach for shallow water flow accounting for high-resolution bathymetry and roughness data (`@volp2013`). *Water Resources Research*, 49(7), 4126–4135. [https://doi.org/10.1002/wrcr.20324](https://doi.org/10.1002/wrcr.20324)
