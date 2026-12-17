# An opt-in OpenSWMM 6 option, RDII_UH_METHOD CONSERVING, makes the RTK unit hydrograph sum to R

## The finding

The RTK unit hydrograph in EPA SWMM 5.2.4 and in OpenSWMM 6 returns `R × S`, not `R`, when the rain interval does not divide the triangle's peak and base times (see the companion submission `swmm5-rtk-unit-hydrograph-sum`). This submission proves that a different rule for the ordinates does return exactly `R`, and shows it running as an option in OpenSWMM 6 that is off by default.

The rule: period `p` gets the area of the unit triangle between `(p−1)·h` and `p·h`, where `h` is the RDII rain interval, and the loop runs to `⌈tBase / h⌉` periods in place of `⌊tBase / h⌋`. The sum of the period areas telescopes to the running area at `⌈tBase / h⌉·h`, which is 1.

**Where this is proved.** Over exact rationals, for one unit of excess rain held for one rain interval, a single fixed-parameter hydrograph set, `0 < tPeak ≤ tBase` and any `h > 0`. No alignment is needed. In Lean:

- `uhSumPeriod_exact` (`lean/SwmmRdii/V6Option.lean`): for rational `0 < t1 ≤ tB` and `h > 0`, once `n·h ≥ tB` the sum of the first `n` patched periods is exactly 1.
- `v6_conserving_exact` (same file): the same for integer-second `tPeak`, `tBase` and `h`, with the `⌈tBase / h⌉` periods the patch keeps.

Stored `tBase < tPeak` (`K < 0`) is outside this domain. The patch leaves such a response on the legacy ordinates and the legacy period count.

**What each period returns.** `uhPeriod_eq` proves that the patched function returns, for every period, exactly the triangle's area over that period's interval. `cons_eq_mid_rise` and `cons_eq_mid_fall` prove that on a period lying wholly on one limb that area equals the legacy mid-point ordinate, so only the period holding the peak and the one holding the end of the base differ from the legacy value.

## The lines that change

The legacy mid-point sample and ordinate count, in OpenSWMM 6 (`RDII.cpp` 710-712 and 131, commit 03becde):

```cpp
                    double t = (static_cast<double>(p) - 0.5) * static_cast<double>(ri);
                    double u = uhOrdinate(uh, m, k, t) * uh.r[m % 12][k];
                    rdii_group += u * v;
...
        int n = static_cast<int>(uh.tBase[m][k] / rainInterval) + 1;
```

The patch adds `RDIISolver::uhPeriodOrdinate`, which for a period `[t0, t1]` returns the mean ordinate. The part that matters:

```cpp
    const double t0 = static_cast<double>(period - 1) * ri;
    const double t1 = static_cast<double>(period) * ri;
    if (t0 >= tBase)
        return 0.0;
    if (t1 <= tp || (t0 >= tp && t1 <= tBase))
        return uhOrdinate(uh, month, response, tMid);
    ...
    return (area(t1) - area(t0)) * 3600.0 / ri;
```

It is selected by a new `[OPTIONS]` key:

```
RDII_UH_METHOD  MIDPOINT     ;; default: legacy, parity with EPA SWMM 5
RDII_UH_METHOD  CONSERVING   ;; interval-area ordinates that sum to R
```

The patch is `code/rdii-uh-method-conserving.patch`: 11 files, 411 lines added, 6 removed, against `swmm6_rel` commit 03becde. It is a patch file only. Nothing has been proposed to the OpenSWMM maintainers.

## What is proved

Lean 4, core only, no Mathlib. Every theorem depends only on `propext`, `Classical.choice` and `Quot.sound`. No `sorry`, no `native_decide`.

| Theorem | Says |
|---|---|
| `uhSumPeriod_exact` | For rational `0 < t1 ≤ tB`, `h > 0` and `tB ≤ n·h`, the first `n` patched periods sum to exactly 1 |
| `v6_conserving_exact` | The same in integer seconds with `⌈tBase / h⌉` periods, for any `h > 0` and `0 < tPeak ≤ tBase` |
| `uhPeriod_eq` | Each patched period equals the triangle's area over its interval |
| `cons_eq_mid_rise`, `cons_eq_mid_fall` | On a period wholly on one limb the area equals the legacy mid-point ordinate |
| `uhSumCum_exact`, `engine_cum_exact` | The underlying running-area form sums to exactly 1 for every `t1 ≤ tB` and `h > 0` |
| `v6c_ex_*` (6) | Kernel-computed sums of the patched loop for decks B, C, E, F, H and I, each exactly 1 |

