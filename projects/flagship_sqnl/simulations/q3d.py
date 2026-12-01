"""Export the TC3Q full-die pad capacitance model from the supplied QuantumPro mask."""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

from kqcircuits.pya_resolver import pya
from kqcircuits.simulations.export.ansys.ansys_export import export_ansys
from kqcircuits.simulations.port import InternalPort
from kqcircuits.simulations.simulation import Simulation, get_simulation_layer_by_name

PROJECT = Path(__file__).resolve().parents[1]
MASK = PROJECT / "reference" / "TC3Q_design_1st_(junction_size_170)_260911.gds"

# Interior points (µm) on the two distinct base-metal electrodes of each device.
# "Inner" faces the shared pad, "outer" faces away from it.
SEEDS = {
    "shared_pad": (15, 7),
    "Q1_inner": (0, 1680),
    "Q1_outer": (0, 1880),
    "Q2_inner": (-1590, -1640),
    "Q2_outer": (-1590, -1850),
    "Q3_inner": (1550, -1650),
    "Q3_outer": (1550, -1860),
    "S1_inner": (0, 800),
    "S1_outer": (0, 980),
    "S2_inner": (-1590, -750),
    "S2_outer": (-1590, -940),
    "S3_inner": (1550, -750),
    "S3_outer": (1550, -980),
}


# Interior points on the retained auxiliary electrodes of this mask revision.
AUX_PORTS = {
    "aux_01": (-4577, -2502),
    "aux_02": (-4577, 2497),
    "aux_03": (2702, -3877),
    "aux_04": (-2502, 3847),
    "aux_05": (-2502, 4492),
    "aux_14": (4492, -2502),
    "aux_15": (2497, -4632),
}
SIGNAL_POINTS = {**SEEDS, **AUX_PORTS}
SIBLING_PADS = [f"aux_{i:02d}" for i in range(6, 14)]


class TC3QCapacitance(Simulation):
    """Import already segmented positive metal, including the original ground-grid holes."""

    def create_simulation_layers(self):
        source = pya.Layout()
        source.read(str(MASK))
        raw = pya.Region(source.top_cell().begin_shapes_rec(source.layer(0, 0)))
        self.layout.dbu = source.dbu
        pieces = list(raw.merged().each())
        (ground,) = [p for p in pieces if p.bbox() == self.box.to_itype(source.dbu)]
        pieces.remove(ground)
        signals = {}
        for name, xy in SEEDS.items():
            point = pya.DPoint(*xy).to_itype(source.dbu)
            (polygon,) = [p for p in pieces if p.inside(point)]
            signals[name] = polygon
            pieces.remove(polygon)
        for n, polygon in enumerate(
            sorted(pieces, key=lambda p: (p.bbox().left, p.bbox().bottom)), 1
        ):
            signals[f"aux_{n:02d}"] = polygon
        if len(signals) != 28:
            raise ValueError(
                f"Expected 28 isolated conductors on this mask, found {len(signals)}"
            )

        # Keep the original GDS fracture lines in the perforated ground plane. This
        # avoids writing one polygon containing over 175,000 holes.
        islands = pya.Region()
        for polygon in signals.values():
            islands.insert(polygon)
        raw.merged_semantics = False
        ground_pieces = raw.not_interacting(islands)
        if not (ground_pieces ^ pya.Region(ground)).is_empty():
            raise ValueError(
                "Source ground fragments did not reconstruct the ground plane"
            )

        self.net_map = {}
        if set(SIGNAL_POINTS).union(SIBLING_PADS) != set(signals):
            raise ValueError(
                "Every source island must be accounted for as a signal or an omitted pad"
            )
        excitation_ids = {"top_ground": 0}
        for number, (name, xy) in enumerate(SIGNAL_POINTS.items(), 1):
            point = pya.DPoint(*xy)
            if not signals[name].inside(point.to_itype(source.dbu)):
                raise ValueError(f"Signal location falls outside {name}")
            self.ports.append(InternalPort(number, point))
            excitation_ids[name] = number
        self.expected_regions = {}
        for original_id, (name, region) in enumerate(
            [("top_ground", ground_pieces)]
            + [(name, pya.Region(p)) for name, p in signals.items()]
        ):
            if name in SIBLING_PADS:
                continue
            index = excitation_ids[name]
            layer = get_simulation_layer_by_name(name)
            self.cell.shapes(self.layout.layer(layer)).insert(region)
            self.layers[name] = dict(
                layer=layer.layer, z=0, thickness=0, material="pec", excitation=index
            )
            self.expected_regions[layer.layer] = region
            if index:
                b = region.bbox().to_dtype(source.dbu)
                entry = dict(
                    label=name,
                    original_id=original_id,
                    bbox_um=[b.left, b.bottom, b.right, b.top],
                )
                self.net_map[f"Net{index}"] = entry

        thickness = self.substrate_height[0]
        self.layers["substrate_1"] = dict(
            z=-thickness, thickness=thickness, material="hr_silicon"
        )
        if self.extra_json_data["backside"] == "grounded":
            self.layers["back_ground"] = dict(
                z=-thickness, thickness=0, material="pec", excitation=0
            )


