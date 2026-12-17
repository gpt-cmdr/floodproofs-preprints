# Third-party notices

## OpenSWMM Engine (Apache-2.0)

`lean/SwmmRdii/V6.lean` adapts expressions from `src/engine/hydrology/RDII.cpp` of the OpenSWMM Engine (https://github.com/HydroCouple/openswmm.engine, branch `swmm6_rel`, commit 03becde), Copyright 2026 Caleb Buahin, licensed under the Apache License, Version 2.0 (full text in `lean/LICENSE-APACHE-2.0.txt`). The C++ function `RDIISolver::uhOrdinate` was transcribed into Lean 4 by Robert Dickinson with Claude (Anthropic) on 2026-12-08; `lean/SwmmRdii/V6Option.lean` transcribes the function `RDIISolver::uhPeriodOrdinate` that `code/rdii-uh-method-conserving.patch` adds to the same file. `code/rdii-uh-method-conserving.patch` is a unified diff against OpenSWMM Engine commit 03becde: its context and removed lines are OpenSWMM's (Apache-2.0), and its added lines were written by Robert Dickinson with Claude and are offered under Apache-2.0, the licence of the files they change. A redistributed build that includes the patch must keep OpenSWMM's LICENSE and NOTICE and mark the changed files as changed (Apache-2.0 section 4). `manuscript.md` quotes RDII.cpp lines 131, 232-234 and 710-712. Those adapted portions remain under Apache-2.0. The upstream NOTICE file, reproduced verbatim (taken from the current `swmm6_rel`, 2026-12-15):

```
OpenSWMM Engine
Copyright 2026 HydroCouple Developers

This product includes software developed by the OpenSWMM authors
(https://github.com/HydroCouple/openswmm.engine).

Licensed under the Apache License, Version 2.0. See the LICENSE file for the
full license text.

--------------------------------------------------------------------------------
PUBLIC DOMAIN MATERIAL
--------------------------------------------------------------------------------

Portions of this product are derived from the Storm Water Management Model
(SWMM) developed and released by the United States Environmental Protection
Agency (USEPA) over the course of several decades. That material was prepared
by or for the United States Government and resides in the public domain:
domestic copyright protection is not available for it under 17 USC § 105, and
no copyright is claimed over it by the OpenSWMM authors.

The Apache License, Version 2.0 applies to the original contributions of the
OpenSWMM authors. It does not extend copyright to, and places no restriction
on, the public domain material described above. Recipients retain all rights
they already hold in that material independently of this License.

Files derived in whole or in part from USEPA SWMM sources are, where
practical, marked as such in their file headers. The EPA SWMM 5.x sources are
available from https://www.epa.gov/water-research/storm-water-management-model-swmm.

The USEPA does not endorse this product, and the names "EPA", "USEPA", and
"SWMM" are used solely to describe the origin of the public domain material.

--------------------------------------------------------------------------------
THIRD-PARTY COMPONENTS
--------------------------------------------------------------------------------

This product depends on and, in some distribution formats, bundles third-party
libraries that are licensed separately by their respective copyright holders.
Dependencies are declared in vcpkg.json. Each such component remains subject to
its own license terms, which accompany the component in its own distribution.
```

## EPA SWMM 5.2.4 (public domain)

`lean/SwmmRdii/Defs.lean` transcribes, and `manuscript.md` quotes, `rdii.c` from EPA SWMM 5.2.4 (https://github.com/USEPA/Stormwater-Management-Model, tag v5.2.4). That code was prepared by the United States Environmental Protection Agency and is in the public domain under 17 USC § 105. The USEPA does not endorse this work.

## This submission's own work

All other Lean code and proofs in `lean/`, and the scripts in `code/`: Copyright 2026 Robert Dickinson, MIT licence. Text: CC BY 4.0.
