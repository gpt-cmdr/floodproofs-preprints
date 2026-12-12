# AI use disclosure (AI_DISCLOSURE.md)

## 1. This FloodProofs working-preprint package

The files in this FloodProofs working-preprint submission (`manuscript.md`, `CLAIM_MAP.md`, `references.bib`, `data/BENCHMARK_REPRO_PLAN.md`, `AI_DISCLOSURE.md`, and `metadata.json`) originate from a manuscript draft prepared on 2026-12-11 by Claude Sonnet 5.5 (Anthropic), running as a coding agent under the direction of William M. Katzenmeyer, P.E., C.F.M.

During drafting, the agent:

- inspected a read-only checkout of the public repository `gpt-cmdr/ras-commander-fast-map` at tag `v0.25.0` (commit `1c5763a8ca6442b36f815b37c46b2bd876e6e316`);
- read public release assets, PyPI/crates.io package-registry records, and the public GitHub Actions continuous-integration log (`run 48860656316`);
- verified citation metadata and links; and
- wrote the text, the constructed three-point overshoot illustration (Section 6.2), and the elementary Lebesgue-constant bound argument (Section 6.3).

The drafting agent did **not** run HEC-RAS, run `ras-commander-fast-map`, execute its test suite, or repeat any benchmark or parity comparison. All timing and native-parity values reported in `manuscript.md` are the repository's own published benchmark records (`docs/benchmarks.md`, `CHANGELOG.md`, `README.md`).

## 2. Internal cross-family pre-submission QA (Audit 68 R1 & R2)

On 2026-12-12 an AI model from an independent model family, Google Gemini 4 Carbon (Google DeepMind), audited the package as an internal pre-submission quality check (Audit 68 Round 1: `1 BLOCKER / 4 MAJOR / 6 MINOR`). Claude Sonnet 5.5 (Anthropic) then revised the manuscript package against the pinned `v0.25.0` source files—fixing the binary64 CPU Froude evaluation description, documenting the periodic `800`-pair (`257/800 = 32.1%`) + `200,000` `NaN` structure of the 1,000,000-element synthetic Froude array without repeating the unlogged shader-cost figure, highlighting the `n = 2` separate-session timing caveat, scoping the corner-overshoot observation strictly to the single non-public HEC-RAS 6.6 model plus two public unit-test vertex rings, and adding the candid `T13` provenance/license disclosure—and Google Gemini 4 Carbon completed Round-2 cross-family sign-off (Audit 68 R2) and FloodProofs working-preprint packaging. Internal cross-family QA is not independent journal peer review.

## 3. AI use in `ras-commander-fast-map`

The public repository (`gpt-cmdr/ras-commander-fast-map` at `v0.25.0`) ships agent instruction files (`AGENTS.md`, `CLAUDE.md`), and most recent commits on the default branch carry `Co-Authored-By` trailers naming Claude Opus 5.5 (with a small number naming Claude Sonnet 5.5) across code, documentation, and tests. Changes are verified by the repository's continuous-integration suite and reviewed by the human author prior to tagged releases.

## 4. Human author responsibility and open pre-journal gates

No AI system is listed as an author. **William M. Katzenmeyer, P.E., C.F.M.** reviewed and approved this working preprint for submission to FloodProofs on 2026-12-12 (undergoing screening; public posting date to be added upon panel approval) and accepts full responsibility for its content.

Before formal submission to *Environmental Modelling & Software*, the open gates documented in `data/BENCHMARK_REPRO_PLAN.md` remain scheduled:

- **Benchmark & archive gates** (`T1`–`T4`, `T8`): Publish a standalone third-party reproduction bundle and Zenodo archival DOI (`T1`), execute same-session interleaved `n >= 5` reruns (`T2`), run a `corner_fit_bound` overshoot census across at least three public HEC-RAS example models (`T3`), test additional GPU backends/devices (`T4`) and strict GPU CI runners (`T8`), and transmit the overshoot reproduction to the HEC-RAS team.
- **Per-rule provenance and license review** (`T13`): Tabulate the provenance of each reproduced mapping rule (black-box output comparison vs. diagnostic `.NET` `RasMapperLib` interoperability calls), reconcile notes under `feature_dev_notes/effective_terrain_modifications/` and `CHANGELOG.md`, and complete a human review of applicable license terms prior to journal submission.
