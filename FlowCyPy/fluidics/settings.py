"""Geometry and operating parameters for a reusable instrument."""

from dataclasses import dataclass
from .flow_cell import FlowCell
from .scatterer_collection import ScattererCollection
from .system import Fluidics
from ..units import ureg


@dataclass(frozen=True, kw_only=True)
class CellGeometry:
    """Rectangular channel width and height as lengths."""

    width: object
    height: object


@dataclass(frozen=True, kw_only=True)
class FlowSettings:
    """Cell geometry, sample and sheath volume rates, and dynamic viscosity."""

    flow_cell: CellGeometry
    sample_flow: object
    sheath_flow: object
    viscosity: object = 1e-3 * ureg.pascal * ureg.second
    event_scheme: str = "uniform-random"
    transverse_sampling_scheme: str = "velocity-weighted"
    perfectly_aligned: bool = False

    @property
    def plot(self):
        """Return Plotly diagnostics for this component."""
        from FlowCyPy.plotting.components import FlowPlots

        return FlowPlots(settings=self)

    def build(self):
        """Return a fresh native fluidics subsystem with no attached sample."""
        cell = FlowCell(
            width=self.flow_cell.width,
            height=self.flow_cell.height,
            sample_volume_flow=self.sample_flow,
            sheath_volume_flow=self.sheath_flow,
            viscosity=self.viscosity,
            event_scheme=self.event_scheme,
            transverse_sampling_scheme=self.transverse_sampling_scheme,
            perfectly_aligned=self.perfectly_aligned,
        )
        collection = ScattererCollection()
        return Fluidics(flow_cell=cell, scatterer_collection=collection)
