# SQNL flagship TC3Q

This project holds the KAIST SQNL TC3Q chip layout for design revisions in KQCircuits.

The [original QuantumPro layout](reference/TC3Q_design_1st_%28junction_size_170%29_260911.gds)
is the reference for comparing future revisions.

## Q3D pad capacitance extraction

From the SCDevice root, generate the Windows solver inputs with the project Python:

```sh
.venv/bin/python -m projects.flagship_sqnl.simulations.q3d --backside open
.venv/bin/python -m projects.flagship_sqnl.simulations.q3d --backside grounded
```

Each job is written to `tmp/flagship_sqnl/v3/tc3q_q3d_<backside>/`. The exporter
rereads the solver GDS and compares the retained front metal to the source on the 1 nm
mask grid. The full-die model uses layer 0/0 as a thin perfect conductor on
380 µm high-resistivity silicon. Relative permittivity defaults to 11.45 and
can be specified with `--epsilon-r`. The open case has no backside conductor.
The grounded case places an ideal ground plane directly at the Si backside.
Both omit package walls and junction e-beam metal. Add junction capacitances
separately when constructing the circuit Hamiltonian.

The output retains the shared pad, the twelve Q1–Q3 and S1–S3 electrodes, and
seven auxiliary conductors as 20 signal nets. The eight peripheral sibling-qubit
pads (original IDs 19–26) are omitted from the Q3D geometry. Their ground-plane openings remain
as drawn, so the model excludes the electrostatic loading of those pads. Original IDs 27 and 28 are now Net19 and Net20. Front ground includes
the ground-terminated flux traces and is the reference. See `net_map.json` for the AEDT excitation names and bounding
boxes. Choose the external circuit terminations when reducing the matrix.

On the licensed Windows machine, run `simulation.bat` from inside the chosen
job folder after checking its path to `ansysedt.exe`. Check adaptive
convergence in AEDT, including the stability of the small mutual capacitances
used for the gate model. Copy `SIM1_project_results.json` back into the
matching Mac job folder. KQCircuits reports a capacitive PI network. The
following command reconstructs a separate, labeled Maxwell matrix in fF from
the named PI terms (example for the open case):

```sh
.venv/bin/python -m projects.flagship_sqnl.simulations.maxwell_matrix \
  tmp/flagship_sqnl/v3/tc3q_q3d_open/SIM1_project_results.json
```
