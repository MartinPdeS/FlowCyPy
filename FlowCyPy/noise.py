"""Independent event samples and input-referred noise budgets in SI units."""

from dataclasses import dataclass
import numpy as np
from .units import ureg


@dataclass(frozen=True, kw_only=True)
class NoiseModel:
    """One-sided white noise over the specified equivalent bandwidth.

    Shot noise uses Poisson photon counts in 1/(2B) seconds. RIN is shared
    between channels within an event. Set temperature and shunt_resistance
    for Johnson current noise. Set adc_step for the uniform quantization
    approximation in statistical mode. The temporal ADC quantizes directly.
    """

    shot_noise: bool = True
    dark_current_noise: bool = True
    laser_rin: bool = True
    amplifier_noise: bool = True
    detector_noise: bool = True
    thermal_noise: bool = True
    quantization_noise: bool = True
    temperature: object = None
    shunt_resistance: object = None
    adc_step: object = None
    bandwidth: object = None

    def __post_init__(self):
        if (self.temperature is None) != (self.shunt_resistance is None):
            raise ValueError("Provide both temperature and shunt resistance.")
        for item, unit in ((self.temperature, "K"), (self.shunt_resistance, "ohm"), (self.adc_step, "V"), (self.bandwidth, "Hz")):
            if item is not None and not 0 < float(item.m_as(unit)) < np.inf:
                raise ValueError(f"Expected positive finite {unit}.")

    def measure(self, *, power, optics, electronics, seed=None, temporal=False):
        """Return ideal currents, measured currents and per-term RMS for a (rows, channels) watt matrix."""
        rng = np.random.default_rng(seed)
        watts = np.asarray(power.m_as("W"), dtype=float)
        if watts.ndim != 2 or watts.shape[1] != len(optics.detectors) or not np.isfinite(watts).all() or np.any(watts < 0):
            raise ValueError("Expected finite nonnegative optical powers by channel.")
        adc = electronics.digitizer
        amplifier = electronics.amplifier
        beam = optics.source
        gain = float(amplifier.gain.m_as("V/A"))
        nyquist = adc.sampling_rate.m_as("Hz") / 2
        bandwidth = float((self.bandwidth or adc.bandwidth or (nyquist * ureg.Hz if temporal else amplifier.bandwidth) or nyquist * ureg.Hz).m_as("Hz"))
        if bandwidth > nyquist or gain <= 0:
            raise ValueError("Expected positive gain and noise bandwidth at or below Nyquist.")
        response = np.array([item.responsivity.m_as("A/W") for item in optics.detectors])
        dark = np.array([item.dark_current.m_as("A") for item in optics.detectors])
        density = np.array([item.current_noise_density.m_as("A/Hz**0.5") for item in optics.detectors])
        thermal = 0.0
        if self.thermal_noise and self.temperature is not None:
            thermal = np.sqrt(4 * 1.380649e-23 * self.temperature.m_as("K") * bandwidth / self.shunt_resistance.m_as("ohm"))
        rin = 0.0
        if self.laser_rin and beam.include_rin_noise and beam.rin is not None:
            rin = np.sqrt(10 ** (beam.rin.m_as("dB_per_Hz") / 10) * bandwidth)
        photons = 2 * bandwidth * beam.photon_energy.m_as("J")
        ideal = watts * response
        noisy = watts * np.maximum(0, 1 + rin * rng.standard_normal((len(watts), 1)))
        shot = self.shot_noise and beam.include_shot_noise
        if shot:
            noisy = rng.poisson(noisy / photons) * photons
        amp_rms = 0.0
        if self.amplifier_noise and amplifier.bandwidth is not None:
            amp_rms = np.hypot(amplifier.voltage_noise_density.m_as("V/Hz**0.5") / gain, amplifier.current_noise_density.m_as("A/Hz**0.5")) * np.sqrt(amplifier.bandwidth.m_as("Hz"))
        step = self.adc_step.m_as("V") / gain if self.adc_step is not None and self.quantization_noise and not temporal else 0.0
        terms = dict(shot=np.sqrt(watts * photons) * response * shot, rin=ideal * rin, dark=np.sqrt(2 * 1.602176634e-19 * dark * bandwidth) * self.dark_current_noise, detector=density * np.sqrt(bandwidth) * self.detector_noise, thermal=thermal, amplifier=amp_rms, quantization=step / np.sqrt(12))
        current = noisy * response + dark
        for key in ("dark", "detector", "thermal", "amplifier"):
            if key != "amplifier" or not temporal:
                current += rng.standard_normal(watts.shape) * terms[key]
        if step:
            current += rng.uniform(-step / 2, step / 2, watts.shape)
        return NoiseReport(ideal=ideal, measured=current, terms={key: np.broadcast_to(value, watts.shape) for key, value in terms.items()}, channels=tuple(item.name for item in optics.detectors), bandwidth=bandwidth, gain=gain)


@dataclass(frozen=True, kw_only=True)
class NoiseReport:
    """Per-sample input-referred currents in amperes and equivalent noise bandwidth in Hz."""

    ideal: np.ndarray
    measured: np.ndarray
    terms: dict
    channels: tuple
    bandwidth: float
    gain: float

    def budget(self, *, output=False):
        """Return RMS per channel in amperes or equivalent volts before temporal filtering."""
        factor = self.gain * ureg.V if output else 1 * ureg.A
        return {key: np.sqrt(np.mean(value**2, axis=0)) * factor for key, value in self.terms.items()}

    def signal_to_noise_ratio(self):
        """Return dimensionless per-event SNR. Zero signal and noise gives NaN."""
        with np.errstate(divide="ignore", invalid="ignore"):
            return self.ideal / np.sqrt(sum(value**2 for value in self.terms.values()))

    def spectrum(self, *, sampling_rate):
        """Return a one-sided periodogram of the centered current residual in A²/Hz for ordered temporal samples."""
        samples = self.measured - self.ideal
        rate = sampling_rate.m_as("Hz")
        if len(samples) < 2 or rate <= 0:
            raise ValueError("Need at least two samples and positive sample rate.")
        density = abs(np.fft.rfft(samples - samples.mean(axis=0), axis=0)) ** 2 / (len(samples) * rate)
        density[1 : (-1 if len(samples) % 2 == 0 else None)] *= 2
        return np.fft.rfftfreq(len(samples), 1 / rate) * ureg.Hz, density * ureg.A**2 / ureg.Hz

    @property
    def plot(self):
        """Return noise contribution and spectrum figures."""
        return NoisePlots(report=self)


@dataclass(frozen=True, kw_only=True)
class NoisePlots:
    """Lazy Plotly projections of current noise."""

    report: NoiseReport

    def contributions(self):
        """Compare input-referred noise components by channel."""
        import plotly.graph_objects as go

        figure = go.Figure()
        for name, values in self.report.budget().items():
            figure.add_bar(name=name, x=self.report.channels, y=values.m_as("A"))
        return figure.update_layout(yaxis_title="RMS current (A)")

    def spectrum(self, *, sampling_rate):
        """Plot the one-sided temporal residual spectrum."""
        import plotly.graph_objects as go

        frequency, density = self.report.spectrum(sampling_rate=sampling_rate)
        figure = go.Figure()
        for index, name in enumerate(self.report.channels):
            figure.add_scatter(name=name, x=frequency.magnitude, y=density.magnitude[:, index], mode="lines")
        return figure.update_layout(xaxis_title="Frequency (Hz)", yaxis_title="Current PSD (A²/Hz)")
