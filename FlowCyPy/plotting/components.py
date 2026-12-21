"""Plotly diagnostics evaluated with the same kernels as an experiment."""

from dataclasses import dataclass
import numpy as np
import plotly.graph_objects as go
from ..units import ureg


@dataclass(frozen=True, kw_only=True)
class BeamPlots:
    """Focal-plane diagnostics for Gaussian illumination."""

    beam: object

    def intensity(self):
        """Return focal irradiance in W/m² covering two waist radii on each side."""
        source = self.beam.build()
        y = np.linspace(-2, 2, 121) * source.waist_y.m_as("um")
        z = np.linspace(-2, 2, 121) * source.waist_z.m_as("um")
        across, along = np.meshgrid(y, z)
        values = source.get_irradiance_signal(x=np.zeros(across.size) * ureg.um, y=across.ravel() * ureg.um, z=along.ravel() * ureg.um)
        trace = go.Heatmap(x=y, y=z, z=values.m_as("W/m**2").reshape(across.shape), colorbar_title="W/m²", colorscale="Viridis")
        return go.Figure(trace).update_layout(xaxis_title="Across flow (µm)", yaxis_title="Along flow (µm)", yaxis_scaleanchor="x")


@dataclass(frozen=True, kw_only=True)
class FlowPlots:
    """Diagnostics for a fresh flow cell with the configured operating rates."""

    settings: object

    def velocity_profile(self):
        """Return the axial speed over the rectangular cross section."""
        cell = self.settings.build().flow_cell
        y = np.linspace(-0.5, 0.5, 81) * cell.width.m_as("m")
        z = np.linspace(-0.5, 0.5, 81) * cell.height.m_as("m")
        gradient = -cell._cpp_Q_total / cell._cpp_compute_channel_flow(-1.0)
        speeds = np.array([[cell._cpp_get_velocity(a, b, gradient) for a in y] for b in z])
        trace = go.Heatmap(x=y * 1e6, y=z * 1e6, z=speeds, colorbar_title="m/s", colorscale="Viridis")
        return go.Figure(trace).update_layout(xaxis_title="Transverse y (µm)", yaxis_title="Transverse z (µm)", yaxis_scaleanchor="x")

    def sample_distribution(self, *, count=1000, seed=42):
        """Plot seeded transverse positions with speed encoded in color."""
        if not isinstance(count, int) or not 0 < count <= np.iinfo(np.int32).max:
            raise ValueError("Supply a positive sample count within the native integer range.")
        cell = self.settings.build().flow_cell
        cell.seed(seed)
        y, z, speed = cell.sample_transverse_profile(n_samples=count)
        trace = go.Scattergl(x=y.m_as("um"), y=z.m_as("um"), mode="markers", marker=dict(color=speed.m_as("m/s"), colorscale="Viridis", showscale=True, colorbar_title="m/s"))
        return go.Figure(trace).update_layout(xaxis_title="Transverse y (µm)", yaxis_title="Transverse z (µm)", yaxis_scaleanchor="x")


@dataclass(frozen=True, kw_only=True)
class SamplePlots:
    """Equal-size draws from sphere presets, independent of relative abundance."""

    sample: object

    def _draw(self, *, count, seed):
        if not isinstance(count, int) or count < 1:
            raise ValueError("Sample count must be a positive integer.")
        for index, population in enumerate(self.sample.populations):
            values = self.sample._draw_population(index=index, count=count, seed=seed)
            if "Diameter" not in values:
                raise ValueError("Use sphere populations for diameter versus refractive index.")
            yield population.name, values["Diameter"].m_as("nm"), values["RefractiveIndex"].m_as("RIU")

    def phase_space(self, *, count=1000, seed=42):
        """Plot diameter and refractive index for count seeded samples per population."""
        figure = go.Figure()
        for name, diameter, index in self._draw(count=count, seed=seed):
            figure.add_scattergl(name=name, x=diameter, y=index, mode="markers", marker_opacity=0.55)
        return figure.update_layout(xaxis_title="Diameter (nm)", yaxis_title="Refractive index")

    def diameter(self, *, count=1000, seed=42):
        """Plot sampled sphere diameters in nanometers."""
        figure = go.Figure()
        for name, diameter, _ in self._draw(count=count, seed=seed):
            figure.add_histogram(name=name, x=diameter, opacity=0.65)
        return figure.update_layout(barmode="overlay", xaxis_title="Diameter (nm)", yaxis_title="Count")

    def refractive_index(self, *, count=1000, seed=42):
        """Plot sampled sphere refractive indices."""
        figure = go.Figure()
        for name, _, index in self._draw(count=count, seed=seed):
            figure.add_histogram(name=name, x=index, opacity=0.65)
        return figure.update_layout(barmode="overlay", xaxis_title="Refractive index", yaxis_title="Count")


@dataclass(frozen=True, kw_only=True)
class AperturePlots:
    """Angular acceptance of the collection pupil in air."""

    aperture: object

    def acceptance_cone(self):
        """Return a detector-local meridional section, showing the central stop."""
        inner, outer = np.arcsin([self.aperture.obscuration, self.aperture.numerical_aperture])
        figure = go.Figure()
        for sign in (-1, 1):
            angles = sign * np.linspace(inner, outer, 100)
            figure.add_scatter(x=np.r_[0, np.sin(angles), 0], y=np.r_[0, np.cos(angles), 0], mode="lines", fill="toself", line_color="#2463aa", showlegend=False)
        return figure.update_layout(xaxis_title="Transverse direction", yaxis_title="Detector axis", yaxis_scaleanchor="x")
