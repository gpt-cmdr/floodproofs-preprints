# AI assistance

AI was used throughout this work.

- **Builder:** Claude (Anthropic), working as a coding agent in a cloud workspace.
- **What it did:** wrote the Rust port (`dinfdistdown` in TauDEM-fast), the independent comparer (`code/compare.py`), the matrix script (`code/parity_dd.sh.txt`) and the container recipe; ran every build, test and comparison; fixed the nine findings of an automated code review; wrote the Lean proof (`lean/DistDownOrder.lean`); and drafted this paper and its metadata.
- **What the author did:** chose the work and its scope, decided to port bit for bit before any speed work, approved each step before it ran or was published, and reviewed this text.
- **Human review of the code:** the TauDEM-fast maintainer reviewed the port and merged it as pull request #13.
- **Not AI-made:** the reference results come from C++ TauDEM 5.5.0, built from upstream source.
