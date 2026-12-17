# OpenSWMM 6 patch: `RDII_UH_METHOD`

`rdii-uh-method-conserving.patch` is a diff against
[HydroCouple/openswmm.engine](https://github.com/HydroCouple/openswmm.engine), branch `swmm6_rel`,
commit 03becde (2026-12-07, reports itself as 6.0.0-alpha.4).

```
git -C openswmm.engine checkout 03becde
git -C openswmm.engine apply /path/to/rdii-uh-method-conserving.patch
```

What it adds, how it was tested and what it leaves undone are in `../README.md`, section
"The SWMM6 option".

## Status

A patch file only. It has not been proposed to the OpenSWMM maintainers.

## Licence and credit

The patch modifies files of the OpenSWMM Engine, Copyright 2026 HydroCouple Developers and
Caleb Buahin, licensed under the Apache License, Version 2.0
(http://www.apache.org/licenses/LICENSE-2.0). The unchanged lines the diff shows for context are
theirs. The added lines are offered under the same licence. A redistributed build that includes
this patch must keep OpenSWMM's `LICENSE` and `NOTICE` and mark the changed files as changed
(Apache-2.0 §4).

## AI use

Claude (Anthropic, Fable 5.2) wrote the patch and its unit tests at Bob Dickinson's request
(2026-12-08), tests first. Bob chose OpenSWMM 6, and an option that is off by default, as the
place for the fix.
