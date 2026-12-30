# Generative AI & Algorithmic Verification Disclosure (AI_DISCLOSURE.md)

**Manuscript Title:** *Semi-Implicit 2D Subgrid Diffusion-Wave Hydrodynamics on GPUs: Unscaled Aggregation AMG, Two-Tier Casulli Matrix Reuse, and Formally Checked Exact-Arithmetic Model Properties*

**v2 (2026-12-30) — Unannounced living preprint, review draft.** This version is live on GitHub for feedback. The author approved posting. The two versions have separate screening records.

**Accountable Human Author:** William M. Katzenmeyer, P.E., C.F.M. (ORCID: [0009-0009-3288-8204](https://orcid.org/0009-0009-3288-8204)), CLB Engineering Corporation ([https://clbengineering.com/llm-forward](https://clbengineering.com/llm-forward))

---

## 1. Human Authorship and Responsibility

William M. Katzenmeyer approved v1 on 2026-12-12. He directed v2, reviewed its scope and limits, and approved named authorship and posting on 2026-12-30. He retains responsibility for interpretation and publication. No AI system is an author.

The verification category is `human-directed-agent-verified`. AI agents drafted the update and checked the claims. Author approval covers the scope, limitations and decision to post. A separate statement that the author read the full revision was not recorded, so `read_by_author` remains unset. No manual audit of every calculation or journal peer review is claimed.

---

## 2. Assistance with the historical v1 study

| Artifact / Stage | AI Model Families Involved | Role & Verification Boundary |
| :--- | :--- | :--- |
| **1. Rust & CUDA solver engineering** (`gpt-cmdr/ras-commander-fast-unsteady`) | Anthropic Claude (Claude Opus / Claude Sonnet via Claude Code) and Google Gemini coding agents | Assisted in implementing Stage 1 SoA/Nested Dissection (`nd.rs`), CPU AMG (`amg.rs`), CUDA AGMG/VRAM DW (`agmg_plugin.cu`, `dw_vram_engine.cu`), concurrency fixes (`6fff80f7`), hostname hygiene (`ab9d56c8`), and open PRs `#19`–`#30`, verified by Rust tests, PTX inspection, and 27 clean sanitizer invocations across four `compute-sanitizer` tools (`5 × 4` kernel-suite invocations plus `7` large-case 500k invocations). |
| **2. Private Lean 4 formal model archive (207 theorems, `4b08f665`)** | Anthropic Claude and Google Gemini proof-engineering agents | Assisted in formalizing `RasFormal.*` (`T1`–`T10`, `B1`, `Stieltjes`, `HypsometricBridge`), verified mechanically by Lean `v4.36.0` (`lake comparator --paranoid` inside `bubblewrap` 0.9.0 across 6 kernel checkers; archived privately, not yet publicly posted). |
| **3. Three rounds of AI-model review (not journal peer review) & FloodProofs conversion** | **Builder / Converter:** Google Gemini (`Gemini 4 Carbon`); **Adversarial AI Referees (R1–R3):** Anthropic Claude (`Claude Fable 5.2` & `Claude Sonnet 5.5`) | Three rounds of cross-family AI-model review (not journal peer review) and FloodProofs screening remediation closed mathematical, reproducibility, and citation findings, separating non-comparable 500k CPU/GPU synthetic benchmarks without like-for-like speedup claims, disclosing unpublished Table 10B/10C drivers alongside privately archived logs and Lean proofs, and reporting all three negative findings (`2.19×` dry-start slowdown, Chippewa `vram_dw.rs:499` rejection, and PR `#21` `T10` `Max Water Surface` L2 failure). |

## 3. OpenAI Codex assistance with v2

OpenAI Codex inspected the tagged source and archived execution records, prepared the single-plan tables, revised the manuscript and metadata, and wrote a separate verification script. It checked reported times, ratios, peak memory and comparison verdicts against the Stage C records. The [companion data and verifier](https://github.com/gpt-cmdr/floodproofs/blob/475c7cb88d95f0af3c3d5818ae155b05cb5a842e/papers/multi_storm_ensemble_batched_engine/data/README.md) document the public extracts. The numerical audit and original execution archives are outside this submission.

This revision reused measured runs. Codex did not execute the hydraulic models, regenerate the private Lean archive or independently validate the simulations against field observations. The stage tests and the smaller set of full comparisons are identified separately. The v1 screening files remain unchanged. Generic thanks preserve reviewer anonymity pending written permission.

## 4. Screening of the v2 update

[Anthropic Claude](screening/v2-1-anthropic-claude.json) and [Google Gemini](screening/v2-1-google-gemini.json) independently screened the Codex revision at `682e7fa5`. Both requested changes. Their reports refer to that earlier draft. Both families also assisted with v1. The revision removes an unmatched wall-time comparison, records author approval and links the public phase data. The reports do not evaluate these subsequent edits.
