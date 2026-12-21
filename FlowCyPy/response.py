"""Direct and interpolated single-laser sphere scattering."""

import numpy as np
from ._utils import _bilinear
from .arrays import Block
from importlib.metadata import version
from .opto_electronics import ScatteringModel
from .units import ureg


def sphere_power(
    *,
    instrument,
    detector,
    diameter,
    refractive_index,
    medium=1.33,
    shell_thickness=None,
    shell_index=None,
):
    """Compute on-axis scatter before detector noise for a single laser.

    Parameters
    ----------
    instrument : FlowCytometer
        Configured instrument with a single illuminating wavelength.
    detector : str
        Name of an unfiltered scatter channel.
    diameter : Quantity
        Outer diameter with length units, scalar or array.
    refractive_index, medium : array_like
        Positive real refractive indices of the particle core and medium.
    shell_thickness : Quantity, optional
        Positive radial thickness with length units, less than half the diameter.
    shell_index : array_like, optional
        Positive real shell index. Supply both shell inputs for coated spheres.

    Returns
    -------
    Quantity
        Collected power in watts with the broadcast shape of the particle and
        medium parameters. Every particle is placed at the beam center.
    """
    optics = instrument.opto_electronics
    channel = next((item for item in optics.detectors if item.name == detector), None)
    if channel is None:
        raise ValueError(f"Unknown detector {detector!r}.")
    if optics.source._has_multiple_lasers or channel.optical_filter is not None or list(channel.signals) != ["scatter"]:
        raise ValueError("Use one laser and an unfiltered scatter detector.")
    if (shell_thickness is None) != (shell_index is None):
        raise ValueError("Supply both shell_thickness and shell_index.")

    inputs = [diameter.m_as("m"), refractive_index, medium]
    if shell_thickness is not None:
        inputs.extend([shell_thickness.m_as("m"), shell_index])
    sizes, indices, media, *shell = np.broadcast_arrays(*inputs)
    for values in (sizes, indices, media, *shell):
        if not values.size or not np.isrealobj(values) or not np.isfinite(values).all() or np.any(values <= 0):
            raise ValueError("Lengths and indices must be nonempty, finite, positive and real.")

    columns = dict(x=np.zeros(sizes.size) * ureg.m, y=np.zeros(sizes.size) * ureg.m, MediumRefractiveIndex=media.ravel() * ureg.RIU)
    if shell:
        thickness, coating = shell
        core = sizes - 2 * thickness
        if np.any(core <= 0):
            raise ValueError("The shell must leave a positive core diameter.")
        columns.update(CoreDiameter=core.ravel() * ureg.m, ShellThickness=thickness.ravel() * ureg.m, CoreRefractiveIndex=indices.ravel() * ureg.RIU, ShellRefractiveIndex=coating.ravel() * ureg.RIU)
    else:
        columns.update(Diameter=sizes.ravel() * ureg.m, RefractiveIndex=indices.ravel() * ureg.RIU)
    particles = Block(columns=columns, scatterer_type="CoreShellPopulation" if shell else "SpherePopulation")
    ScatteringModel(source=optics.source, detector=channel).run([particles])
    return particles[detector].to("W").reshape(sizes.shape)


def _configuration(*, optics):
    """Identify the wavelength and all detector inputs used by the scattering kernel."""
    if optics.source._has_multiple_lasers or any(detector.optical_filter is not None or list(detector.signals) != ["scatter"] for detector in optics.detectors):
        raise ValueError("Response tables require one laser and unfiltered scatter channels.")
    return (
        float(optics.source.wavelength.m_as("m")),
        float(optics.source.polarization.m_as("radian")),
        tuple(
            (
                detector.name,
                detector.numerical_aperture,
                detector.cache_numerical_aperture,
                detector.gamma_angle,
                detector.phi_angle,
                detector.sampling,
                *((detector.mode_number, detector.rotation.m_as("degree")) if hasattr(detector, "mode_number") else ()),
            )
            for detector in optics.detectors
        ),
    )


