"""Directional collection channels for the native scattering pipeline."""

from collections.abc import Iterable, Iterator
from FlowCyPy.opto_electronics.system import Detector
from FlowCyPy.units import ureg


class Photodiode(Detector):
    """Integrate power over a forward or side aperture.

    Parameters
    ----------
    name : str
        Unique acquisition channel name.
    direction : {"forward", "side"}
        Polar offset of 0 or 90 degrees with zero gamma offset.
    numerical_aperture : float
        Dimensionless outer aperture. Pass both aperture values as plain numbers.
    **settings
        Remaining Detector options including cache_numerical_aperture,
        sampling, responsivity and current noise.
    """

    def __init__(self, *, name: str, direction: str, numerical_aperture: float, **settings):
        if direction not in ("forward", "side"):
            raise ValueError("direction must be 'forward' or 'side'")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("A channel needs a nonempty name.")
        if "phi_angle" in settings or "gamma_angle" in settings:
            raise ValueError("Use Detector for custom angles.")
        super().__init__(
            name=name,
            numerical_aperture=numerical_aperture,
            phi_angle=(0 if direction == "forward" else 90) * ureg.degree,
            **settings,
        )
        if not 0 <= self.cache_numerical_aperture < self.numerical_aperture <= 1:
            raise ValueError("Air collection requires 0 <= cache NA < outer NA <= 1.")


class SingleModeFiber(Photodiode):
    """Measure power in one ideal spatial mode of scattered light.

    Parameters
    ----------
    mode : str
        PyMieSim LP, HG or LG identifier with two single-digit indices.
        LP radial indices start at one. LP11a and LP11b select orthogonal
        orientations. The same convention applies to higher azimuthal orders.
    **settings
        Photodiode arguments. Only scatter is supported.
    """

    def __init__(self, *, mode: str = "LP01", **settings):
        from FlowCyPy.optics import mode_parameters
        self._mode_number, rotation = mode_parameters(mode=mode)
        self._rotation = rotation * ureg.degree
        super().__init__(**settings)
        if list(self.signals) != ["scatter"]:
            raise ValueError("Mode collection supports scatter only.")
        if self.sampling < 2:
            raise ValueError("Mode collection needs at least two aperture samples.")

    @property
    def mode_number(self) -> str:
        """Return the four-character PyMieSim mode identifier."""
        return self._mode_number

    @property
    def rotation(self):
        """Return the mode orientation around the collection axis in degrees."""
        return self._rotation


class PhotonicLantern:
    """Group ideal mode-selective ports for use as detectors=[*lantern].

    Parameters
    ----------
    name : str
        Prefix for the channel names, e.g. side.LP01.
    modes : iterable of str
        Distinct modes from one family in output order.
    **settings
        Common SingleModeFiber settings including direction and aperture.

    Notes
    -----
    Each port is an independent overlap with the scattered field. This
    assumes ideal mode sorting and omits insertion loss and crosstalk.
    Finite or masked pupils need not preserve modal orthogonality.
    """

    def __init__(self, *, name: str, modes: Iterable[str], **settings):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("A lantern needs a nonempty name.")
        if isinstance(modes, str):
            raise ValueError("Supply a sequence of mode names.")
        self.ports = tuple(SingleModeFiber(name=f"{name}.{mode}", mode=mode, **settings) for mode in modes)
        if not self.ports or len({port.mode_number[:2] for port in self.ports}) != 1:
            raise ValueError("Choose one or more modes from one family.")
        identities = {(port.mode_number, port.rotation.m_as("degree")) for port in self.ports}
        if len(identities) != len(self.ports):
            raise ValueError("A lantern cannot duplicate a mode.")

    def __iter__(self) -> Iterator[SingleModeFiber]:
        """Yield detector channels in the requested mode order."""
        return iter(self.ports)
