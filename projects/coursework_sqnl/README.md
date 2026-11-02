# coursework_sqnl

This project owns all SQNL coursework PCells and simulation source. Simulation
results computed on other computers are outside this source reorganization.

```text
projects/coursework_sqnl/
├── __init__.py
├── chips/          # Chip v1, chip v2, laser layout; includes resonator geometry
├── qubits/         # DoublePadsSQNL and laser coupler footprint
├── junctions/      # Manhattan single junction, simulation terminals and type registration
├── util/           # Shared chip construction, excluded from GUI PCell discovery
├── simulations/   # Capacitance, eigenmode, readout S-parameters and EPR workflows
│   ├── common/     # Shared geometry, readout and eigenmode workflows
│   ├── epr/
│   ├── post_process/
│   └── python_sitecustomize/
└── README.md
```

## PCells

| Component | Source |
| --- | --- |
| Chip v1 | [sqnl_chip_v1.py](chips/sqnl_chip_v1.py) |
| Chip v2 | [sqnl_chip_v2.py](chips/sqnl_chip_v2.py) |
| Laser layout | [sqnl_chip_v1_laser_no_qubit.py](chips/sqnl_chip_v1_laser_no_qubit.py) |
| Qubit | [double_pads_sqnl.py](qubits/double_pads_sqnl.py) |
| Laser coupler | [double_pads_sqnl_laser_coupler.py](qubits/double_pads_sqnl_laser_coupler.py) |
| Fabrication junction | [manhattan_single_junction_v2.py](junctions/manhattan_single_junction_v2.py) |
| Simulation junction | [direct_lead_sim.py](junctions/direct_lead_sim.py) |

Readout resonators are built inside the chip classes. Chip v1 routes from the
short through the feedline coupling section and meander to the qubit. Chip v2
routes from the qubit through the coupling section and meander to the short.

The chip classes expose the current single-qubit layout only. Unused charge-line
builders and blocked test-resonator builders have been removed, along with
`use_test_resonators`, `test_res_lengths`, `n_fingers`, `l_fingers` and
`type_coupler`. Remove these keys from old chip parameter dictionaries before
reusing them. Qubit drive-port definitions remain available.

Readout resonators require `use_qubits=True`. Setting `use_qubits=False` while
`use_readout_resonators=True` reports an error on the KLayout cell before chip
geometry is generated. To omit the qubit, disable both options. This validation
also applies to the laser layout, where the qubit component is a coupler footprint.

## Shared implementation

- `util/chip_base.py`: common chip parameters, launcher/feedline construction,
  qubit placement helper and readout assembly. Concrete chip classes retain
  their own coupling defaults, qubit construction and resonator routing.
- `simulations/common/chip_geometry.py`: static geometry conversion, reference
  point copying and export JSON/GDS inspection.
- `simulations/common/readout.py`: two-port construction, sweep parsing/case
  generation and HFSS export.
- `simulations/common/eigenmode.py`: junction-port model, target metadata,
  pyEPR post-processing, settings overrides and eigenmode export.
- `simulations/common/readout_geometry.py`: geometry checks and warning filtering.

Version-specific entry points keep their CLI defaults, filenames, output names,
crop geometry and smoke checks. Thin wrappers pass variant functions and settings
explicitly to the common workflows. The shared Chip subclass lives in `util/`
so KQCircuits does not register it as an additional user-facing PCell.

## Imports and KLayout

```python
from projects.coursework_sqnl.chips.sqnl_chip_v2 import SqnlSingleV2
from projects.coursework_sqnl.qubits.double_pads_sqnl import DoublePadsSQNL
from projects.coursework_sqnl.junctions import SQNL_DIRECT_LEAD_SIM
```

Open SCDevice as the VSCode workspace. Select a PCell file in this project and
run **Open in KLayout**. The local KQCircuits loader discovers Python project
packages under `SCDevice/projects/` and preserves their fully qualified imports.
No extra source-path environment variable is needed for this checkout.
Class names, PCell names and drawing parameters are retained. Old
`scdevice_pcells` Python imports must be updated.

## Simulations

Run from the SCDevice root with the configured Python environment:

```bash
python -m projects.coursework_sqnl.simulations.readout_res_sqnl_v2_sim --help
python -m projects.coursework_sqnl.simulations.sqnl_chip_v2_eigenmode --help
python -m projects.coursework_sqnl.simulations.double_pads_sqnl_capacitance --help
```

| Task | Module basename under `projects.coursework_sqnl.simulations` |
| --- | --- |
| Chip v1 / v2 readout | `readout_res_sqnl_sim` / `readout_res_sqnl_v2_sim` |
| Chip v1 / v2 cropped eigenmodes | `sqnl_chip_v1_eigenmode` / `sqnl_chip_v2_eigenmode` |
| Qubit capacitance | `double_pads_sqnl_capacitance` |
| Qubit eigenmodes | `double_pads_sqnl_eigenmode` |
| Quasi-static EPR | `double_pads_sqnl_epr_sim` |

The previous six-resonator entry points have been removed. Current v1/v2
readout scripts provide coupling/gap sweeps and `--summarize-only`; v1 also
exposes length sweeps. V2 retains its existing fixed chip-default length.
Shared geometry checks are in `simulations/common/readout_geometry.py`; S21
summary analysis is in `simulations/post_process/readout_summary.py`.

Summarize existing results without exporting or clearing files:

```bash
python -m projects.coursework_sqnl.simulations.readout_res_sqnl_v2_sim \
  --summarize-only --export-dir /path/to/existing/hfss_export
```

This writes `readout_resonator_summary.csv` and `.json`. The reported Qc is the
previous bandwidth/notch-depth estimate, not a complex circle fit. The default
Qc target range remains 50,000–100,000 and can be changed with `--qc-min` and
`--qc-max`. Without `--export-dir`, summary mode reads the script's normal
projects/coursework_sqnl/tmp output folder and does not clear it.

Shared targets are in [transmon_targets.py](simulations/transmon_targets.py).
Exports and smoke checks do not run the external solver. Ansys batch execution
and pyEPR runtime helpers target Windows. Default outputs are in projects/coursework_sqnl/tmp;
use `--export-dir` for another destination. Repeated default exports can clear
previous contents.

## Related documentation

- [Repository setup](../../README.md)
- [Simulation conventions and historical examples](../../docs/simulation-examples.md)
- [Geometry notes](../../docs/double-pads-sqnl-geometry-plan.md)
- [Framework maintenance](../../docs/kqcircuits-maintenance.md)

To add a separate project, create a sibling Python package under `projects/`
with its own `__init__.py`, PCells, simulations and README. Keep project-specific
components inside that project and shared framework work in KQCircuits.
