# Project Agent Rules

- **Identity**: Read `project.yaml` at the repo root for `id`, `site`, `domain`, `status`, and linked `data` paths.
- **Repository Model**: `KQCircuits/` is an upstream-derived Git submodule; commit and push `KQCircuits/` before updating its submodule pointer in `SCDevice`. Keep site-specific chip code under `projects/<project_name>/`.
- **Institutional Boundary**: Tag site-specific wafer/chip designs (e.g., KAIST SQNL TC3Q under `projects/flagship_sqnl/`) with their true site (`KAIST` vs `KRISS`) when retaining in Hindsight or archiving to `ResearchData/`.
- **Hindsight Memory (`research` bank)**:
  - Call `recall` or `reflect` before layout revisions, EPR/capacitance extraction, or GDS export troubleshooting.
  - Retain verified design parameters, EM simulation takeaways, and negative results tagged with `[Site: <KRISS|KAIST|Shared>] [Project: SCDevice]`, Git commit hash, and `ResearchData/<fab|hardware|sim>/<id>` paths. Never retain secrets.
- **Results & `ResearchData/` Promotion**:
  - Keep transient KLayout/simulation scratch outputs in `.gitignore`d `tmp/` or `projects/<name>/tmp/`.
  - Promote verified GDS masks, fabrication packages, and heavy EM simulation results to `ResearchData/<fab|hardware|sim>/<YYYY-MM_...>/` with `manifest.yaml`, and append the path to `project.yaml` (`data:`).
