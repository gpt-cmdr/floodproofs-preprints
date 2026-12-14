# The RTK unit hydrograph in EPA SWMM 5.2.4 and OpenSWMM 6 does not always return R

## The finding

For one unit of excess rain, the RTK triangle in EPA SWMM 5.2.4 (`rdii.c`) returns `R × S`, not `R`, with

    S = 1 + d² / (tPeak · t2) − e² / (tBase · t2)        t2 = tBase − tPeak

where `d` is the distance from the peak to the nearest rain-interval boundary and `e` is the part of the base left after the last whole interval (`tBase mod interval`).

S is exactly 1 when the rain interval divides both `tPeak` and `tBase`. Otherwise the RDII volume is over- or under-counted, from −69% to +11% on the test decks below. OpenSWMM 6.0.0-alpha.4 does the same thing: its ordinate function is proved equal to 5.2.4's, and it writes byte-identical RDII files on all 13 decks.

The routing continuity error stays inside ±0.54% on every deck, so it does not show the miscount.

## The lines that cause it

Mid-point sampling of the triangle (rdii.c 1393-1398):

```c
            // --- find mid-point time of UH period in seconds
            t = ((double)(p) - 0.5) * (double)rainInterval;

            // --- convolute rain volume with UH ordinate
            u = getUnitHydOrd(j, m, k, t) * UnitHyd[j].r[m][k];
            rdii += u * v;
```

A mid-point sample equals the interval mean only where the triangle is a straight line across the whole interval. If the peak sits inside an interval, the sample is above the mean and the engine over-counts by `d² / (tPeak · t2)`.

The number of ordinates (rdii.c 1024 and 1386):

```c
        n = (UnitHyd[i].tBase[m][k] / rainInterval) + 1;
...
    while ( p < pMax )
```

Integer division drops the last partial interval. The sliver of triangle past the last whole interval is never sampled, and the engine under-counts by `e² / (tBase · t2)`.

OpenSWMM 6 has the same three expressions in `RDII.cpp` (lines 710-712, 131 and 232-234 at `swmm6_rel` commit 03becde).

## What is proved

Lean 4, core only, no Mathlib. Every theorem depends only on `propext`, `Classical.choice` and `Quot.sound`. No `sorry`, no `native_decide`.

| Theorem | Says |
|---|---|
| `uhSum_closed` | For all rational `t1 < tB` and `h > 0`, the sum is `1 + d²/(t1·t2) − e²/(tB·t2)` |
| `engine_sum` | The same in the engine's integer seconds, with its ordinate count `tBase / interval` |
| `uhSum_aligned`, `engine_exact_of_dvd` | Interval divides `tPeak` and `tBase` ⇒ the sum is exactly 1 |
| `exact_iff` | The sum is 1 exactly when `d² · tBase = e² · tPeak` |
| `engine_bounds` | `1 − h²/(tBase·t2) < S ≤ 1 + (h/2)²/(tPeak·t2)` |
| `uhSum_K0` | With `K = 0` the sum is `(b·h / tPeak)²` |
| `not_always_one` | "Sums to R for any T, K and time step" is false |
| `ex_*` | Kernel-computed values of the transcribed loop for each test deck |
| `uhOrd6_eq` | OpenSWMM 6's `uhOrdinate` equals 5.2.4's `getUnitHydOrd` at every `t`, for any `tPeak > 0`, `tBase > 0` |
| `v6_engine_sum`, `v6_exact_of_dvd`, `v6_bounds`, `v6_ex_*` | The same sum, exact case, bounds and deck values for the OpenSWMM 6 loop |

`uhOrd` in `lean/SwmmRdii/Defs.lean` is `getUnitHydOrd` line for line. `uhSum` is the `while (p < pMax)` loop for one rain interval with `r = 1`.

## Engine check

Stock EPA SWMM 5.2.4 (tag v5.2.4, commit 7952ca8), gcc 13.3. Each deck has one gage and one junction with RDII, 1000 ha, 10 mm/h for one hour, three days, SHORT hydrograph only, R = 0.1, no initial abstraction, SI units. `Engine S` is the saved RDII interface file summed at full REAL4 precision, divided by `R × rain volume`. `code/gen_decks.py` writes the 13 decks; the results are in `data/`.