The theorems about the legacy sum (`uhSum_closed`, `engine_sum`, `exact_iff`, `not_always_one` and the `ex_*` and `v6_ex_*` values) are in the companion submission and are included here only because the files import each other.

## Engine check

Thirteen decks, built by `code/gen_decks.py`: one gage, one junction with RDII, 1000 ha, 10 mm/h for one hour, three days, SHORT hydrograph only, R = 0.1, no initial abstraction, SI units. `S` is the saved RDII interface file summed at full REAL4 precision, divided by `R × rain volume`. OpenSWMM Engine, developed by HydroCouple, at `swmm6_rel` commit 03becde (6.0.0-alpha.4), patched, built with GeoPackage, HDF5, 2D and the GPU plugin off.

| Deck | Exact S under MIDPOINT (Lean) | Engine S, MIDPOINT | Engine S, CONSERVING | RDII produced, MIDPOINT → CONSERVING (10⁶ L) |
|---|---|---|---|---|
| A_aligned (control) | 1 | 1.0000004 | 1.0000004 | 10.000 → 10.000 |
| A2_aligned_1h (control) | 1 | 1.0000004 | 1.0000004 | 10.000 → 10.000 |
| B_over_5min | 10/9 | 1.1111116 | 1.0000004 | 11.111 → 10.000 |
| C_over_1h_K1 | 10/9 | 1.1111116 | 1.0000004 | 11.111 → 10.000 |
| D_over_1h_K2 | 28/27 | 1.0370375 | 1.0000004 | 10.370 → 10.000 |
| E_under_1h | 470/551 | 0.8529949 | 1.0000004 | 8.530 → 10.000 |
| F_under_worst | 6400/9401 | 0.6807789 | 1.0000004 | 6.808 → 10.000 |
| G_typical | 1.000355 | 1.0003552 | 1.0000004 | 10.004 → 10.000 |
| H_trunc | 0.981658 | 0.9816588 | 1.0000004 | 9.817 → 10.000 |
| I_K0 | 25/81 | 0.3086421 | 1.0000004 | 3.086 → 10.000 |
| J_sub_divides | 1 | 1.0000004 | 1.0000004 | 10.000 → 10.000 |
| K_sub_ragged | 1 | 1.0000004 | 1.0000004 | 10.000 → 10.000 |
| L_negK (K < 0) | 1/2 | 0.5000002 | 0.5000002 | 5.000 → 5.000 |

Every triangle deck under CONSERVING returns the same 1.0000004 as the aligned controls. The 4×10⁻⁷ above 1 is the offset seen in the controls too, and its source was not traced. Deck L, with `K < 0`, is unchanged, as the patch leaves it alone.

Null controls, from the attached files:

- Option absent: for all 13 decks the `.out` SHA-256 prefix and the engine S from the patched engine equal those of the unpatched engine (`data/results_v6_patched_default.json` against `data/results_v6.json`).
- CONSERVING on the aligned decks (A, A2, J, K) and on deck L: the `.out` SHA-256 prefix equals the option-absent value (`data/results_v6_conserving.json` against `data/results_v6_patched_default.json`).
- Deck A run twice with CONSERVING gives byte-identical `.out` and `.rdii` files (hash prefixes in the null-control block of `data/results_v6_conserving.json`). The `.rdii` prefix, `53327b9ad817fde6`, is also the value for stock EPA SWMM 5.2.4 and for the unpatched engine.

With CONSERVING the `.rpt` Analysis Options block gains one line, `RDII UH Method ........... CONSERVING`, recorded in the `rpt_method_echo` field. The routing continuity error moves within ±0.26% on every deck, so it does not show the change.

Not attached, and so resting on the authoring session's own runs: the per-deck `.rdii` byte comparison on the other 12 decks, the `.rpt` comparison, and the unit-test counts below.

## Tests written first

The patch adds 18 GoogleTest cases, written before the engine was changed; they are in the patch file. The 9 that assert new behaviour were run and failed first, because CONSERVING returned the legacy 10/9, 470/551, 0.98166 and 25/81 and the key was not parsed. The other 9 are guards that hold before and after. In the authoring session `test_engine_rdii` went from 89 to 100 passing, `test_engine_options` from 75 to 79 and `test_engine_inp_writer_roundtrip` from 56 to 59. The whole unit suite was built and run against the patched engine: 230 programs, 224 passed. The 6 that did not are caused by the build, which has 2D, HDF5 and GeoPackage off: 3 do not link without 2D, and 3 fail on 17 cases that need those modules, which also fail on an unpatched checkout built the same way. The suite has not been run with those modules on. The test logs are not attached.

