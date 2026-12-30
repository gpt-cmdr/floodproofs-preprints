# AI disclosure

**Paper.** *Bit-Reproducible Local Time Stepping on a GPU for an Explicit Subgrid Shallow-Water Solver: Kernel Architecture, Exact-Arithmetic Conservation Lemmas, and Scaling from 25 Thousand to 5.37 Million Cells*, v1, 2026-12-30, unannounced review draft.

**Accountable author.** William M. Katzenmeyer, P.E., C.F.M. (ORCID [0009-0009-3288-8204](https://orcid.org/0009-0009-3288-8204)), CLB Engineering Corporation. No AI system is an author.

## What the author did

The author directed the work and approved drafting and submission under named authorship on 2026-12-30. The drafting agent received that approval through a coordinating AI session and holds no public link to it.

**No full line-by-line reading by the author has been attested.** The author's own review of the scope and limits has not been confirmed either. `read_by_author` is therefore `null`, and the optional `human_verification` field is left out of the metadata. No human audit of the calculations and no peer review is claimed.

## What AI did in this paper

Anthropic Claude (`claude-opus-5-6`, through Claude Code) did the following:

- read the released source, the public Lean statements, the public timing data and the archived parity records;
- wrote the manuscript, metadata, claim map and this disclosure;
- wrote the scripts that build the tables and check them against the public data.

It did not run the hydraulic solver, HEC-RAS or the Lean proofs. All results come from earlier runs.

## AI in the underlying work

The solver, the Lean packs and the earlier benchmark campaigns were also developed with AI coding agents. Their own repositories record that assistance. The mapping in Section 3.2 between the Lean schedule and the CUDA code was made by the drafting agent and has had no independent review.

## Screening

Two other AI model families screened the first draft (commit `5a6873d2`) in round 1. [Google Gemini](screening/1-google-gemini.json) returned `POST` with no blockers. [OpenAI GPT](screening/1-openai-gpt.json) returned `FIX` with three: an unconfirmed human-verification tier, a repeatability claim about Berryessa that the test did not support, and wording that treated all prescribed rain as taken. This revision addresses all three and the suggestions. Claude made the changes.

The records are kept word for word and refer to the first draft. They do not evaluate this revision. No independent person has reviewed the paper.
