"""Direct and interpolated single-laser sphere scattering."""

import numpy as np
from scipy.interpolate import RegularGridInterpolator
from .fluidics.population_events import PopulationEvents
from importlib.metadata import version
from .opto_electronics import ScatteringModel
from .sub_frames.events import EventDataFrame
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
    if (
        optics.source._has_multiple_lasers
        or channel.optical_filter is not None
        or list(channel.signals) != ["scatter"]
    ):
        raise ValueError("Use one laser and an unfiltered scatter detector.")
    if (shell_thickness is None) != (shell_index is None):
        raise ValueError("Supply both shell_thickness and shell_index.")

    inputs = [diameter.m_as("m"), refractive_index, medium]
    if shell_thickness is not None:
        inputs.extend([shell_thickness.m_as("m"), shell_index])
    sizes, indices, media, *shell = np.broadcast_arrays(*inputs)
    for values in (sizes, indices, media, *shell):
        if (
            not values.size
            or not np.isrealobj(values)
            or not np.isfinite(values).all()
            or np.any(values <= 0)
        ):
            raise ValueError("Lengths and indices must be nonempty, finite, positive and real.")

    frame = EventDataFrame(index=range(sizes.size))
    frame.set_column("x", np.zeros(sizes.size), unit=ureg.meter)
    frame.set_column("y", np.zeros(sizes.size), unit=ureg.meter)
    frame.set_column("MediumRefractiveIndex", media.ravel(), unit=ureg.RIU)
    if shell:
        thickness, coating = shell
        core = sizes - 2 * thickness
        if np.any(core <= 0):
            raise ValueError("The shell must leave a positive core diameter.")
        frame.set_column("CoreDiameter", core.ravel(), unit=ureg.meter)
        frame.set_column("ShellThickness", thickness.ravel(), unit=ureg.meter)
        frame.set_column("CoreRefractiveIndex", indices.ravel(), unit=ureg.RIU)
        frame.set_column("ShellRefractiveIndex", coating.ravel(), unit=ureg.RIU)
    else:
        frame.set_column("Diameter", sizes.ravel(), unit=ureg.meter)
        frame.set_column("RefractiveIndex", indices.ravel(), unit=ureg.RIU)
    particles = PopulationEvents(
        dataframe=frame,
        population=None,
        sampling_method=None,
        name="Sweep",
        scatterer_type="CoreShellPopulation" if shell else "SpherePopulation",
        metadata={},
    )
    ScatteringModel(source=optics.source, detector=channel).run([particles])
    return frame[detector].to("W").reshape(sizes.shape)


def _configuration(*, optics):
    """Identify the wavelength and all detector inputs used by the scattering kernel."""
    if optics.source._has_multiple_lasers or any(
        detector.optical_filter is not None or list(detector.signals) != ["scatter"]
        for detector in optics.detectors
    ):
        raise ValueError("Response tables require one laser and unfiltered scatter channels.")
    return (
        float(optics.source.wavelength.m_as("m")),
        tuple(
            (
                detector.name,
                detector.numerical_aperture,
                detector.cache_numerical_aperture,
                detector.gamma_angle,
                detector.phi_angle,
                detector.sampling,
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
            if (
                axis.ndim != 1
                or axis.size < 2
                or not np.isfinite(axis).all()
                or axis[0] <= 0
                or np.any(np.diff(axis) <= 0)
            ):
                raise ValueError("Provide two or more positive increasing values per axis.")
        if not np.isfinite(medium) or medium <= 0 or not np.isfinite(rtol) or rtol < 0:
            raise ValueError("Invalid medium or relative tolerance.")
        self._medium = medium
        self._rtol = rtol
        self._interpolate = None

    def _direct(self, *, points, optics):
        """Return on-axis powers per squared field for paired diameter and index rows."""
        frame = EventDataFrame(index=range(len(points)))
        for name in ("x", "y"):
            frame.set_column(name, np.zeros(len(points)), unit=ureg.meter)
        frame.set_column("Diameter", points[:, 0], unit=ureg.meter)
        frame.set_column("RefractiveIndex", points[:, 1], unit=ureg.RIU)
        frame.set_column("MediumRefractiveIndex", np.full(len(points), self._medium), unit=ureg.RIU)
        block = PopulationEvents(
            dataframe=frame,
            population=None,
            sampling_method=None,
            name="grid",
            scatterer_type="SpherePopulation",
            metadata={},
        )
        for detector in optics.detectors:
            ScatteringModel(source=optics.source, detector=detector).run([block])
        origin = np.zeros(1) * ureg.meter
        field = optics.source.get_amplitude_signal(x=origin, y=origin, z=origin).m_as("V/m")[0]
        if not np.isfinite(field) or field == 0:
            raise ValueError("A nonzero on-axis field is required.")
        return np.column_stack([frame[d.name].m_as("W") for d in optics.detectors]) / field**2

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
            interpolate = RegularGridInterpolator(axes, values.reshape(*grid.shape[:2], -1))
            centers = [(axis[:-1] + axis[1:]) / 2 for axis in axes]
            probes = np.stack(np.meshgrid(*centers, indexing="ij"), axis=-1)
            reference = self._direct(points=probes.reshape(-1, 2), optics=self._optics).reshape(
                *probes.shape[:2], -1
            )
            error = np.abs(interpolate(probes) - reference) / np.maximum(
                np.abs(reference), np.finfo(float).tiny
            )
            failed = ~(error <= self._rtol).all(axis=2)
            if iteration == refinements or not failed.any():
                break
            axes = tuple(
                np.union1d(axis, centers[i][failed.any(axis=1 - i)]) for i, axis in enumerate(axes)
            )
        self._axes = axes
        self._interpolate = interpolate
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
            response=self._interpolate.values,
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
            if str(data["configuration"]) != repr(table._key) or str(data["backend"]) != version(
                "PyMieSim"
            ):
                raise ValueError("Incompatible optical configuration or PyMieSim version.")
            table._interpolate = RegularGridInterpolator(table._axes, data["response"])
            table._error = data["errors"]
            table._failed = ~(table._error <= table._rtol).all(axis=2)
            return table

    def validate(self):
        """Return relative midpoint errors shaped (D-1, R-1, detectors) from the last build."""
        if self._interpolate is None:
            raise ValueError("Build the table first.")
        return self._error.copy()

    def apply(self, *, event_collection, optics):
        """Write detector powers in watts, falling back to direct calculation for unsafe rows."""
        if self._interpolate is None or _configuration(optics=optics) != self._key:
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
                subset = block.copy()
                subset.dataframe.drop(index=frame.index[valid], inplace=True)
                optics.add_coupling_to_dataframe(event_collection=[subset])
            field = optics.source.get_amplitude_signal(
                x=frame["x"][valid],
                y=frame["y"][valid],
                z=np.zeros(valid.sum()) * ureg.meter,
            ).m_as("V/m")
            power = self._interpolate(points[valid]) * field[:, None] ** 2
            for column, detector in enumerate(optics.detectors):
                result = np.empty(len(frame))
                result[valid] = power[:, column]
                if not valid.all():
                    result[~valid] = subset.dataframe[detector.name].m_as("W")
                frame.set_column(detector.name, result, unit=ureg.watt)
