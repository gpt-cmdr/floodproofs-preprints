# Bit-Reproducible Local Time Stepping on a GPU for an Explicit Subgrid Shallow-Water Solver: Kernel Architecture, Exact-Arithmetic Conservation Lemmas, and Scaling from 25 Thousand to 5.37 Million Cells

**William M. Katzenmeyer, P.E., C.F.M.** · CLB Engineering Corporation ([https://clbengineering.com/llm-forward](https://clbengineering.com/llm-forward)) · ORCID: [0009-0009-3288-8204](https://orcid.org/0009-0009-3288-8204)

> **UNANNOUNCED LIVING PREPRINT — REVIEW DRAFT (v1, 2026-12-30)**
>
> Live on GitHub for technical review and not announced. It has not been peer reviewed. Two AI model families screened the first draft, and their reports are in [`screening/`](screening/). This revision responds to them and has not been screened again.
>
> **Experimental. Not for regulatory use.** `ras-commander-fast-unsteady` is **not** HEC-RAS. It is not affiliated with, reviewed by or endorsed by the U.S. Army Corps of Engineers Hydrologic Engineering Center (USACE HEC). It carries no P.E. seal and is not recognized for FEMA flood studies, permitting or any submittal that requires official HEC-RAS. The solver mode studied here is off by default and needs an explicit opt-in flag.
>
> **Evidence and authorship.** AI agents drafted this text and checked its numbers under the author's direction. A full line-by-line reading by the author has not been attested. Timing data and proofs are public at pinned commits. The raw parity logs are archived and not public, and they are labelled that way where they are used.

---

## Abstract

Local time stepping (LTS) lets a few small or fast cells take short steps while the rest of a flood mesh takes long ones. We describe a GPU implementation of LTS for an explicit, subgrid, staggered finite-volume shallow-water scheme, released as Mode 2b (`--physics ras2025-explicit`) of `fast-unsteady` v0.7.0. It follows the explicit scheme of the HEC-RAS 2025 development build `0.1.0.5048-dev`, whose own documentation describes LTS as a CPU optimization. The device code uses up to four power-of-two levels, an active set of wet cells plus three rings, and a device-side stop flag for overdrawn cells. It does arithmetic in the same order as the CPU engine without contracted multiply-adds. In quiet cloud runs, 16 of 16 CPU–GPU pairs and 11 of 11 A10–A100 pairs had identical saved bits.

Two public Lean 4 packs state twelve exact-arithmetic theorems. Three of them model parts of this kernel: the level assignment, the interior volume bookkeeping under LTS and a single-step volume balance. The other nine concern flux, redistribution and energy results that the kernel does not use, and we say which. Archived comparisons with `0.1.0.5048-dev` show close agreement on several example meshes, and also misses with rain, several levels and sloping cells. Seven complete plans from 25,462 to 5,365,818 cells ran on both GPUs. The largest is ten independent areas solved in turn, and the largest single connected mesh has 1,511,766 cells. Rain on a 507,853-cell mesh cost 8.7 to 13.8 times as much per step as an inflow-only case on the same mesh. The large runs have no hydraulic accuracy grade. We did not time LTS against global stepping, and a head-to-head timing against HEC-RAS 2025 on a cloud Windows GPU is deferred to v2.

---

## 1. Motivation and Positioning

### 1.1 Why explicit GPU solvers often use one global step

An explicit shallow-water step is limited by the time a wave needs to cross a cell. On an unstructured flood mesh the limit varies widely, because a narrow sliver beside a breakline or a deep channel cell can need a much shorter step than a floodplain cell. With one global step, the most limited cell sets the pace everywhere.

LTS removes that coupling. Sanders [@sanders2008] integrated a shallow-water model with a local time step. Dazzi et al. [@dazzi2018] added LTS to a GPU model on non-uniform structured grids and reported appreciable reductions in run time against global stepping. Hu et al. [@hu2022] combined LTS and GPU execution in a finite-volume model on unstructured triangular meshes and reported LTS gains of up to about five for their GPU versions, with little or no gain in an idealized dam break. **GPU LTS for shallow water is therefore not new, and we do not claim it is.**

It does have costs on a GPU. Cells must be sorted by level, each global step becomes many small kernel launches, and any decision that needs the host stalls the device. The HEC-RAS 2025 GPU documentation says that LTS is enabled by default on the CPU "but is practically infeasible on the GPU, and has not been implemented there" [@hecras2025gpu]. The same project documents a CPU LTS scheme with power-of-two levels and halo rules [@hecras2025lts]. Our question is narrow: can that kind of multi-level scheme run on a GPU and still save the same bits as a CPU run?

### 1.2 What this paper covers

Four related reports use the same software. This table shows which one owns which result.

| Report | Scope |
| :--- | :--- |
| Paper 1 [@paper1dw] | Single-plan, semi-implicit 2D diffusion wave with algebraic multigrid on the GPU, compared with HEC-RAS 7.0.2 (Mode 1) |
| Paper 2 [@paper2ensemble] | Multi-storm batches on one GPU, ensemble cost and shared-preconditioner theory. It first published the Mode 2b timing data, the CPU–GPU and A10–A100 bit pairs, the large-plan scaling results and the HEC-RAS 7.0.2 timing context that Section 5 reuses |
| **Paper 3 (this paper)** | Mode 2b: GPU LTS design, explicit subgrid kernels, the LTS and conservation lemmas, agreement with HEC-RAS 2025 `0.1.0.5048-dev`, and a closer per-step and CPU analysis of the Paper 2 runs |
| Paper 4 (separate draft, in review) | A technical note on CPU parity and boundary checks for the semi-implicit solver. It is not part of the published set yet and is not cited as evidence here |

Mode 1 and Mode 2b answer different questions. Mode 1 solves semi-implicit equations and is graded against HEC-RAS 7.0.2. Mode 2b solves an explicit scheme, is graded only against one HEC-RAS 2025 development build, and [claims nothing about HEC-RAS 6.x or 7.0.2](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/docs/ras2025-explicit.md#L3-L7). It handles one storm on one device. Batching storms belongs to Paper 2.

### 1.3 Contributions

1. A description of a released GPU LTS design, anchored to source lines, that keeps the CPU's operation order (Section 2).
2. A plain-language reading of two public Lean 4 packs, with a statement for every theorem of whether the shipped kernel uses it (Section 3).
3. A summary of archived agreement and disagreement with HEC-RAS 2025 `0.1.0.5048-dev` (Section 4).
4. A closer look at the Mode 2b runs first reported in Paper 2, by step, by GPU and against the CPU engine (Section 5). It adds no new runs.

---

## 2. Multi-Level GPU Local Time Stepping Architecture

All source links point to the published v0.7.0 release [@fastunsteady070] at commit `e6fd5c8a`. The GPU engine is one file, [`ras2025_lts.cu`](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu). The CPU engine is in [`crates/fast-unsteady-swe-mode2/src/ras2025/`](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/tree/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-swe-mode2/src/ras2025).

### 2.1 The scheme

Cells hold a water volume and faces hold a normal velocity `u`. Stage and wetted surface come from stored volume–elevation tables. Face area and a friction measure come from stored face tables. This is the subgrid idea of Casulli [@casulli2009] on a staggered layout. The [release documentation](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/docs/ras2025-explicit.md#L34-L60) gives the full rules. In short:

1. **Face stage** is the stage of the upstream cell. When `u = 0` it is the higher of the two.
2. **Cell velocity** is a weighted least-squares fit to the cell's face velocities.
3. **Advection** is an upwind balance of momentum inflow, in the manner of conservative staggered schemes [@kramer2008].
4. **Velocity step** treats friction implicitly. For an interior face it gives a provisional velocity:

```text
u' = (u - dt*g*Δη/d + dt*(C1 - (1-θ)*C0*u)) / (1 + dt*K*|V|/X^(4/3) + dt*θ*C0)        (Eq. 1)
```

5. **Volume step** adds sources and rain and takes out the net flow through faces and culverts:

```text
Vol_i' = Vol_i + dt_i * (S_i + R_i - Σ_f s_{i,f} * q_f - B_i)                         (Eq. 2)
```

Here `Δη` is the stage difference, `d` the distance between centres along the face normal, `C0` and `C1` the water and momentum inflow per unit of water at the face, `θ` the plan's implicit share of advection, `V` the speed at the face, and `K` and `X` the friction constant and the friction measure. `S_i` is the source flow, `R_i` the rain the cell takes, `s_{i,f}` the outward sign of face `f` and `B_i` the net outflow through culvert barrels. `q_f` is the [stored face discharge](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L308-L334). It equals `A_f*u_f` at interior faces and stage lines. Inflow and normal-depth lines set it directly.

Two rules finish the velocity step. A face whose donor cell is dry gets zero velocity. Otherwise the velocity is multiplied by a damping factor, which is 1 unless the plan sets a least outflow step (Section 2.2). Eq. 1 is [`velocity_one`](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L586-L625) and Eq. 2 is [`fill_one`](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L627-L641).

**This is not an f-wave or HLL scheme.** The kernel never forms a Riemann flux. That matters when reading Section 3.

With the plan switch `Use FBF` on, a step is half a volume step, a velocity step and half a volume step. With it off, a step is a volume step and then a velocity step.

### 2.2 Level assignment

A plan asks for one to four levels (`LtsLevels1` to `LtsLevels4`) or for `GlobalStepping`, which is [a separate setting and not the same as one level](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/docs/ras2025-explicit.md#L112-L115). [Level 1 is the finest](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L1092-L1130). For a global step `g` and `L` levels, a cell at level `l` steps with

```text
dt_l = g / 2^(L - l),     l = 1, ..., L                                              (Eq. 3)
```

Levels are set in four passes.

1. **Limits.** Each active cell gets a [wave limit and an outflow limit](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L651-L677). The smaller, times the plan's safety factor, is the longest step the cell allows. If the plan sets a least outflow step, a cell that is only slightly wet gets a floor under its outflow limit, and the velocities that drain it are damped by the same ratio. With diffusion on, a mixing limit also bounds the global step, but not the levels.
2. **Raw level.** Each cell takes the [coarsest level its own limit allows](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L1092-L1106).
3. **Face level.** Each face takes the [finer level of its two cells](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L1117-L1130).
4. **Cell level.** Each cell takes the finest level among its faces. Each culvert barrel also [caps both of its end cells](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L1023-L1032) at the finer of their two raw levels. On the first attempt other faces can still make one end finer than the other. When a step is refined or retaken, the kernel [ties the two raw levels](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L1033-L1043) to the finer level reached and spreads the levels again.

After pass 4, a cell never steps more coarsely than any of its faces. Every cell therefore sees the same flow at a shared face that its neighbour sees. Section 3.2 connects this rule to a proved statement.

The global step is limited by the most restricted cell at the finest level, times `2^(L-1)`. Time is counted in whole ticks of 100 ns. From one step to the next the length [may grow](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-swe-mode2/src/ras2025/run.rs#L188-L206) by a twentieth, rounded down to whole ticks, and always by at least one tick. When eight or fewer steps remain in a base time step, the rest is divided into nearly equal whole-tick steps. For example, 11 ticks at a stable step of 10 become 5 and 6. The limits are computed again before each step. Base steps end on whole ticks, so saved rows fall exactly on output times.

**Table 1.** One global step with three levels and `Use FBF` off. `V` marks a volume update.

| Level | Step length | Tick 1 | Tick 2 | Tick 3 | Tick 4 |
| :--- | :--- | :---: | :---: | :---: | :---: |
| 1 (finest) | `g/4` | V | V | V | V |
| 2 | `g/2` | | V | | V |
| 3 (coarsest) | `g` | | | | V |

### 2.3 Work only where there is water

A run without rain computes the wet cells, the cells at boundaries, sources and culvert ends, the cells beside faces that start open, and [three rings of neighbours](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L1476-L1519). The device finds them with three passes over the mesh and compacts the flags into sorted index lists. The release documentation states that [this filter changes no bit of a result](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/docs/ras2025-explicit.md#L82-L83). A plan with rain processes every cell, because any cell may become wet. Processing a cell does not mean that it takes rain (Section 2.5). Section 5.3 shows how much that costs.

Cells and faces are then [sorted by level with a counting sort](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L1521-L1565), so that each kernel launch covers one level. The step lengths sit in device memory. [One launch sequence](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L1666-L1797) covers a whole global step with no host synchronization inside it.

### 2.4 Overdrawn cells, retakes and refusals

An explicit step can ask a cell for more water than it holds. The CPU engine stops at the first local step where this happens, so the GPU must stop at the same place to keep the same bits. The fill kernel raises a flag, a one-thread kernel arms a stop, and [every later kernel of the step returns at once](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L1434-L1460). The host reads one flag when the sequence ends.

[The step logic](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L2005-L2067) then restores the saved state, moves each short cell one level finer and tries again. At most three refinements count in one step. If a cell is still overdrawn after that, if any stage moved more than 0.25 m, or if any value is not finite, the step is refused and retaken at half its length.

Rain changes the count. A dry cell that takes no part of its own starts [two levels above the coarsest](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L1092-L1106). Moving it down to the coarsest level [does not count](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L1173-L1186) toward the three. Making it finer than that does. In a plan with rain, a step that overdraws a cell already at the finest level is refused at once.

The receipts report every repeated attempt as `refined_steps`, whether or not it counted toward the three, and every refusal as `refused_steps`. On the Iao example they show 78,444 refined attempts and 7,059 refusals over 124,330 accepted steps, so this path is far from rare (archived receipts).

### 2.5 Forcing and physics

| Feature | What the release does | Source |
| :--- | :--- | :--- |
| Culverts | One flow per barrel from precomputed HDS-5 inlet and outlet-control tables. The same number leaves one cell and enters the other. Box and circular barrels with ten listed openings | [docs](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/docs/ras2025-explicit.md#L167-L212), [kernel](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L361-L465) |
| Rain | Constant or gridded rates in inches per hour, with no infiltration. A cell takes rain only if one of its faces is marked as able to carry water. Rain that starts on dry ground can miss cells for one global step, and the run records it as `rain_not_taken_ft3` | [docs](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/docs/ras2025-explicit.md#L214-L243), [kernel](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L863-L889) |
| Turbulent diffusion | Smagorinsky-type viscosity with longitudinal and transverse terms | [docs](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/docs/ras2025-explicit.md#L91-L110), [kernel](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L754-L860) |
| Stage boundaries | A prescribed stage outside a line of faces, with flow in either direction | [docs](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/docs/ras2025-explicit.md#L137-L155), [kernel](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L561-L584) |
| Infiltration | None. A file that names a loss is refused | [source](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-swe-mode2/src/ras2025/infiltration.rs) |

**Independent areas.** A file may hold several unconnected 2D areas. Each gets its own clock, levels, retries and volume ledger. The GPU [solves them one after another](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-swe-mode2/src/ras2025/multi_area.rs#L484-L495) and frees one area before the next, so peak memory follows the largest area and not the sum.

**Refusals.** The loader rejects unsupported inputs before it writes output. One case matters in Section 5. The loader follows the perimeter faces of an area around one closed ring. If that ring closes and leaves other perimeter faces unused, the file is refused with the message ["the area has holes"](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-swe-mode2/src/ras2025/lines.rs#L15-L44). A true hole causes this, and so does one "area" made of several disjoint pieces. Open and self-touching perimeters have messages of their own. The solver stops and does not guess.

### 2.6 How the bits stay the same

Four rules make a GPU run save the bits of a CPU run.

- **One writer for hydraulic state.** A thread writes the volume, stage, velocity or flow of its own cell or face only. A cell sums its faces in list order inside one thread. Threads do share some integer levels and flags through atomics, but no floating-point sum does.
- **Reductions that do not depend on timing.** The time-step search reduces with [minima only](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L679-L716), whose result does not depend on order. Rain totals are floating-point sums across cells, so both engines add them over the same [fixed tree of 256-entry blocks](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L1272-L1300). The [boundary and source ledger](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/ras2025_lts.cu#L724-L752) is added by one device thread in mesh order.
- **No contraction.** The [build script](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-gpu-dw-cuda/cuda/build_plugin.sh#L115-L146) compiles the plugin with `-fmad=false` and host code with `-ffp-contract=off`. If `cuobjdump` is installed, the script also inspects the PTX and fails on a contracted `fma.rn.f64`. Without that tool it skips the inspection.
- **Binary64 state.** Volumes, stages, velocities and flows are computed in double precision. Depths, velocities and flows are saved in single precision.

For the cloud builds in Section 5, the archived scans found zero fused multiply-adds in user and library PTX and zero in the host code of the plugin and the program. **The GPU machine code is not free of fused instructions.** The scanner counted 1,452 on the A10 build and 1,476 on the A100 build and attributes them to the hardware sequences for division and square root. The claim is about contraction in the PTX and host code only.

An optional setting captures one global step as a CUDA graph and replays it. It is off by default and was off in every timing below. In one archived pilot on Iao it raised peak memory from 673.6 MiB to 23,025.6 MiB with the same saved values.

One sentence in the release's own list of [known gaps](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/docs/ras2025-explicit.md#L512-L514) says that the search for the shortest limit runs on one device thread. The source and [an earlier section of the same document](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/docs/ras2025-explicit.md#L488-L494) show a parallel reduction. We follow the source.

---

## 3. Machine-Checked Exact-Arithmetic Conservation and LTS Properties (Lean 4)

Two public proof packs in the FloodProofs repository [@floodproofs] are relevant. Links point to commit `475c7cb8`. Each pack holds six theorems at claim level L1, which means **exact real arithmetic on a mathematical model**. No theorem mentions the compiled program, and none was written about `ras2025_lts.cu`.

### 3.1 Registry status

| Pack | Theorems | Registry item | Receipt |
| :--- | ---: | :--- | :--- |
| [`lts_drd_conservation`](https://github.com/gpt-cmdr/floodproofs/tree/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/lts_drd_conservation) | 6 | [L1](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/registry/items/thm-lts-drd-conservation.json) | [Pass, 2026-12-27](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/registry/certificates/20261227T001946Z-ce47fc32.json), commit `0e2a0cda` |
| [`subgrid_fwave_conservation`](https://github.com/gpt-cmdr/floodproofs/tree/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/subgrid_fwave_conservation) | 6 | [L1](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/registry/items/thm-subgrid-fwave-conservation.json) | [Pass, 2026-12-26](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/registry/certificates/20261226T235959Z-9fd6b39c.json), commit `b3cd457b` |

Both receipts record tier A, Lean 4.36.0, a `bubblewrap` sandbox and paranoid mode. The Git tree of each pack at `475c7cb8` is identical to the tree at its receipt commit. Both pack READMEs predate these receipts. The one for `lts_drd_conservation` still says "pending Tier A attestation". The one for `subgrid_fwave_conservation` calls itself a draft and defers its status to the repository's receipts. The [repository README](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/README.md) records the later pass. We rechecked file hashes for this paper. We did not rerun the proofs.

### 3.2 Local time stepping and redistribution

**Table 2.** The six theorems in [`Challenge/Conservation.lean`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/lts_drd_conservation/Challenge/Conservation.lean) of `lts_drd_conservation`.

| Theorem | What it says, in plain words | Used by the Mode 2b kernel? |
| :--- | :--- | :--- |
| [`lts_substep_mass_telescoping`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/lts_drd_conservation/Challenge/Conservation.lean#L80-L93) | Fix the levels for one macro step. Let each cell's period divide the period of its faces, and let a face hold its flux through each of its blocks. Then both cells of a face book the same volume by the end of the macro step, and interior changes sum to zero. If all fluxes are zero, no cell changes at any tick | **Yes, as a model** of interior volume bookkeeping (see below) |
| [`lts_halo_admissibility_and_work_bound`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/lts_drd_conservation/Challenge/Conservation.lean#L129-L138) | Take the finer raw level at each face, then the finest face level at each cell. The result satisfies the period condition above. It costs exactly the sum of `2^(top - level)` cell updates. If any cell ends above the finest level, that is strictly fewer than updating every cell at every tick | **Yes, as a model** of passes 3 and 4 in Section 2.2 |
| [`drd_srd_mass_conservation_and_operator_psd`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/lts_drd_conservation/Challenge/Conservation.lean#L295-L309) | State and delta redistribution over overlapping neighbourhoods keep total volume, given positive storage and self-membership. The operator is symmetric and positive semidefinite | No. Mode 2b does no redistribution |
| [`srd_equals_drd_plus_antisymmetric_exchange_and_blend`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/lts_drd_conservation/Challenge/Conservation.lean#L377-L394) | State redistribution is delta redistribution plus an antisymmetric exchange. Symmetric pair weights keep volume. A two-cell example shows that blending cell by cell can break it | No |
| [`drd_lake_at_rest_vs_srd_disturbance`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/lts_drd_conservation/Challenge/Conservation.lean#L410-L423) | Delta redistribution leaves a state with zero increments alone. A two-cell shoreline example shows that state redistribution can disturb it | No |
| [`srd_merged_volume_positivity_and_drd_nonpositivity_witness`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/lts_drd_conservation/Challenge/Conservation.lean#L435-L449) | Nonnegative merged volumes give nonnegative depths under state redistribution. A two-cell example shows that delta redistribution can go negative | No |

**How the first two map to the kernel.** This mapping is our reading of the source. It is not a Lean theorem.

- With `Use FBF` off, a face renews its flow at the start of each of its own periods and each cell fills at the end of its period. That is the schedule in the first theorem, except that Lean books a cell's volume at the start of the interval and the kernel at the end. The totals are the same.
- With `Use FBF` on, faces renew their flow in the middle of their period, and each cell fills twice per period with half its step. Take half of the finest step in use as Lean's base step `dt`. Let `m` be the finest level in use and `M` the coarsest. A cell or face at kernel level `l` gets Lean level `l - m`, and Lean's `top` is `M - m + 1`. One Lean block then lasts **half a face period**. The kernel renews a flow only at odd multiples of that half period, so the flow is constant on every block, and neighbouring blocks may repeat the same value. Each half-step fill covers one Lean cell period.
- Both readings cover completed steps only, on interior faces whose two cells take part.
- The second theorem covers the plain halo rule. The kernel also treats cells outside the active set as coarsest, applies the culvert rules of Section 2.2 and lets dry cells in rain start above the coarsest level. Those additions are outside the theorem.

The work bound counts cell updates in the model. **It is not a statement about run time on a GPU.**

### 3.3 Shared faces, HLL donors and f-waves

**Table 3.** The six theorems in [`Challenge/Conservation.lean`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/subgrid_fwave_conservation/Challenge/Conservation.lean) of `subgrid_fwave_conservation`.

| Theorem | What it says, in plain words | Used by the Mode 2b kernel? |
| :--- | :--- | :--- |
| [`subgrid_mass_telescoping`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/subgrid_fwave_conservation/Challenge/Conservation.lean#L98-L102) | One signed flux per face, taken from one cell and given to the other, sums to zero over the mesh. After an update, total volume changes only by the boundary term | **Yes, as a model** of one update at a single common step |
| [`secant_thrust_identity_and_bounds`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/subgrid_fwave_conservation/Challenge/Conservation.lean#L14-L17) | For a face area that never decreases with stage, the difference in static thrust equals a mean area times the stage difference. The end areas bound that mean | No. The kernel uses a stage gradient, not a thrust |
| [`multi_pond_c_property`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/subgrid_fwave_conservation/Challenge/Conservation.lean#L46-L54) | Ponds at rest stay at rest, including two ponds at different levels behind a dry sill, for any flux that is consistent on identical still states | No. It assumes a two-state flux function that the kernel does not have |
| [`hll_branch_free_positivity`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/subgrid_fwave_conservation/Challenge/Conservation.lean#L110-L113) | An HLL mass flux splits into two nonnegative donors. A step that fits the sum of a cell's donors into its volume leaves that volume nonnegative | No. The kernel limits outflow and retakes steps instead |
| [`hll_vs_fwave_sonic_defect`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/subgrid_fwave_conservation/Challenge/Conservation.lean#L159-L165) | Gives the exact difference between an HLL mass flux and a two-wave f-wave trace, including both sonic limits | No |
| [`switching_damped_energy_dissipation`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains/subgrid_fwave_conservation/Challenge/Conservation.lean#L198-L205) | For a fixed linear implicit–explicit recurrence, a discrete energy does not grow, even if a positive semidefinite damping matrix changes each step | No. The kernel has no such recurrence |

The f-wave and HLL results belong to the wider study of explicit subgrid schemes. The release documents an HLL donor split in a [separate experimental engine](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/crates/fast-unsteady-swe-mode2/README.md#L43) that this paper does not evaluate. We include all six statements so that no reader takes the pack's name as a claim about Mode 2b.

A still lake does stay still in Mode 2b, for a simpler reason. If `u = 0` everywhere and the two stages at an open face are equal, every term in the numerator of Eq. 1 is zero. If two ponds sit below a dry sill, the face area is zero and the kernel sets `u = 0`. This follows from reading the source and is not a Lean result.

### 3.4 Frozen files

**Table 4.** SHA-256 values from each pack's `spec/SHA256SUMS.txt`, recomputed from the public files. The manifests hold eight files each. This table lists the statements and the comparator settings.

| File | SHA-256 |
| :--- | :--- |
| `lts_drd_conservation/Challenge/Conservation.lean` | `083debb0460035ac10a14be7bf028c8a5a66c71e0698a5ac8c17ca7fb0e04ed0` |
| `lts_drd_conservation/FloodLeanLtsDrdConservation/Spec/Lts.lean` | `0d161213e033fcbdd17e99606070f51e0e6272fc38da62df4984649256c85065` |
| `lts_drd_conservation/FloodLeanLtsDrdConservation/Spec/Redistribution.lean` | `8fb49f4dc7f1158c21e42f447fcd80e557968a83add0b843ce10209172f392d4` |
| `lts_drd_conservation/comparator.json` | `f3b7b2c265981fa6b11654edfe13a59c795a0597c680de75b00598ee6b0a7fcc` |
| `subgrid_fwave_conservation/Challenge/Conservation.lean` | `88be685799424879105130f800ac4d390999e4ac2e15eeb71f7fac68cbdcf69f` |
| `subgrid_fwave_conservation/FloodLeanSubgridFwaveConservation/Spec/Dynamics.lean` | `db4f49baf04c589f694b3915bcbc5ac5a403f2ce078c0a9c60aab12369aa481d` |
| `subgrid_fwave_conservation/FloodLeanSubgridFwaveConservation/Spec/Hydraulics.lean` | `33c62c5cd9269d0b6f37c01f833f2a3277bb0527061e22135bfb0edf50bc6e59` |
| `subgrid_fwave_conservation/comparator.json` | `825839c62a2cd989968fc2bad95166deb1642b6b4b2da9f91f10cc4b5bf80993` |

### 3.5 What Lean does NOT prove

| Question | Status |
| :--- | :--- |
| Does the compiled CUDA or Rust code match the model? | Not proved. The mapping in Section 3.2 is a reading of the source |
| Does volume close in floating point? | Not proved. Archived receipts report relative volume errors no larger than 3.1e-13 across the GPU runs in Section 5 |
| Do inflows, rain, sources, culverts, retakes and level changes conserve volume? | Not covered. The LTS theorem fixes the levels and has interior faces only |
| Is the LTS scheme stable, accurate or convergent? | Not proved |
| Does LTS run faster? | Not proved and not measured here |
| Do cells stay nonnegative in Mode 2b? | Not proved. The HLL budget theorem concerns a different flux |
| Are CPU and GPU bits equal? | Tested on listed runs, not proved |
| Does the scheme match HEC-RAS 2025 or a real flood? | Not proved. Section 4 gives comparisons with one development build. No field data were used |

---

## 4. Agreement with HEC-RAS 2025 `0.1.0.5048-dev`

### 4.1 What kind of evidence this is

The reference is a development build of HEC-RAS 2025, run as a black box on a workstation. The [release documentation](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/blob/e6fd5c8aa7b6b4181ac049bff0941779f5e54db2/docs/ras2025-explicit.md#L288-L435) publishes the results. The raw logs are an **archived record that is not public**, and we checked the figures below against it. **A dagger (†) marks a figure that appears only in the archive.** Where the documentation gives a rounded bound instead, we quote that too. Four limits apply to everything in this section.

- The grades were made on development branches that were later merged into the release. The merged code was checked against CPU references for identical bits. It was not graded again against HEC-RAS 2025.
- Most grades came from CPU runs. They carry over to the GPU only through the bit comparisons in Section 4.5.
- Most examples were examined while the rules were being worked out. They are not blind tests. Hold-out cases are marked.
- The reference does not repeat itself on every example, so a difference can come from either program.

The base scheme was checked with culverts removed from Tulsa. With three levels, Tulsa, Escondida Creek (2,657 cells) and Tuolumne (25,462 cells) agree within 0.0001 ft at 99 % of wet depths, with largest differences of 0.035, 0.009 and 0.086 ft. **Iao is the exception.** At three levels over 10 h it differs by 0.27 ft at 99 % and by up to 1.65 ft. The documentation reports that two builds of our own program differing only in the last bits of a cube root part by about as much there. After 10 h the reference stops updating that example's inflow and the two programs solve different floods.

### 4.2 Culverts: Tulsa, 17 barrels

The unmodified Tulsa example has 1,651 cells, 17 culvert barrels, an 8 h event and three levels. Four one-core reference runs differ from each other by up to 0.054 ft.

| Compared with | Depth, 99 % (ft) | Depth, largest (ft) | Barrel flow, 99 % (ft³/s) | Barrel flow, largest (ft³/s) |
| :--- | ---: | ---: | ---: | ---: |
| Reference run 1 | 0.0021 | 0.054 | 13 | 61 |
| Reference run 2 | 0.0022 | 0.026 | 9.0 | 17 |
| Reference run 3 | 0.0012 | 0.007 | 0.15 | 0.41 |
| Reference run 4 | 0.0012 | 0.007 | 0.12 | 0.81 |
| *Run 1 against run 3 (reference only)* | 0.0021 | 0.054 | 13 | 61 |

Our result lies about as far from each reference run as those runs lie from each other. Reference runs on four cores, as the plan requests, differ by up to 0.49 ft from the one-core runs and from ours. Of 1,000 random barrels drawn after the tables were settled, 91.3 % matched within 0.01 % of flow and 99.7 % within 1 %, with a worst case of 4.8 %. Some circular barrels blocked by a quarter or more are off by up to 29 %, and some steep uphill barrels by up to 16 %.

### 4.3 Stage lines and diffusion: Muncie and Berryessa

**Neither of these examples tests LTS.** Both request `GlobalStepping`.

**Muncie** (7,257 cells, 24 h, stage lines and diffusion) gave 69,861 wet depths. Of these, 99.9 % agree within 6.1e-5 ft† (0.0001 ft in the documentation), which is one single-precision step at that elevation. The largest difference is 0.080 ft, in cells that are just getting wet, and it is gone by the next hour. Every cell is wet or dry alike at every hour. Refused steps numbered 38 here and 34 in the reference.

**Berryessa** (45,971 cells) cannot be graded as shipped past 160 s. The reference run saves rows to 180 s† and then stops with "Could not honor Courant condition". Up to 160 s, with at most 19 wet cells, depths agree within 9.2e-5 ft† (0.0001 ft in the documentation). Between 160 s and 180 s they part by up to 0.80 ft†. The shipped inflow enters over dry faces at an implied velocity above 400,000 ft/s. When that inflow is scaled by 1.000000001, the reference parts from its own earlier run by up to 2 ft within 20 s. Under the same change our own result moves by about 0.2 ft† over that time and by about 1 ft† later. These runs show how sensitive the results are to a tiny change of input. They do not test whether either program repeats itself on identical input. We give no grade past 160 s. A modified start, with water standing 20 ft over the inflow, is well behaved. Over 1 h all 318,646 wet depths agree within 1.5e-5 ft† (0.00002 ft in the documentation).

On made-up 15-cell meshes, hold-out cases matched within 0.0001 ft in 114 of 115 stage-line cases and 156 of 160 diffusion cases.

### 4.4 Rain: the weakest area

**Table 5.** Short rain cases. Each entry counts the cases in which 99 % of wet depths, or every wet depth, lie within 0.0001 ft.

| Cases | Number | 99 % | Every cell |
| :--- | ---: | ---: | ---: |
| 15 level cells, random | 229 | 226 | 225 |
| 15 sloping cells, random | 141 | 111 | 111 |
| Violent rain beside fast water | 50 | 49 | 49 |
| Rain into dry pits | 50 | 48 | 48 |
| Tulsa without culverts, 1 / 2 / 3 levels | 72 / 80 / 96 | 72 / 80 / 85 | 71 / 66 / 45 |
| Iao, 1 / 2 / 3 levels | 66 / 39 / 39 | 66 / 33 / 30 | 62 / 22 / 16 |
| Escondida Creek, 1 / 2 / 3 levels | 101 / 35 / 35 | 89 / 25 / 26 | 50 / 10 / 10 |
| *Hold-out, random cells (in the first two rows)* | 60 | 57† | 57 |
| *Hold-out, Iao and Escondida Creek (in their rows)* | 60 | 46 | 25† |

**The misses grow with the number of levels.** With three levels, only 45 of 96 Tulsa cases, 16 of 39 Iao cases and 10 of 35 Escondida Creek cases match in every cell. Sloping cells also miss: 30 of 141 random cases, of which 27 involve a trickle of inflow and miss without rain too. Escondida Creek stages are saved in steps of about 0.0005 ft. If that step is allowed for, 56 of the 60 terrain hold-out cases agree at 99 %.

Longer three-level runs drift further, by up to 0.05 ft at 99 % and about 0.6 ft in a single cell. On Tulsa, with three levels and 2 in/hr or gridded rain, the reference moves by a similar amount when its own rain changes by one part in a million. With light rain or one level it hardly moves, so there the difference is ours. Five long reference runs† did not finish and have no grade.

**Infiltration is refused.** Build `0.1.0.5048-dev` has no loss input, so there is nothing to compare. A user who needs losses must subtract them first and supply the remainder as gridded rain.

### 4.5 Identical bits

| Comparison | Result | Record |
| :--- | :--- | :--- |
| CPU and A10, 8 inputs at 1 and 8 threads | 16 of 16 | [Public](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/papers/multi_storm_ensemble_batched_engine/data/mode2_pairs.csv) |
| A10 and A100, 11 inputs | 11 of 11 | [Public](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/papers/multi_storm_ensemble_batched_engine/data/mode2_pairs.csv) |
| Rain cases: Windows and Linux CPU, host reference, GPU with graphs off and on | 57 of 57 | Archived, not public |

The public comparisons cover dataset paths, types, shapes and bytes, numeric attributes, step counts and volume ledgers. Whole-file hashes match between the two GPUs. They differ between CPU and GPU because the file records which engine wrote it. The CPU control for Cummins covers a separate 16 s window and not the full 600 s plan. The full Cummins, Escondida, MIDG02 flow and ten-area Guadalupe runs were paired between GPUs only.

Identical bits mean the GPU reproduces the CPU engine. They do not mean either is right.

---

## 5. Quiet-Cloud Scaling and Context

### 5.1 Setup and definitions

The runs come from the public Stage C data [@paper2ensemble], in [`mode2.csv`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/papers/multi_storm_ensemble_batched_engine/data/mode2.csv), [`mode2_areas.csv`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/papers/multi_storm_ensemble_batched_engine/data/mode2_areas.csv), [`single_storm.csv`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/papers/multi_storm_ensemble_batched_engine/data/single_storm.csv) and [`native.csv`](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/papers/multi_storm_ensemble_batched_engine/data/native.csv). No solver was run for this paper. The GPUs were a 24 GB NVIDIA A10 (PCIe) and a 40 GB NVIDIA A100 (SXM4) on separate Lambda virtual machines. CPU controls ran on the A10 host. One solve ran at a time. Most entries are single runs, so small differences carry little weight.

- **Solve time** covers engine construction, warm-up, stepping, retakes and collection of saved states. **Wall time** covers the whole process, including file input and output.
- **Nominal cell-steps/s** is total mesh cells × accepted global steps / `solve_s`. Warm-up steps count. For several areas, the products are summed before dividing.
- **Real-time factor** is simulated time divided by wall time.

**The nominal rate is not a count of physical updates.** It counts dry cells that the active filter skipped. It omits the extra local steps of finer levels and all retaken steps. The receipts have no count of updates by level. Compare rates only between runs of the same plan.

### 5.2 Seven complete plans

**Table 6.** All seven requested three levels (`LtsLevels3`), started dry and had zero warm-up. Rates are in millions of nominal cell-steps per second. ms/step is per accepted area step. Peak memory is device-wide.

| Plan | Cells | Window (s) | Steps | GPU | Solve (s) | Wall (s) | M cell-steps/s | ms/step | Peak MiB | Real time |
| :--- | ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Tuolumne | 25,462 | 86,400 | 78,808 | A10 | 91.45 | 91.69 | 21.94 | 1.160 | 705.6 | 942× |
| Tuolumne | 25,462 | 86,400 | 78,808 | A100 | 79.80 | 80.19 | 25.15 | 1.013 | 982.4 | 1,077× |
| Kalamazoo | 48,124 | 1,800 | 8,284 | A10 | 7.19 | 7.52 | 55.46 | 0.868 | 747.6 | 239× |
| Kalamazoo | 48,124 | 1,800 | 8,284 | A100 | 6.70 | 7.22 | 59.49 | 0.809 | 1,024.4 | 249× |
| MIDG02, rain | 507,853 | 2,160 | 8,633 | A10 | 186.13 | 189.16 | 23.56 | 21.560 | 1,549.6 | 11.4× |
| MIDG02, rain | 507,853 | 2,160 | 8,633 | A100 | 81.67 | 85.83 | 53.68 | 9.461 | 1,826.4 | 25.2× |
| MIDG02, inflow only | 507,853 | 2,160 | 8,640 | A10 | 13.53 | 16.53 | 324.30 | 1.566 | 1,529.6 | 131× |
| MIDG02, inflow only | 507,853 | 2,160 | 8,640 | A100 | 9.40 | 13.35 | 466.66 | 1.088 | 1,806.4 | 162× |
| Galveston, rain | 533,639 | 360 | 1,437 | A10 | 41.71 | 43.45 | 18.38 | 29.029 | 1,355.6 | 8.3× |
| Galveston, rain | 533,639 | 360 | 1,437 | A100 | 18.82 | 21.25 | 40.74 | 13.100 | 1,632.4 | 16.9× |
| Cummins, rain | 1,511,766 | 600 | 599 | A10 | 35.96 | 44.69 | 25.18 | 60.040 | 3,355.6 | 13.4× |
| Cummins, rain | 1,511,766 | 600 | 599 | A100 | 14.27 | 25.64 | 63.47 | 23.819 | 3,632.4 | 23.4× |
| Guadalupe, ten areas, inflow only | 5,365,818 | 1,200 | 11,797 | A10 | 24.47 | 55.66 | 260.39 | 2.074 | 2,615.6 | 21.6× |
| Guadalupe, ten areas, inflow only | 5,365,818 | 1,200 | 11,797 | A100 | 16.83 | 56.77 | 378.53 | 1.427 | 2,892.4 | 21.1× |

**Three cautions about size.** First, the 5,365,818-cell row is ten independent areas solved one after another. Its largest area has 1,063,548 cells. The largest single connected mesh that ran is Cummins, with 1,511,766 cells. Second, the original single-area Guadalupe file was refused on both cards before the engine was created, because its perimeter is ten separate rings. The ten-area file changed both the geometry and the forcing, so it is not a rerun of that model. Third, `LtsLevels3` is what each plan requested. We cannot show how many cells used each level.

**These large windows have no hydraulic accuracy grade.** None of the seven runs was compared with a reference solution. The Tuolumne agreement in Section 4.1 came from a separate test and does not transfer to this receipt.

### 5.3 What the numbers show

**Rain costs more than mesh size.** MIDG02 ran with the same 507,853 cells under two forcings, for 8,633 steps with rain and 8,640 with inflow only. The rain case took 13.8× as long per step on the A10 and 8.7× on the A100. With rain the kernel processes every cell. The inflow case starts dry and can skip cells that water has not reached, so its higher nominal rate probably reflects skipped cells. The receipts do not record active-cell counts. Forcing and flow both differ between the two cases, so the ratio does not measure the filter alone.

**The faster card helps when there is work to do.** The A100 solved the three large rain cases 2.2 to 2.5 times as fast as the A10: 2.28× on MIDG02 rain, 2.22× on Galveston and 2.52× on Cummins. On Tuolumne and Kalamazoo the gain was only 1.15× and 1.07×. A likely reason is that small active sets leave time dominated by launches and synchronization, which a larger device does not shorten. We did not profile it.

**File handling can dominate.** On the ten-area Guadalupe plan the A100 solved in 16.83 s but the process took 56.77 s. Its wall time was slightly longer than the A10's, although its solve was 1.45 times as fast.

**Memory is modest.** Peak device use stayed below 3,633 MiB in every run in Table 6, idle baseline included. For Cummins on the A10, use above the idle baseline comes to about 2.0 kB per cell. The baseline, 429.4 MiB, comes from archived telemetry and is not in the public extract.

### 5.4 Small controls and CPU comparison

**Table 7.** Small examples. Tulsa's steps include 5,400 warm-up steps, and its real-time factor counts the 8 h event only. Muncie uses `GlobalStepping` and so does not exercise LTS.

| Plan | Cells | Window (s) | Steps | GPU | Solve (s) | Wall (s) | M cell-steps/s | ms/step | Peak MiB | Real time |
| :--- | ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Tulsa, 17 barrels | 1,651 | 28,800 | 31,497 | A10 | 16.95 | 17.06 | 3.07 | 0.538 | 671.6 | 1,688× |
| Tulsa, 17 barrels | 1,651 | 28,800 | 31,497 | A100 | 20.25 | 20.48 | 2.57 | 0.643 | 948.4 | 1,406× |
| Escondida Creek | 2,657 | 172,800 | 236,698 | A10 | 202.53 | 202.65 | 3.11 | 0.856 | 671.6 | 853× |
| Escondida Creek | 2,657 | 172,800 | 236,698 | A100 | 200.35 | 200.58 | 3.14 | 0.846 | 948.4 | 861× |
| Iao | 2,862 | 86,400 | 124,330 | A10 | 161.11 | 161.22 | 2.21 | 1.296 | 673.6 | 536× |
| Iao | 2,862 | 86,400 | 124,330 | A100 | 154.88 | 155.12 | 2.30 | 1.246 | 950.4 | 557× |
| Muncie | 7,257 | 86,400 | 251,788 | A10 | 138.52 | 138.65 | 13.19 | 0.550 | 677.6 | 623× |
| Muncie | 7,257 | 86,400 | 251,788 | A100 | 145.48 | 145.75 | 12.56 | 0.578 | 954.4 | 593× |

**Table 8.** A10 solve time against the same engine on the A10 host's CPU. A ratio below 1 means the GPU was slower.

| Plan | 1 thread (s) | 8 threads (s) | A10 (s) | A10 against 1 thread | A10 against 8 threads |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Tulsa | 8.99 | 7.13 | 16.95 | 0.53× | 0.42× |
| Iao | 154.28 | 120.86 | 161.11 | 0.96× | 0.75× |
| Muncie | 546.90 | 142.83 | 138.52 | 3.95× | 1.03× |
| Tuolumne | 297.86 | 103.39 | 91.45 | 3.26× | 1.13× |
| Kalamazoo | 46.70 | 15.88 | 7.19 | 6.50× | 2.21× |
| MIDG02, rain | 3,300.58 | 586.61 | 186.13 | 17.73× | 3.15× |
| Galveston, rain | 687.28 | 127.54 | 41.71 | 16.48× | 3.06× |
| Cummins, 16 s window | 16.23 | 3.27 | 1.55 | 10.46× | 2.10× |

**The GPU was slower than eight CPU threads on Tulsa and Iao**, and level with them on Muncie. The best ratio against eight threads was 3.15×, on MIDG02 rain. The Cummins row is a separate 16 s window, because no CPU run of the full plan exists. Its GPU solve was 2.10 times as fast as eight threads. Many short kernel launches over a few thousand cells are a poor fit for a GPU.

### 5.5 Context: HEC-RAS 7.0.2 timings, stage by stage

HEC-RAS 7.0.2 [@hecras702] solves different equations with a different method, so what follows is **timing context and not a same-answer speedup**. The baseline ran its semi-implicit shallow-water option on eight cores of an OCI E5.Flex machine. Mode 2b ran on the A100. The native stepping loop and our solve time do not cover identical operations.

**Table 9.** Rain-on-grid cases with the same window, a dry start and zero warm-up in both programs.

| Case | Native wall (s) | Native loop (s) | Mode 2b wall (s) | Mode 2b solve (s) | Wall ratio | Loop to solve ratio | Rain taken / native excess (ac-ft) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Cummins, 600 s | 591.32 | 565.63 | 25.64 | 14.27 | 23.1× | 39.6× | 200,125 / 40,195 |
| MIDG02, 2,160 s | 398.12 | 386.64 | 85.83 | 81.67 | 4.64× | 4.73× | 29,043 / 10,656 |

Mode 2b times round directly from `mode2.csv`. Native times are means of two runs in `native.csv`. All ratios use the unrounded values.

**The rain volumes do not match either.** The table compares the rain that Mode 2b recorded as taken (`rain_ft3`) with the native rainfall excess after curve-number losses. The Mode 2b volume is 5.0× the native excess on Cummins and 2.73× on MIDG02. Mode 2b has no infiltration, but it did not take all the prescribed rain either. The archived receipts show that 0.33 % of it was missed on Cummins and 0.09 % on MIDG02. The public extract does not carry that field. A solver with more water usually has more wet cells and faster flow, but we have no run that isolates the effect.

Other plans support less.

- **Kalamazoo.** Native ran a 6 h ramp before its 30 min window. Mode 2b started dry and skipped it. The native loop took 16.82 s and our solve 6.70 s, a ratio of 2.51×. We give no overall ratio, because 329.17 s of native initialization has no counterpart in our run.
- **Galveston.** Native started from a hotstart holding 41,995 ac-ft. Mode 2b started dry. Native took 157.65 s overall and our run 21.25 s. We give both times and no ratio.
- **Tuolumne, MIDG02 flow and Guadalupe.** No ratio, because windows, forcing or geometry differ.

---

## 6. Deferred GPU Head-to-Head and Limits

### 6.1 Track C4 roadmap

**There is no timing comparison with official HEC-RAS 2025 in this paper.** A head-to-head of Mode 2b and official HEC-RAS 2025 (`0.1.0.5048`) on one quiet cloud Windows GPU machine was planned as Track C4. It is **deferred to a v2 update pending cloud Windows GPU credentials**. The check before launch found no usable Windows GPU instance, so nothing was run and no time was recorded.

The v2 comparison should use the same machine, input file, window and output interval for both programs, repeat each run, record failures, and report depth differences beside every time. The official GPU solver uses global steps and Mode 2b can use local ones, so it should also time Mode 2b with `GlobalStepping` and with one level.

### 6.2 What this paper does not show

- **No speed claim against HEC-RAS 2025, InfoWorks ICM or TUFLOW.** None of them was timed under comparable conditions.
- **No measured benefit from LTS.** We have no run of one plan with and without LTS on the same GPU. The throughput here belongs to the whole program.
- **No level histogram.** The receipts do not record how many cells ran at each level.
- **No hydraulic accuracy for the large plans.** Section 5 measures time and repeatability only.
- **No agreement with observed floods.** Every comparison is between computer programs.
- **No general parity with HEC-RAS 2025.** Evidence covers one development build, US customary units, the listed features and small to medium examples. Rain with several levels has clear misses.
- **No infiltration, bridges, weirs, gates or pumps.** The solver refuses them.
- **No proof about the compiled program.** The Lean results are exact-arithmetic models.
- **No scaling beyond one GPU**, and no single connected mesh above 1,511,766 cells.
- **No new claim to GPU LTS as an idea.** Earlier work is cited in Section 1.1.
- **No independent replication.** One team ran the software, the timings and the comparisons.

---

## 7. Reproducibility and Data Availability

**Public.** The [solver source and release binaries](https://github.com/gpt-cmdr/ras-commander-fast-unsteady/releases/tag/v0.7.0), the [two proof packs](https://github.com/gpt-cmdr/floodproofs/tree/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/domains) and the [timing extracts](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/papers/multi_storm_ensemble_batched_engine/data/README.md). Every number in Tables 6 to 9 can be recomputed from the extracts.

**Archived and not public.** Raw run logs, process receipts, the C4 record, prepared model files, output files and the parity logs behind Section 4. The rights to redistribute the prepared inputs have not been settled, so a reader cannot repeat the timing runs from public files alone.

```bash
git clone --branch v0.7.0 --depth 1 https://github.com/gpt-cmdr/ras-commander-fast-unsteady.git
cd ras-commander-fast-unsteady && git rev-parse HEAD
CU="$PWD/crates/fast-unsteady-gpu-dw-cuda/cuda"
bash "$CU/build_plugin.sh" --ras2025-only
export FAST_UNSTEADY_GPU_RAS2025_LIB="$CU/libfast_unsteady_gpu_ras2025.so"
# CLI is the released fast-unsteady program and PLAN a prepared HEC-RAS 2025 file
"$CLI" solve "$PLAN" --physics ras2025-explicit --solver gpu \
    --allow-unqualified-feature physics.ras2025_explicit --out gpu.h5
"$CLI" solve "$PLAN" --physics ras2025-explicit --threads 8 \
    --allow-unqualified-feature physics.ras2025_explicit --out cpu.h5
```

## Acknowledgments

We thank the domain reviewers of the companion drafts. Their names and affiliations are withheld pending written permission. Acknowledgment does not imply endorsement of this paper, which they have not reviewed.

## Declarations

**Competing interests.** The author is President and Principal Engineer of CLB Engineering Corporation, which develops the software studied here and provides commercial engineering services. HEC-RAS is a product of USACE HEC, which has no role in this work. InfoWorks ICM and TUFLOW are named only to state that no comparison was made.

**AI assistance.** See [AI_DISCLOSURE.md](AI_DISCLOSURE.md). The claim-to-evidence table is in [CLAIM_MAP.md](CLAIM_MAP.md).

## References

Full entries are in [references.bib](references.bib): Casulli [@casulli2009]; Dazzi et al. [@dazzi2018]; FloodProofs [@floodproofs]; fast-unsteady v0.7.0 [@fastunsteady070]; HEC-RAS 2025 GPU solver [@hecras2025gpu] and time-stepping reference [@hecras2025lts]; HEC-RAS 7.0.2 [@hecras702]; Hu et al. [@hu2022]; Kramer and Stelling [@kramer2008]; Paper 1 [@paper1dw]; Paper 2 [@paper2ensemble]; Sanders [@sanders2008].
