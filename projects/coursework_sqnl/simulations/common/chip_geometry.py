"""Chip geometry conversion, reference points and exported-layer inspection."""

import json

from kqcircuits.defaults import default_layers
from kqcircuits.elements.element import get_refpoints
from kqcircuits.pya_resolver import pya


def get_cell_refpoints(cell):
    refpoint_layer = cell.layout().layer(default_layers["refpoints"])
    return get_refpoints(refpoint_layer, cell, rec_levels=None)


def static_cell_for_simulation(cell):
    if cell.pcell_declaration() is None:
        return cell

    layout = cell.layout()
    return layout.cell(layout.convert_cell_to_static(cell.cell_index()))


def copy_relevant_refpoints(simulation, refpoints):
    for key in (
        "W_port",
        "E_port",
        "qb_0_port_cplr",
        "qb_0_base",
        "readout_0_short",
    ):
        if key in refpoints:
            simulation.refpoints[key] = refpoints[key]


def load_exported_json(export_path, simulation):
    with open(export_path / f"{simulation.name}.json", "r", encoding="utf-8-sig") as file:
        return json.load(file)


def first_value(value):
    if isinstance(value, list):
        return value[0]
    return value


def exported_setting(exported, name):
    return exported.get("analysis_setup", {}).get(name, exported.get("parameters", {}).get(name))


def recursive_shape_count(cell, layer_index):
    return sum(1 for _ in cell.begin_shapes_rec(layer_index))


def exported_gds_layer_counts(export_path, exported):
    gds_path = export_path / exported["gds_file"]
    assert gds_path.exists(), f"Missing exported GDS: {gds_path.name}."
    assert gds_path.stat().st_size > 66, f"Exported GDS is empty: {gds_path.name}."

    gds_layout = pya.Layout()
    gds_layout.read(str(gds_path))
    top_cells = list(gds_layout.top_cells())
    assert top_cells, f"Exported GDS has no top cells: {gds_path.name}."

    counts = {}
    for layer_name, layer_data in exported["layers"].items():
        layer_number = layer_data.get("layer")
        if layer_number is None:
            continue
        layer_index = gds_layout.layer(pya.LayerInfo(int(layer_number), 0))
        counts[layer_name] = sum(recursive_shape_count(top, layer_index) for top in top_cells)
    return counts
