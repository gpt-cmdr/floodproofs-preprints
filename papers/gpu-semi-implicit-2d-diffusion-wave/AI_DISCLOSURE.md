# Generative AI & Algorithmic Verification Disclosure (AI_DISCLOSURE.md)

**Manuscript Title:** *Semi-Implicit 2D Subgrid Diffusion-Wave Hydrodynamics on GPUs: Unscaled Aggregation AMG, Two-Tier Casulli Matrix Reuse, and Formally Checked Exact-Arithmetic Model Properties*

**Publication Venue & Status:** FloodProofs Working Preprint (posted 2026-12-12 with sole-author sign-off by William M. Katzenmeyer, P.E., C.F.M. following three-round cross-family mathematical and reproducibility review).

**Accountable Human Author:** William M. Katzenmeyer, P.E., C.F.M. (ORCID: [0009-0009-3288-8204](https://orcid.org/0009-0009-3288-8204)), CLB Engineering Corporation ([https://clbengineering.com/llm-forward](https://clbengineering.com/llm-forward))

---

## 1. Human Authorship and Responsibility

No artificial intelligence (AI) or large language model (LLM) system is listed as an author of this working preprint or of `ras-commander-fast-unsteady`. **William M. Katzenmeyer, P.E., C.F.M.** directed the engineering scope, reviewed the technical claims and negative-result disclosures, confirmed named authorship and public FloodProofs posting on 2026-12-12, and accepts full responsibility for the published work.

---

## 2. AI Systems Used Across Code, Proofs, Review Rounds, and Packaging

| Artifact / Stage | AI Model Families Involved | Role & Verification Boundary |
| :--- | :--- | :--- |
| **1. Rust & CUDA solver engineering** (`gpt-cmdr/ras-commander-fast-unsteady`) | Anthropic Claude (Claude Opus / Claude Sonnet via Claude Code) and Google Gemini coding agents | Assisted in implementing Stage 1 SoA/Nested Dissection (`nd.rs`), CPU AMG (`amg.rs`), CUDA AGMG/VRAM DW (`agmg_plugin.cu`, `dw_vram_engine.cu`), concurrency fixes (`6fff80f7`), hostname hygiene (`ab9d56c8`), and open PRs `#19`–`#30`, verified by Rust tests, PTX inspection, and 27/27 recorded 4-tool `compute-sanitizer` runs. |
| **2. Private Lean 4 formal model archive (207 theorems**, `4b08f665`) | Anthropic Claude and Google Gemini proof-engineering agents | Assisted in formalizing `RasFormal.*` (`T1`–`T10`, `B1`, `Stieltjes`, `HypsometricBridge`), verified mechanically by Lean `v4.36.0` (`lake comparator --paranoid` inside `bubblewrap` 0.9.0 across 6 kernel checkers; archived privately, not yet publicly posted). |
| **3. Three-round adversarial technical review & FloodProofs conversion** | **Builder / Converter:** Google Gemini (`Gemini 4 Carbon`); **Adversarial Referees (R1–R3):** Anthropic Claude (`Claude Fable 5.2` & `Claude Sonnet 5.5`) | Three rounds of cross-family mathematical, reproducibility, and citation review closed all Round-1 (`B1`–`B6`), Round-2 (`09a`/`09b`/`09c`), and Round-3 (`09d`) findings (`ACCEPT`), enforcing matched-tolerance (`1e-10`) headline speedups (`18.1×` and `10.1×`), full disclosure of all three negative findings (`2.19×` dry-start slowdown, Chippewa `vram_dw.rs:499` rejection, and PR `#21` `T10` `Max Water Surface` L2 failure), and transparent labeling of privately archived logs and Lean proofs. |