| Deck | T (h) | K | Wet step | Exact S (Lean) | Engine S | Routing continuity |
|---|---|---|---|---|---|---|
| A_aligned (control) | 1 | 2 | 5 min | 1 | 1.0000004 | 0.160% |
| A2_aligned_1h (control) | 1 | 2 | 1 h | 1 | 1.0000004 | −0.170% |
| B_over_5min | 0.125 | 1 | 5 min | 10/9 | 1.1111116 | −0.119% |
| C_over_1h_K1 | 1.5 | 1 | 1 h | 10/9 | 1.1111116 | −0.124% |
| D_over_1h_K2 | 1.5 | 2 | 1 h | 28/27 | 1.0370375 | −0.081% |
| E_under_1h | 1 | 1.9 | 1 h | 470/551 | 0.8529949 | −0.208% |
| F_under_worst | 0.65834 | 0.5064 | 20 min | 6400/9401 | 0.6807789 | −0.165% |
| G_typical | 1.2 | 2 | 5 min | 1.000355 | 1.0003552 | 0.193% |
| H_trunc | 0.15 | 2 | 3 min | 0.981658 | 0.9816588 | 0.054% |
| I_K0 | 0.15 | 0 | 5 min | 25/81 | 0.3086421 | −0.539% |
| J_sub_divides | 0.5 | 2 | 1 h | 1 | 1.0000004 | −0.243% |
| K_sub_ragged | 0.125 | 1 | 10 min | 1 | 1.0000004 | −0.255% |
| L_negK | 1 | −0.5 | 5 min | 1/2 | 0.5000002 | 0.089% |

- Null control: deck A run twice gives byte-identical `.out` and `.rdii` files.
- Engine over exact is 1 + 4.1 to 4.6 × 10⁻⁷ in every deck, the controls included. Its source was not traced.
- The `.rpt` already shows it: "RDII Ratio" prints 0.111 for decks B and C where R is 0.100.
- OpenSWMM Engine, developed by HydroCouple (`swmm6_rel` commit 03becde, 6.0.0-alpha.4): the saved `.rdii` file is byte-identical to 5.2.4's on all 13 decks plus the repeat.

## How large it gets

With a 5-minute wet step and both limbs an hour or longer, `engine_bounds` caps the miscount at +0.17% and −0.35%. It grows when a limb is only one or two rain intervals long. On a grid of 6,496 single-hydrograph inputs (not real models), a 1-hour wet step put 310 of them more than 5% off.

## What this does not show

- The theorems are over exact rationals. Agreement with the engine's doubles is measured on 13 decks, not proved.
- One hydrograph set, the same every month. With monthly sets the interval is taken across all of them; `uhSum_closed` still applies, `engine_sum` assumes the single-set count.
- An RDII interval shorter than the wet step is covered by two decks (J and K, both exact), not by a theorem.
- Lean models the response to one interval of rain. That a storm is the sum of such responses is read from the loop, not proved.
- Initial abstraction, the `ZERO_RDII` cut-off and responses cut off by the end of the run are outside the model.
- No real models and no observed flow. This is a bookkeeping claim, not an accuracy claim. A model calibrated at one wet step carries the factor S inside its R. The miscount matters when R is moved to a different wet step or taken from measurements.
- OpenSWMM 6 was checked at one commit, on the same 13 decks.

## Rerun

    python tools/submit.py lean papers/swmm5-rtk-unit-hydrograph-sum
    python3 code/model.py          # exact-fraction transcription of the loop
    # engine: build stock 5.2.4 with build_engine.sh from https://github.com/dickinsonre/swmm5-xsect-lean/tree/main/rdii/engine
    python3 code/gen_decks.py . && python3 code/run_check.py ./swmm524

The Lean files were first written for Lean 4.24.0 and compile unchanged under FloodProofs' 4.36.0 toolchain.

## AI use

Claude (Anthropic) did this work at Bob Dickinson's request: it read `rdii.c` and OpenSWMM 6's `RDII.cpp`, wrote the Lean definitions and proofs, the Python transcription, the test decks and the runner, built and ran both engines, and drafted this text. The Lean kernel checked every theorem. Bob chose the question (does the RTK unit hydrograph sum to R) and asked for OpenSWMM 6 to be checked before any fix. Bob coded the RTK unit hydrograph in `rdii.c` during the EPA SWMM5 CRADA. Bob is responsible for what is published.
