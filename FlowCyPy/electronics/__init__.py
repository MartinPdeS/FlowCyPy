"""Photodetection and common readout settings."""

from dataclasses import dataclass
from ..units import ureg
from .amplifier import Amplifier
from .digitizer import Digitizer
from . import circuits

__all__ = ["Photodiode", "Amplifier", "Digitizer", "circuits"]


@dataclass(frozen=True, kw_only=True)
class Photodiode:
    """Photocurrent parameters independent of the collection geometry.

    Parameters
    ----------
    responsivity : quantity
        Current per unit received power in A/W.
    dark_current : quantity
        Mean dark current in amperes.
    current_noise_density : quantity, optional
        Input current noise in A/sqrt(Hz).
    bandwidth : quantity, optional
        Detector bandwidth in Hz.
    """

    responsivity: object = 1 * ureg.ampere / ureg.watt
    dark_current: object = 0 * ureg.ampere
    current_noise_density: object = None
    bandwidth: object = None
