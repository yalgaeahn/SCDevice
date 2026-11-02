# Simulation Examples

Current source is grouped under the [coursework_sqnl project](../projects/coursework_sqnl/README.md).
The previous six-resonator entry points have been removed. Use the current
single-qubit chip v1/v2 workflows below.

## SCDevice Simulation Workflow Policy

Current DoublePadsSQNL transmon target values come from the Anton Potocnik transmon calculator
(`https://antonpotocnik.com/?p=560257`) and are treated as the source of truth for capacitance geometry targeting:

- `E_C / h = 0.22 GHz`
- `C_sigma = 88.0474 fF`
- `E_J / h = 16.3332 GHz`
- `L_J = 9.99997 nH`
- `I_C = 32.8974 nA`
- `R_N = 8403.70 ohm`
- `f_ge = 5.14157 GHz`
- `f_ef = 4.92157 GHz`
- `f_gf / 2 = 5.03157 GHz`
- `anharmonicity = 0.22 GHz`

The code source of truth is `projects/coursework_sqnl/simulations/transmon_targets.py`; simulation scripts should import these
constants instead of redefining local target values.

SCDevice simulation code must reuse the KQCircuits simulation workflow directly. SCDevice scripts are only responsible
for geometry construction, sweep case generation, and SCDevice-specific metadata.

Required conventions:

- Use KQCircuits APIs directly: `export_simulation_oas`, `export_ansys`, `export_elmer`, and `PostProcess`.
- Do not create SCDevice-local Ansys batch wrappers or copied helper scripts.
- Do not modify or replace KQCircuits Ansys helper conventions: `create_capacitive_pi_model.py`, `create_reports.py`,
  `export_solution_data.py`, and `produce_cmatrix_table.py`.
- Q3D capacitance matrix output follows KQCircuits PI-model convention. Diagonal terms are shunt/self PI terms and
  off-diagonal terms are positive mutual PI terms.
- SCDevice-specific target analysis, such as `C_sigma` or transmon frequency, must be a secondary report that reads KQ
  standard outputs. It must not replace KQ result files or reinterpret raw matrices with a different convention.

## Current single-qubit readout workflow

Run from the SCDevice repository root in the configured Python environment.
The commands below export inputs; they do not run HFSS.

### 1. Export and check one case

```bash
python -m projects.coursework_sqnl.simulations.readout_res_sqnl_v2_sim \
  --export-dir projects/coursework_sqnl/tmp/readout_v2_pilot --smoke-check
```

For chip v1, use `readout_res_sqnl_sim` instead. Defaults come from the current
chip and simulation source; inspect `--help` before selecting solver settings.

### 2. Select a small sweep

Both readout scripts accept comma lists or `start:stop:step` ranges for coupling
lengths and gaps. Chip v1 also accepts `--lengths`; v2 retains its fixed
chip-default resonator length.

```bash
python -m projects.coursework_sqnl.simulations.readout_res_sqnl_v2_sim \
  --coupling-lengths 400,500 --gaps 25,27 \
  --export-dir projects/coursework_sqnl/tmp/readout_v2_sweep
```

### 3. Run the solver on Windows

Run `simulation.bat` from the exported folder on the Ansys computer. Preserve
its JSON definitions together with the resulting `*_SMatrix.s2p` files so the
summary can attach design parameters to each case.

### 4. Summarize existing results

```bash
python -m projects.coursework_sqnl.simulations.readout_res_sqnl_v2_sim \
  --summarize-only --export-dir projects/coursework_sqnl/tmp/readout_v2_sweep
```

Summary mode writes `readout_resonator_summary.csv` and
`readout_resonator_summary.json`, with frequency, loaded Q, estimated coupling
Q, notch depth and design parameters. It does not export geometry, launch the
solver, or clear the directory. Without `--export-dir` it reads the normal
script-specific output directory under projects/coursework_sqnl/tmp.

The Qc estimate retains the previous notch-depth/bandwidth method, not a
complex circle fit. Use `--qc-min` and `--qc-max` to override the 50,000–100,000
comparison range. Interpret estimates only when the sweep resolves the notch
and both half-depth crossings; unavailable bandwidth gives null Q values.

### 5. Eigenmode analysis

Use `sqnl_chip_v1_eigenmode` or `sqnl_chip_v2_eigenmode` with `--mode fast`,
`--mode pyepr`, or `--mode both`. Inspect `--help` for available crop and solver
settings. The shared geometry checks remain in
`projects/coursework_sqnl/simulations/common/readout_geometry.py`.

The old six-resonator sweep/eigenmode scripts and their multi-resonator builder
have been removed. Missing historical `test.py` examples are documented
separately in [test-py-simulation-example.md](test-py-simulation-example.md).