def configure_windows_launcher(job):
    """Anchor the KQCircuits batch to its job folder and allow interactive diagnosis."""
    batch = job / "simulation.bat"
    text = batch.read_text(encoding="utf-8")
    intro = r'''@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
for %%F in ("SIM1.json" "SIM1.gds" "scripts\import_and_simulate.py") do (
    if not exist "%%~F" (
        echo Missing input: "%%~fF"
        popd
        exit /b 1
    )
)
set "run_mode=-RunScriptAndExit"
if /i "%~1"=="debug" set "run_mode=-RunScript"'''
    text = text.replace("@echo off", intro, 1)
    launch, = [line for line in text.splitlines() if " -scriptargs " in line]
    executable, _, _ = launch.partition(" -scriptargs ")
    arguments = r'-scriptargs "%CD%\SIM1.json" %run_mode% "%CD%\scripts\import_and_simulate.py"'
    text = text.replace(launch, f"{executable} {arguments}")
    text += 'set "aedt_status=%errorlevel%"\necho AEDT exit code: %aedt_status%\ntitle Command Prompt\npopd\nexit /b %aedt_status%\n'
    batch.write_text(text, encoding="utf-8", newline="\r\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backside", choices=["open", "grounded"], required=True)
    parser.add_argument("--epsilon-r", type=float, default=11.45)
    parser.add_argument("--export-dir", type=Path)
    args = parser.parse_args()
    if not 1 < args.epsilon_r < float("inf"):
        parser.error("--epsilon-r must be finite and larger than 1")
    # KQCircuits discovers Python files inside project packages. Keep the exported
    # Windows-only AEDT scripts outside that search path.
    target = (
        args.export_dir
        or PROJECT.parents[1]
        / "tmp"
        / PROJECT.name
        / "v3"
        / f"tc3q_q3d_{args.backside}"
    )
    if target.exists():
        parser.error(f"Choose an unused export directory: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        out = Path(temp) / "job"
        out.mkdir()
        sim = TC3QCapacitance(
            pya.Layout(),
            name="SIM1",
            box=pya.DBox(-5000, -5000, 5000, 5000),
            substrate_height=[380.0],
            substrate_material=["hr_silicon"],
            material_dict={"hr_silicon": {"permittivity": args.epsilon_r}},
            extra_json_data={"backside": args.backside},
            small_shape_area=0,
        )
        export_ansys(
            [sim],
            path=out,
            ansys_tool="q3d",
            exit_after_run=True,
            use_floating_islands=False,
            percent_error=0.5,
            minimum_passes=2,
            minimum_converged_passes=2,
            maximum_passes=12,
        )
        configure_windows_launcher(out)
        exported = pya.Layout()
        exported.read(str(out / "SIM1.gds"))
        for layer, expected in sim.expected_regions.items():
            actual = pya.Region(
                exported.top_cell().begin_shapes_rec(exported.layer(layer, 0))
            )
            if exported.dbu != sim.layout.dbu or not (actual ^ expected).is_empty():
                raise ValueError(
                    f"Export changed mask geometry on solver layer {layer}"
                )
        manifest = dict(
            source=MASK.name,
            sha256=hashlib.sha256(MASK.read_bytes()).hexdigest(),
            substrate_um=380,
            epsilon_r=args.epsilon_r,
            backside=args.backside,
            reference="top_ground",
            nets=sim.net_map,
            omitted_original_ids=list(range(19, 27)),
        )
        (out / "net_map.json").write_text(json.dumps(manifest, indent=2) + "\n")
        out.rename(target)
    print(f"Verified 20 signal nets and front ground in {target}; omitted eight sibling pads.")


if __name__ == "__main__":
    main()