class OpticalResponseTable:
    """Bilinear sphere response normalized by squared electric field.

    Parameters
    ----------
    instrument : FlowCytometer
        Single-laser scatter instrument.
    diameter : pint.Quantity
        Increasing positive length grid of shape (D,).
    refractive_index : array-like
        Increasing positive real indices in RIU of shape (R,).
    medium : float
        Fixed medium index in RIU.
    rtol : float
        Maximum midpoint relative error per cell across detectors. Midpoint
        checks cannot guarantee accuracy everywhere near narrow resonances.
    """

    def __init__(self, *, instrument, diameter, refractive_index, medium=1.33, rtol=0.01):
        self._optics = instrument.opto_electronics
        self._key = _configuration(optics=self._optics)
        self._axes = (
            np.array(diameter.m_as("m"), dtype=float),
            np.array(refractive_index, dtype=float),
        )
        for axis in self._axes:
            if axis.ndim != 1 or axis.size < 2 or not np.isfinite(axis).all() or axis[0] <= 0 or np.any(np.diff(axis) <= 0):
                raise ValueError("Provide two or more positive increasing values per axis.")
        if not np.isfinite(medium) or medium <= 0 or not np.isfinite(rtol) or rtol < 0:
            raise ValueError("Invalid medium or relative tolerance.")
        self._medium = medium
        self._rtol = rtol
        self._response = None

    def _direct(self, *, points, optics):
        """Return on-axis powers per squared field for paired diameter and index rows."""
        columns = dict(
            x=np.zeros(len(points)) * ureg.m,
            y=np.zeros(len(points)) * ureg.m,
            Diameter=points[:, 0] * ureg.m,
            RefractiveIndex=points[:, 1] * ureg.RIU,
            MediumRefractiveIndex=np.full(len(points), self._medium) * ureg.RIU,
        )
        block = Block(columns=columns, scatterer_type="SpherePopulation")
        for detector in optics.detectors:
            ScatteringModel(source=optics.source, detector=detector).run([block])
        origin = np.zeros(1) * ureg.meter
        field = optics.source.get_amplitude_signal(x=origin, y=origin, z=origin).m_as("V/m")[0]
        if not np.isfinite(field) or field == 0:
            raise ValueError("A nonzero on-axis field is required.")
        return np.column_stack([block[d.name].m_as("W") for d in optics.detectors]) / field**2

    def build(self, *, refinements=0):
        """Build the table and optionally bisect axes of failing cells for several rounds."""
        if _configuration(optics=self._optics) != self._key:
            raise ValueError("Optical configuration changed.")
        if not isinstance(refinements, int) or refinements < 0:
            raise ValueError("refinements must be a nonnegative integer.")
        axes = self._axes
        for iteration in range(refinements + 1):
            grid = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1)
            values = self._direct(points=grid.reshape(-1, 2), optics=self._optics)
            response = values.reshape(*grid.shape[:2], -1)
            centers = [(axis[:-1] + axis[1:]) / 2 for axis in axes]
            probes = np.stack(np.meshgrid(*centers, indexing="ij"), axis=-1)
            reference = self._direct(points=probes.reshape(-1, 2), optics=self._optics).reshape(*probes.shape[:2], -1)
            error = np.abs(_bilinear(*axes, response, probes.reshape(-1, 2)).reshape(reference.shape) - reference) / np.maximum(np.abs(reference), np.finfo(float).tiny)
            failed = ~(error <= self._rtol).all(axis=2)
            if iteration == refinements or not failed.any():
                break
            axes = tuple(np.union1d(axis, centers[i][failed.any(axis=1 - i)]) for i, axis in enumerate(axes))
        self._axes = axes
        self._response = response
        self._failed = failed
        self._error = error
        return self

    def save(self, *, path):
        """Save the validated response, axes and optical configuration to an NPZ file."""
        errors = self.validate()
        np.savez_compressed(
            path,
            diameter=self._axes[0],
            index=self._axes[1],
            medium=self._medium,
            tolerance=self._rtol,
            configuration=repr(self._key),
            backend=version("PyMieSim"),
            response=self._response,
            errors=errors,
        )

    @classmethod
    def load(cls, *, instrument, path):
        """Load a saved NPZ response for a matching instrument and PyMieSim version."""
        with np.load(path, allow_pickle=False) as data:
            table = cls(
                instrument=instrument,
                diameter=data["diameter"] * ureg.meter,
                refractive_index=data["index"],
                medium=float(data["medium"]),
                rtol=float(data["tolerance"]),
            )
            if str(data["configuration"]) != repr(table._key) or str(data["backend"]) != version("PyMieSim"):
                raise ValueError("Incompatible optical configuration or PyMieSim version.")
            table._response = data["response"]
            if table._response.shape != (*map(len, table._axes), len(table._optics.detectors)):
                raise ValueError("Invalid response grid shape.")
            table._error = data["errors"]
            table._failed = ~(table._error <= table._rtol).all(axis=2)
            return table

    def validate(self):
        """Return relative midpoint errors shaped (D-1, R-1, detectors) from the last build."""
        if self._response is None:
            raise ValueError("Build the table first.")
        return self._error.copy()

    def apply(self, *, event_collection, optics):
        """Write detector powers in watts, falling back to direct calculation for unsafe rows."""
        if self._response is None or _configuration(optics=optics) != self._key:
            raise ValueError("Build a response table for the current optical configuration.")
        for block in event_collection:
            if block.empty:
                continue
            if block.scatterer_type != "SpherePopulation":
                raise ValueError("Response tables support sphere populations only.")
            frame = block.dataframe
            diameter = frame["Diameter"].m_as("m")
            index = frame["RefractiveIndex"].m_as("RIU")
            if np.iscomplexobj(index):
                raise ValueError("Response tables require real refractive indices.")
            points = np.column_stack([diameter, index])
            valid = frame["MediumRefractiveIndex"].m_as("RIU") == self._medium
            cells = []
            for axis, values in zip(self._axes, points.T, strict=True):
                valid &= (values >= axis[0]) & (values <= axis[-1])
                cells.append(np.searchsorted(axis, values, side="right").clip(1, len(axis) - 1) - 1)
            valid &= ~self._failed[tuple(cells)]
            if not valid.all():
                columns = {name: frame[name][~valid] for name in ("Diameter", "RefractiveIndex", "MediumRefractiveIndex", "x", "y")}
                subset = Block(columns=columns, scatterer_type="SpherePopulation")
                for detector in optics.detectors:
                    ScatteringModel(source=optics.source, detector=detector).run([subset])
            field = optics.source.get_amplitude_signal(
                x=frame["x"][valid],
                y=frame["y"][valid],
                z=np.zeros(valid.sum()) * ureg.meter,
            ).m_as("V/m")
            power = _bilinear(*self._axes, self._response, points[valid]) * field[:, None] ** 2
            for column, detector in enumerate(optics.detectors):
                result = np.empty(len(frame))
                result[valid] = power[:, column]
                if not valid.all():
                    result[~valid] = subset[detector.name].m_as("W")
                frame.set_column(column_name=detector.name, values=result * ureg.watt)
