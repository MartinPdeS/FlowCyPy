"""Small, deterministic numerical checks for installed simulation kernels."""

from dataclasses import dataclass
import json
from pathlib import Path
import numpy as np
from .units import ureg
from .fluidics import FlowCell
from .fields import interfere
from .classification import ClassificationProblem
from .opto_electronics import source


@dataclass(frozen=True, kw_only=True)
class ValidationReport:
    """Observed and expected values, relative tolerances and installed versions."""

    checks: dict
    versions: dict

    @property
    def passed(self):
        """Return whether every relative error met its tolerance."""
        return all(item["passed"] for item in self.checks.values())

    def save(self, path):
        """Write a JSON report for comparisons across installations."""
        Path(path).write_text(json.dumps(dict(passed=self.passed, versions=self.versions, checks=self.checks), indent=2, allow_nan=False), encoding="utf-8")

    def plot(self):
        """Show relative errors as fractions of the allowed tolerance."""
        import plotly.graph_objects as go

        chart = go.Figure(go.Bar(x=list(self.checks), y=[item["relative_error"] / item["tolerance"] for item in self.checks.values()]))
        chart.add_hline(y=1)
        return chart.update_yaxes(title="Error / tolerance")


def validate_numerics():
    """Run synthetic reference checks. This does not certify a physical instrument."""
    from .archive import versions

    cell = FlowCell(width=250 * ureg.um, height=250 * ureg.um, sample_volume_flow=60 * ureg.uL / ureg.minute, sheath_volume_flow=30 * ureg.mL / ureg.minute, viscosity=1e-3 * ureg.pascal * ureg.second, N_terms=25)
    flux = (cell.sample.width * cell.sample.height * cell.sample.average_flow_speed).m_as("uL/min")
    beam = source.Gaussian(wavelength=488 * ureg.nm, optical_power=20 * ureg.mW, waist_y=20 * ureg.um, waist_z=5 * ureg.um, polarization=0 * ureg.degree, include_shot_noise=True, include_rin_noise=False)
    count = 50000
    power = beam.add_shot_noise_to_signal(np.ones(count) * ureg.nW, np.arange(count) * 100 * ureg.ns, seed=42)
    field = np.array([1j, 1]) * ureg.W**0.5
    difference = interfere(signal=field, reference=field, phase=60 * ureg.degree)
    problem = ClassificationProblem(positive_population="target", negative_population="background", abundance={"target": 1, "background": 100})
    scores = problem.from_scores(labels=["target"] * 2 + ["background"] * 100, scores=[1, 1, 1] + [0] * 99)
    checks = {}
    for name, value, expected, tolerance in (
        ("Sample flux (µL/min)", flux, 60, 1e-6),
        ("Photon variance (W²)", power.m_as("W").var(), 1e-9 * beam.photon_energy.m_as("J") / 1e-7, 0.04),
        ("Balanced power (W)", difference.m_as("W"), 2, 1e-12),
        ("Projected precision", scores.metrics(threshold=1)["precision"], 0.5, 1e-12),
    ):
        error = abs(float(value) / expected - 1)
        checks[name] = dict(observed=float(value), expected=float(expected), relative_error=error, tolerance=tolerance, passed=error <= tolerance)
    return ValidationReport(checks=checks, versions=versions())
