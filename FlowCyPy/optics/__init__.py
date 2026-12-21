"""Collection geometry and illumination independent of detector electronics."""

from dataclasses import dataclass
from math import isfinite
from numbers import Real
import re
import numpy as np
from ..units import ureg
from . import source
from .laser import Laser
from .detector import Detector
from .coupling_model import ScatteringModel

__all__ = ["Aperture", "Detector", "GaussianBeam", "Laser", "PhotonicLantern", "ScatteringModel", "SingleModeFiber", "source"]


@dataclass(frozen=True, kw_only=True)
class GaussianBeam:
    """Gaussian illumination. Supply wavelength and waist radii as lengths, power in watts and polarization as an angle."""

    wavelength: object
    power: object
    waist_y: object
    waist_z: object
    polarization: object = 0 * ureg.degree
    include_shot_noise: bool = True
    include_rin_noise: bool = False
    rin: object = None
    bandwidth: object = None

    @property
    def plot(self):
        """Return Plotly diagnostics for this component."""
        from FlowCyPy.plotting.components import BeamPlots

        return BeamPlots(beam=self)

    def build(self):
        """Construct an independent native source with this beam profile."""
        return source.Gaussian(
            wavelength=self.wavelength,
            optical_power=self.power,
            waist_y=self.waist_y,
            waist_z=self.waist_z,
            polarization=self.polarization,
            include_shot_noise=self.include_shot_noise,
            include_rin_noise=self.include_rin_noise,
            rin=self.rin,
            bandwidth=self.bandwidth,
        )


@dataclass(frozen=True, kw_only=True)
class Aperture:
    """Collect scattered power in a cone in air.

    Parameters
    ----------
    angle, gamma_angle : angle quantities
        PyMieSim phi and gamma offsets. Use angle zero for forward and 90 degrees for side.
    numerical_aperture, obscuration : float
        Dimensionless outer and inner numerical apertures.
    sampling : int
        Angular integration samples.
    """

    angle: object
    numerical_aperture: float
    obscuration: float = 0.0
    gamma_angle: object = 0 * ureg.degree
    sampling: int = 200

    @property
    def plot(self):
        """Return Plotly diagnostics for this component."""
        from FlowCyPy.plotting.components import AperturePlots

        return AperturePlots(aperture=self)

    def __post_init__(self):
        if not all(isinstance(value, Real) and not isinstance(value, bool) for value in (self.numerical_aperture, self.obscuration)):
            raise TypeError("Pass numerical apertures as plain numbers.")
        if not 0 <= self.obscuration < self.numerical_aperture <= 1:
            raise ValueError("Air collection requires 0 <= obscuration < numerical_aperture <= 1.")
        if not isinstance(self.sampling, int) or self.sampling < 2:
            raise ValueError("Provide at least two angular samples.")
        if not all(isfinite(angle.m_as("rad")) for angle in (self.angle, self.gamma_angle)):
            raise ValueError("Expected finite angles.")


def mode_parameters(*, mode):
    """Return a validated PyMieSim mode identifier and orientation in degrees."""
    if not isinstance(mode, str) or not re.fullmatch(r"LP[0-9][1-9]|LP[1-9][1-9][ab]|(?:HG|LG)[0-9]{2}", mode):
        raise ValueError(f"Invalid spatial mode {mode!r}")
    return mode[:4], 90 / int(mode[2]) if mode.endswith("b") else 0


@dataclass(frozen=True, kw_only=True)
class SingleModeFiber(Aperture):
    """Collect power in one spatial mode over the specified aperture."""

    mode: str = "LP01"

    def __post_init__(self):
        super().__post_init__()
        mode_parameters(mode=self.mode)


@dataclass(frozen=True, kw_only=True)
class PhotonicLantern(Aperture):
    """Ideal mode sorter with distinct LP, HG or LG modes from one family."""

    modes: tuple[str, ...]

    def __post_init__(self):
        super().__post_init__()
        object.__setattr__(self, "modes", tuple(self.modes))
        identities = {mode_parameters(mode=mode) for mode in self.modes}
        if len(identities) != len(self.modes) or len({mode[:2] for mode in self.modes}) != 1:
            raise ValueError("Supply distinct modes from one family.")

    def channels(self, *, prefix, detector):
        """Return one independent channel per mode in input order."""
        from ..instrument import Channel

        ports = []
        for mode in self.modes:
            collection = SingleModeFiber(
                angle=self.angle,
                gamma_angle=self.gamma_angle,
                numerical_aperture=self.numerical_aperture,
                obscuration=self.obscuration,
                sampling=self.sampling,
                mode=mode,
            )
            ports.append(Channel(name=f"{prefix}.{mode}", collection=collection, detector=detector))
        return tuple(ports)

    def transfer(self, *, amplitudes, matrix, polarizer=None):
        """Apply a passive coherent port transfer to a batch of ideal fields.

        Parameters
        ----------
        amplitudes : quantity
            Complex array in sqrt(W), shape (events, input modes, 2).
        matrix : array_like
            Complex field coefficients of shape (outputs, input modes).
            The largest singular value must be at most one.
        polarizer : angle quantity, optional
            Ideal linear analyzer angle from horizontal. Preserve the two
            projected components in the original polarization basis.

        Returns
        -------
        quantity
            Complex output amplitudes in sqrt(W), shape (events, outputs, 2).
        """
        fields = np.asarray(amplitudes.m_as("W**0.5"))
        coefficients = np.asarray(matrix, dtype=complex)
        if fields.ndim != 3 or fields.shape[1:] != (len(self.modes), 2) or not np.isfinite(fields).all():
            raise ValueError("Provide two finite field components per mode and event.")
        if coefficients.ndim != 2 or coefficients.shape[1] != len(self.modes) or not len(coefficients) or not np.isfinite(coefficients).all():
            raise ValueError("Expected a finite transfer matrix with one column per mode.")
        if np.linalg.norm(coefficients, ord=2) > 1 + 1e-12:
            raise ValueError("A passive transfer cannot amplify power.")
        if polarizer is not None:
            angle = float(polarizer.m_as("rad"))
            if not isfinite(angle):
                raise ValueError("Expected a finite analyzer angle.")
            axis = np.array([np.cos(angle), np.sin(angle)])
            fields = fields @ np.outer(axis, axis)
        return (coefficients @ fields) * ureg.W**0.5
