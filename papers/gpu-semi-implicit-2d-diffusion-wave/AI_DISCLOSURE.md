# Generative AI & Algorithmic Verification Disclosure (AI_DISCLOSURE.md)

**Manuscript Title:** *Semi-Implicit 2D Subgrid Diffusion-Wave Hydrodynamics on GPUs: Unscaled Aggregation AMG, Two-Tier Casulli Matrix Reuse, and Formally Checked Exact-Arithmetic Model Properties*

**Publication Venue & Status:** FloodProofs Working Preprint (approved by the author for submission to FloodProofs on 2026-12-12 [undergoing screening] with sole-author sign-off by William M. Katzenmeyer, P.E., C.F.M. following three rounds of AI-model review [not journal peer review]; a posting date will be added upon panel approval and publication).

**Accountable Human Author:** William M. Katzenmeyer, P.E., C.F.M. (ORCID: [0009-0009-3288-8204](https://orcid.org/0009-0009-3288-8204)), CLB Engineering Corporation ([https://clbengineering.com/llm-forward](https://clbengineering.com/llm-forward))

---

## 1. Human Authorship and Responsibility

No artificial intelligence (AI) or large language model (LLM) system is listed as an author of this working preprint or of `ras-commander-fast-unsteady`. **William M. Katzenmeyer, P.E., C.F.M.** directed the engineering scope, reviewed the technical claims and negative-result disclosures, approved this working preprint for submission to FloodProofs on 2026-12-12 (undergoing screening), and accepts full responsibility for the work.

---

## 2. AI Systems Used Across Code, Proofs, Review Rounds, and Packaging

| Artifact / Stage | AI Model Families Involved | Role & Verification Boundary |
| :--- | :--- | :--- |
| **1. Rust & CUDA solver engineering** (`gpt-cmdr/ras-commander-fast-unsteady`) | Anthropic Claude (Claude Opus / Claude Sonnet via Claude Code) and Google Gemini coding agents | Assisted in implementing Stage 1 SoA/Nested Dissection (`nd.rs`), CPU AMG (`amg.rs`), CUDA AGMG/VRAM DW (`agmg_plugin.cu`, `dw_vram_engine.cu`), concurrency fixes (`6fff80f7`), hostname hygiene (`ab9d56c8`), and open PRs `#19`–`#30`, verified by Rust tests, PTX inspection, and 27 clean sanitizer invocations across four `compute-sanitizer` tools (`5 × 4` kernel-suite invocations plus `7` large-case 500k invocations). |
| **2. Private Lean 4 formal model archive (207 theorems**, `4b08f665`) | Anthropic Claude and Google Gemini proof-engineering agents | Assisted in formalizing `RasFormal.*` (`T1`–`T10`, `B1`, `Stieltjes`, `HypsometricBridge`), verified mechanically by Lean `v4.36.0` (`lake comparator --paranoid` inside `bubblewrap` 0.9.0 across 6 kernel checkers; archived privately, not yet publicly posted). |
| **3. Three rounds of AI-model review (not journal peer review) & FloodProofs conversion** | **Builder / Converter:** Google Gemini (`Gemini 4 Carbon`); **Adversarial AI Referees (R1–R3):** Anthropic Claude (`Claude Fable 5.2` & `Claude Sonnet 5.5`) | Three rounds of cross-family AI-model review (not journal peer review) and FloodProofs screening remediation closed mathematical, reproducibility, and citation findings, separating non-comparable 500k CPU/GPU synthetic benchmarks without like-for-like speedup claims, disclosing unpublished Table 10B/10C drivers alongside privately archived logs and Lean proofs, and reporting all three negative findings (`2.19×` dry-start slowdown, Chippewa `vram_dw.rs:499` rejection, and PR `#21` `T10` `Max Water Surface` L2 failure). |
