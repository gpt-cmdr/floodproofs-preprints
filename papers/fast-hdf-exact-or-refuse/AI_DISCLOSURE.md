# AI-Assisted Methods Disclosure & Human Authorship Statement

**Manuscript:** *Exact or Refuse: A Memory-Safe Rust Engine and a DOI-Archived Conformance Corpus for HEC-RAS HDF5 Results, Mesh Topology and Compound Flood-Mechanism Attribution*  
**Author:** William M. Katzenmeyer, P.E., C.F.M. (`@gpt-cmdr`, ORCID [`0009-0009-3288-8204`](https://orcid.org/0009-0009-3288-8204), CLB Engineering Corporation, [`https://clbengineering.com/llm-forward`](https://clbengineering.com/llm-forward))  
**Process:** FloodProofs v2.2 working-preprint conventions: line-anchored `CLAIM_MAP.md`, live citation checks, `leak_scan.py`, `check_submission.py`, mandatory "does not prove" section, this disclosure.  
**Disclosure scope:** this file covers (a) the software and data artifacts the paper describes and (b) the FloodProofs working-preprint package (`manuscript.md`, `metadata.json`, `CLAIM_MAP.md`, `references.bib`, `SHA256SUMS.txt`, `data/BENCHMARK_REPRO_PLAN.md`, `data/supporting/`).  
**Publication status:** FloodProofs working preprint, approved by the author for submission to FloodProofs on 2026-12-12 (undergoing screening); a posting date will be added only upon panel decision and publication. No journal, arXiv or EarthArXiv submission has been made; formal journal submission remains gated on `BT-01`–`BT-08` (`data/BENCHMARK_REPRO_PLAN.md`).  
**Date of this disclosure:** December 11, 2026; revised December 12, 2026 following Audit 66 R1–R5 closure and author approval for FloodProofs submission.

---

## 1. Human Authorship and Responsibility

1. **One human author; zero AI authors.** William M. Katzenmeyer, P.E., C.F.M. (`@gpt-cmdr`) is the sole listed author and the creator and maintainer of `gpt-cmdr/ras-commander-fast-hdf` and `gpt-cmdr/ras-hdf-test-corpus`. No AI system is listed as an author or co-author, and none is credited with authorship of the scientific claims.
2. **Human decision authority.** Scope, publication decisions, and every merge into the public repositories are the human author's. On 2026-12-12, William M. Katzenmeyer, P.E., C.F.M. reviewed the manuscript package, claim map, and Audit 66 R1–R5 audit record and approved this working preprint for submission to FloodProofs on 2026-12-12 (undergoing screening).
3. **Professional responsibility.** An AI tool cannot hold responsible charge or accept professional liability. Neither the paper nor the software is a P.E. seal, a hydraulic validation, a regulatory submittal, or an endorsement by HEC, USACE, FEMA or any agency. The software reads results that HEC-RAS wrote; it does not model hydraulics.
4. **Code-contributor acknowledgment (not co-author; 2026-12-12 author decision releasing `B1`).** On 2026-12-12, Principal Investigator William M. Katzenmeyer, P.E., C.F.M. confirmed sole manuscript authorship and released the pre-submission attribution hold (`B1`), directing that **Mallory Rodrigue (`@MalRodrigue`)** be explicitly acknowledged as a code contributor—and **not** listed as a manuscript co-author—for authoring the original MIT-licensed Python extension kernels (numeric HDF reads, mesh-cell assembly, PMTiles export and tile-ring repair) in `ras-commander` pull request #549 (`@rodrigue2026pr549`), which entered `ras-commander-fast-hdf` via `ras-commander` pull request #627 as recorded in `docs/reference/provenance.md` (with four `Co-authored-by` commit trailers in the engine repository).

---

## 2. What AI Assisted, by Model, Role and Evidence

| Part | AI system (developer) | Role | Evidence in the public record |
| :--- | :--- | :--- | :--- |
| Engine repository `ras-commander-fast-hdf` (183 commits at the freeze anchor `3ec9ea42752c5d8ee57e211621318532622bc41f`) | Anthropic Claude: **Claude Opus 5.5** (126 `Co-Authored-By` trailer lines) and **Claude Fable 5.1** (1 trailer line) | Coding-agent assistance on implementation, tests and documentation, directed and merged by the human author | `git log` trailers; `AGENTS.md` and `CLAUDE.md` in the repository. **Limit:** trailers record only commits where they were added. The three `HDF-T1`/`HDF-T2` commits (`60fead2`, `66d83ba`, `e5e2515`) carry only a human `Signed-off-by` line and no AI trailer; whether AI assisted them is **not recorded** in git and is not asserted here. Commit `66d83ba` cites an "Audit 46"; that audit's record is not part of the public repository. |
| Corpus repository `ras-hdf-test-corpus` (2 commits) | Anthropic Claude **Claude Opus 5.5** (2 trailer lines) | Script and documentation assistance | `git log` trailers |
| Wave 15 planning blueprint (`03_fast_dss_and_fast_hdf_blueprint.md`) used as the starting scope | An AI scouting agent (model family **not recorded** in the file) | Read-only repository audit and scoring | The blueprint itself. It is **not** evidence: it contained errors that this package corrected after reading the code (see §4). |
| **Manuscript drafting & Audit 66 revisions** (`manuscript.md`, `CLAIM_MAP.md`, `references.bib`, `data/BENCHMARK_REPRO_PLAN.md`, `data/supporting/*`, this file) | Anthropic **Claude Sonnet 5.5** (`claude-sonnet-5-5`), running inside the Claude Code agent harness; drafted 2026-12-11 (Wave 20 Track C2), revised 2026-12-12 across Audit 66 R1–R5 | **Builder, drafter and reviser:** inspected both public repositories; compiled the crate and ran its tests; fetched the corpus `smoke` profile and verified it; queried PyPI, crates.io, DataCite, Zenodo and the GitHub API; wrote the manuscript deliverables and three small verification scripts; ran the deterministic checks of §3; addressed all technical findings raised across Audit 66 Rounds 1–4 against the pinned engine, corpus and `ras-commander` adapter sources and public release metadata, and re-ran both test gates with `--locked` | Claims are traced in `CLAIM_MAP.md` to a commit, file and line, test name, command output, or live lookup. |
| **Cross-family adversarial referee (internal pre-submission QA)** | OpenAI **GPT-6.2 Sol**: **Audit 66 R1–R5**, 2026-12-12 | Read-only reviewer from a **different model family** than the manuscript builder (`Builder Family != Referee Family != Deterministic Kernel`) | Round 1 returned `REVISE-BEFORE-SUBMISSION` (`2` blockers, `9` major, `6` minor); iterative revisions and fresh re-checks across Rounds 2–5 closed all technical findings at Round 5 on 2026-12-12 with **`0 BLOCKER / 0 MAJOR / 0 MINOR` technical findings** (`ACCEPT-PENDING-HUMAN-CONSENT`), after which the human author resolved `B1` via the 2026-12-12 sole-author / code-contributor acknowledgment decision. |
| **FloodProofs working-preprint submission packaging** (`papers/fast-hdf-exact-or-refuse/`) | Google **Gemini 4 Carbon** (Google DeepMind), 2026-12-12 | **Submission packager:** structured `metadata.json`, `SHA256SUMS.txt`, and `data/` layout to FloodProofs conventions; applied the author's 2026-12-12 sole-author and contributor-acknowledgment decision; re-verified all `CLAIM_MAP.md` line anchors and verbatim `metadata.json` claim quotes without modifying Audit 66 R5 technical claims; ran `check_submission.py`, `verify_citations.py --live`, `leak_scan.py`, and isolated site verification | `metadata.json`, `SHA256SUMS.txt`, and FloodProofs pull-request CI checks on `gpt-cmdr/floodproofs-preprints`. |

---

## 3. Deterministic Arbiters Actually Run for This Package

The following were executed on 2026-12-11 and 2026-12-12 and their outputs are in `data/supporting/` or are reproduced by the commands in `manuscript.md` §9:

| Arbiter | What it decided |
| :--- | :--- |
| `cargo test --locked --features python,arrow --no-fail-fast` and the pure-engine gate (`--locked --no-default-features --features catalog,hdf,mesh,results`) | 529 passed / 0 failed / 49 ignored and 414 passed / 0 failed / 46 ignored (`data/supporting/cargo_test_summary.txt`) |
| `cargo tree -e normal` (engine features) | no `pyo3`, `numpy`, `arrow`, `geo`, `i_overlay` in the engine tree |
| `data/supporting/exhaustive_intersects_check.py` | 1,679,616 integer quadruples, 0 mismatches between a Python port of the predicate and an exact rational oracle (bounded test, not a proof) |
| `fetch_corpus.py --profile smoke --expected` | archive and 23 files hash-verified against the release manifest |
| `data/supporting/corpus_stats.py`, `data/supporting/count_rust_inventory.py` | corpus and source-inventory counts |
| `tools/vendor/verify_citations.py --live` (Crossref, DataCite, URL reachability) | all 32 cited bibliography entries pass with `0 [FAIL]` (20 DOI-bearing entries resolved with matching title, first author and year; 12 URL primary sources reachable) |
| `scripts/check_claim_map.py` | line references and anchors in `CLAIM_MAP.md` are valid; mandatory heading present; retired wording absent |
| `scripts/leak_scan.py --root <paper-dir>` and `tools/check_submission.py --base origin/main` | `0` secret, internal-infrastructure or local-path hits; `0 BLOCK` and `0 NOTE` findings; `8/8` `metadata.json` claim quotes verified verbatim in `manuscript.md`; `SHA256SUMS.txt` verified |
| Live registry/API lookups (PyPI JSON, crates.io API, DataCite, `gh api`) | release versions, DOI state, pull-request metadata |

**Not run (and therefore not claimed):** any benchmark; the native engine over the 139 corpus oracle files; ras-commander's `auto|h5py|native` router (its source was read in part, not executed); Lean, Charon or Aeneas; a dependency-tree `unsafe` audit; a Linux build of the crate.

---

## 4. Corrections Made to AI-Generated Planning Input (disclosed because they show the failure mode)

The planning blueprint, itself AI-generated, was treated as a hypothesis source. Reading the code and data contradicted it in these places (full table: `CLAIM_MAP.md` §2): an `8,400-10,288x` "pure-kernel" speedup with no public source (removed from the claims); a `bench_public.py` that does not exist; a ghost-cell rule described incorrectly; 20 Arrow layers (there are 21); a "lock-free" decode budget (admission is lock-free, waiting is not); "147 HDF5 fixtures" (139 HDF5 plus 8 raster/VRT companions); test and line counts that had drifted; `HDF-T1`/`HDF-T2` described as open although merged on `main` (but unreleased); tile-ring repair presented without its original author.

---

## 5. What AI Assistance Did NOT Do

1. **No AI system acted as an external peer reviewer** of any manuscript (including this one). Audit 66 R1–R5 is internal pre-submission quality assurance, never peer review; GenAI will not be used in the peer review of others' manuscripts.
2. **No benchmark number in the manuscript was generated or estimated by AI.** Every timing is a recorded figure from a named public document, tagged `[R]`, with the re-run specified in `data/BENCHMARK_REPRO_PLAN.md`.
3. **No citation was accepted on memory.** Each DOI-bearing entry was resolved live; URL-only sources were fetched; none is tagged unverified (`CLAIM_MAP.md` §9). A resolved citation does not prove it supports the sentence it is attached to; that check belongs to the human author and reviewers.
4. **No private data, internal host name, credential or local file path** was used in or embedded into the deliverables; only public repositories, public registries and the FloodProofs checkout were read (`leak_scan.py`: 0 hits).
5. **No private correspondence is quoted.** Mallory Rodrigue (`@MalRodrigue`) is acknowledged strictly as a code contributor (not a manuscript co-author) in accordance with the engine repository's public provenance document (`docs/reference/provenance.md`, `ras-commander` PR #549 / PR #627) and the human author's 2026-12-12 attribution decision.

---

## 6. Declaration text proposed for target journal submission (confirm venue wording at journal submission)

> **Declaration of generative AI and AI-assisted technologies in the writing process.** The software and test corpus described in this article were developed by the author with extensive assistance from Anthropic Claude models (Claude Opus 5.5 and Claude Fable 5.1, as recorded in the public commit history). This manuscript package was drafted and revised by Anthropic Claude Sonnet 5.5 operating as a coding agent, from the public repositories, with every claim bound to a repository commit, file, test, command output or live registry lookup in an accompanying claim map, and with citations resolved against Crossref and DataCite. Five rounds of internal cross-family pre-submission quality assurance by OpenAI GPT-6.2 Sol (Audit 66 R1–R5) closed with zero technical findings on December 12, 2026, and Google Gemini 4 Carbon packaged the companion FloodProofs working-preprint submission. The author is solely responsible for the content and takes full responsibility for it. No AI system is an author. The accompanying `AI_DISCLOSURE.md` gives model names, roles and limits.

*The exact current wording and placement required by the target journal's author guidelines (for example, a statement immediately before the references) must be verified in a browser at journal submission time.*

---

## 7. Completed Working-Preprint Sign-Off and Open Pre-Journal Gates

**Completed on 2026-12-12 for FloodProofs working-preprint submission:**

- **Audit 66 R1–R5 closure:** Five-round cross-family pre-submission QA (OpenAI GPT-6.2 Sol on Anthropic Claude Sonnet 5.5 revisions) closed with `0 BLOCKER / 0 MAJOR / 0 MINOR` technical findings.
- **Authorship & contributor-attribution decision (`B1` resolved):** Principal Investigator William M. Katzenmeyer, P.E., C.F.M. (`@gpt-cmdr`) confirmed sole manuscript authorship, established explicit code-contributor acknowledgment (not co-authorship) for Mallory Rodrigue (`@MalRodrigue`) covering the original MIT-licensed Python extension kernels in `ras-commander#549` (moved via `ras-commander#627` and recorded in `docs/reference/provenance.md` and `@rodrigue2026pr549`), and approved this working preprint for submission to FloodProofs on 2026-12-12 (undergoing screening).

**Open pre-journal gates (scheduled prior to *Environmental Modelling & Software* or *Computers & Geosciences* submission):**

- **Benchmark and conformance execution (`BT-01`–`BT-07` in `data/BENCHMARK_REPRO_PLAN.md`):** Execute pinned post-hardening Table 1 reruns (`BT-01`), pure-kernel stage timing (`BT-02`), `ras-oracle/1` native conformance over the 139 oracle files (`BT-03`), MVT quantization-repair ablation (`BT-04`), Arrow-layer consumption vs. `GeoDataFrame` timing (`BT-05`), forced-`h5py` oracle regeneration (`BT-06`), and Linux thread-scaling, cold-cache, and decode-budget profiling (`BT-07`).
- **Hardened engine release and archival DOI (`BT-08`):** Cut release `0.5.3` (or later) shipping `HDF-T1`/`HDF-T2` (PR #96) and restored tile-ring repair (PR #94) to PyPI and crates.io, and mint a permanent Zenodo software DOI.
- **Target-journal formatting check:** Confirm journal-specific AI-declaration wording, word/figure limits, and data-availability format at journal submission time.

---

## 8. Reproducibility and Audit Trail

- **Engine freeze anchor:** `gpt-cmdr/ras-commander-fast-hdf` `main` @ `3ec9ea42752c5d8ee57e211621318532622bc41f`; published release `0.5.2` (tag commit `5fbe074a7d0964aa6e7be33bc681cca0aa669843`).
- **Corpus freeze anchor:** `gpt-cmdr/ras-hdf-test-corpus` `v1.0.1` (tag commit `6be647713da1abc9af72a56fc42c630a6a54f1e2`); Zenodo version DOI `10.5281/zenodo.23641996`, concept DOI `10.5281/zenodo.23641995` (contributor additions CC0-1.0; upstream sources retain their own status).
- **Framework checkout read for conventions and the `calendar_hinnant_l1code` status:** `gpt-cmdr/floodproofs` @ `af71888522035fd8aa7c2fc92176dd674a2df720`.
- **QA scripts:** `tools/check_submission.py`, `tools/vendor/verify_citations.py`, `scripts/check_claim_map.py`, `scripts/leak_scan.py` (standard-library Python 3, run under `PYTHONDONTWRITEBYTECODE=1` and `python -I -B`).