## What this does not show

- The theorems are over exact rationals. Agreement with the engine's doubles is measured on 13 decks, not proved. The solver-level tests hold the returned fraction within 10⁻¹² of 1 on five cases.
- That `uhCum` is the area under the legacy ordinate function is hand calculus, not a Lean theorem. Lean checks that the branches meet at the peak and that the sum is 1.
- One hydrograph set, the same every month. With monthly sets the patched period count and the interval are taken across all active sets, and `v6_conserving_exact` assumes the single-set count.
- `K < 0` is left on the legacy path, so a response with `tBase < tPeak` is not conserved. `K = 0` is conserved (deck I, `v6c_ex_K0`).
- An RDII interval shorter than the wet step is covered by two decks (J and K, both unchanged because they were already exact), not by a theorem.
- Lean models the response to one interval of rain. That a storm is the sum of such responses is read from the loop, not proved.
- Initial abstraction, OpenSWMM 6's `[RDII_DECAY]` exponential initial abstraction, the `ZERO_RDII` cut-off and responses cut off by the end of the run are outside the model and the decks.
- Hydrograph shape: CONSERVING changes the ordinate of the period that holds the peak. The decks use one hour of constant rain, so their peak-flow changes are not a general statement about peaks.
- **Not validated against flow data.** CONSERVING makes the volume equal `R` times the rain. Whether that fits a monitored sewershed better is a separate question. A model calibrated under MIDPOINT has the factor S inside its R, and would need R looked at again before switching.
- One `swmm6_rel` commit (03becde), on the same 13 decks. Not done in the patch: the GeoPackage reader and writer (a `.gpkg` model does not carry the option, and that code was not compiled), the Python bindings and the GUI. The C options API knows the key.
- EPA SWMM 5.2.4 refuses a deck carrying the key (`ERROR 205: invalid keyword RDII_UH_METHOD`). An unpatched OpenSWMM 6 stores unknown `[OPTIONS]` keys and runs the deck with the legacy method without saying so. This was observed in the authoring session and is not in the attached files.
- No real models and no observed flow.

## Rerun

    python tools/submit.py lean papers/swmm6-rdii-conserving-option
    python3 code/model.py          # exact-fraction transcription of the legacy loop
    # patch:  git -C openswmm.engine checkout 03becde
    #         git -C openswmm.engine apply code/rdii-uh-method-conserving.patch
    # decks:  python3 code/gen_decks.py . CONSERVING && python3 code/run_check.py <openswmm> CONSERVING

The Lean files were first written for Lean 4.24.0. `Defs.lean`, `Sum.lean`, `Engine.lean`, `Examples.lean` and `V6.lean` are the files the companion submission replayed under FloodProofs' 4.36.0 toolchain. `Fix.lean` and `V6Option.lean` have not been compiled under 4.36.0 by the author.

## Licences and credit

- **OpenSWMM Engine, developed by HydroCouple** (`src/engine/hydrology/RDII.cpp`, quoted above, patched by `code/rdii-uh-method-conserving.patch`, and transcribed in `lean/SwmmRdii/V6.lean` and `lean/SwmmRdii/V6Option.lean`): Copyright 2026 Caleb Buahin; OpenSWMM Engine, Copyright 2026 HydroCouple Developers; licensed under the Apache License, Version 2.0. The patch's added lines are offered under the same licence. The upstream NOTICE is reproduced in `lean/THIRD_PARTY_NOTICES.md` and the licence text is in `lean/LICENSE-APACHE-2.0.txt`. A redistributed build that includes the patch must mark each changed file as changed (section 4(b)).
- **EPA SWMM 5.2.4** (`rdii.c`, transcribed in `lean/SwmmRdii/Defs.lean`): prepared by the United States Environmental Protection Agency and in the public domain (17 USC § 105). The USEPA does not endorse this work.
- **This submission's own code and proofs** (everything else in `lean/` and `code/`): Copyright 2026 Robert Dickinson, MIT. The text is CC BY 4.0.

## AI use

Claude (Anthropic) did this work at Bob Dickinson's request: it read `rdii.c` and OpenSWMM 6's `RDII.cpp`, wrote the Lean definitions and proofs, the Python transcription, the test decks and the runner, wrote the OpenSWMM 6 patch and its unit tests (tests first), built and ran both engines, and drafted this text. The Lean kernel checked every theorem in the authoring session. Bob chose the question, asked for OpenSWMM 6 to be checked before any fix, and chose OpenSWMM 6, with an option that is off by default, as the place for the fix. Bob is responsible for what is published.
