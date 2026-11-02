"""Geometry checks and warning filtering used by current chip eigenmode workflows."""

import contextlib
import logging

from kqcircuits.pya_resolver import pya


def format_value(value):
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:g}".replace(".", "p")


def point_inside_box(point, box):
    return box.left <= point.x <= box.right and box.bottom <= point.y <= box.top


def readout_short_has_no_open_gap_cap(
    simulation,
    resonator_index,
    center_trace_width,
    gap_width,
    probe_length=20,
):
    """Return True when no open-end cap gap exists beyond the readout short endpoint."""
    short = simulation.refpoints[f"readout_{resonator_index}_short"]
    half_width = center_trace_width / 2 + gap_width
    epsilon = 0.1

    if resonator_index != 0:
        raise ValueError("The current single-qubit chip only has resonator index 0.")
    probe_box = pya.DBox(
        pya.DPoint(short.x - half_width, short.y + epsilon),
        pya.DPoint(short.x + half_width, short.y + probe_length),
    )

    gap_region = pya.Region(simulation.cell.begin_shapes_rec(simulation.get_layer("base_metal_gap_wo_grid")))
    probe_region = pya.Region(probe_box.to_itype(simulation.cell.layout().dbu))
    return (gap_region & probe_region).is_empty()


@contextlib.contextmanager
def suppress_from_cell_cell_warning():
    class FromCellCellWarningFilter(logging.Filter):
        def filter(self, record):
            return not record.getMessage().startswith("Trying to set parameters which do not exist: {'cell'} for ")

    warning_filter = FromCellCellWarningFilter()
    root_logger = logging.getLogger()
    root_logger.addFilter(warning_filter)
    try:
        yield
    finally:
        root_logger.removeFilter(warning_filter)
