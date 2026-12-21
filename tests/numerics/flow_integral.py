"""Regression checks for centered sample flow in rectangular channels."""

import numpy as np
import pytest
from FlowCyPy.fluidics import FlowCell
from TypedUnit import ureg


@pytest.mark.parametrize(
    "width_um,height_um,sample_rate,sheath_rate",
    [
        (250, 250, 60, 30000),
        (120, 60, 1, 100000),
        (70, 180, 90, 10),
        (150, 100, 100, 0),
    ],
)
def test_integrated_flow(*, width_um, height_um, sample_rate, sheath_rate):
    """Check flux in m³/s against quadrature of the original velocity series."""
    channel = FlowCell(
        width=width_um * ureg.um,
        height=height_um * ureg.um,
        sample_volume_flow=sample_rate * ureg.uL / ureg.minute,
        sheath_volume_flow=sheath_rate * ureg.uL / ureg.minute,
        viscosity=1e-3 * ureg.pascal * ureg.second,
        N_terms=25,
        n_int=2,
    )
    width = width_um * 1e-6
    height = height_um * 1e-6
    nodes, weights = np.polynomial.legendre.leggauss(96)
    harmonics = np.arange(1, 50, 2)[:, None]
    wavenumber = harmonics * np.pi / height
    flows = []
    for span_y, span_z in [
        (width, height),
        (channel.sample.width.m_as("m"), channel.sample.height.m_as("m")),
    ]:
        y = nodes * span_y / 2
        z = nodes * span_z / 2
        lateral = 1 - np.cosh(wavenumber * y) / np.cosh(wavenumber * width / 2)
        vertical = np.sin(wavenumber * (z + height / 2))
        velocity = (lateral / harmonics**3).T @ vertical
        flows.append((weights @ velocity @ weights) * span_y * span_z * height**2 / (np.pi**3 * 1e-3))

    total_rate = (sample_rate + sheath_rate) * 1e-9 / 60
    assert channel._cpp_compute_channel_flow(-1.0) == pytest.approx(flows[0], rel=1e-11, abs=0)
    # Allow for the relative 1e-10 stopping tolerance in the core bisection.
    assert flows[1] / flows[0] * total_rate == pytest.approx(sample_rate * 1e-9 / 60, rel=2e-10, abs=0)
    assert 0 < channel.sample.average_flow_speed <= channel.sample.max_flow_speed


@pytest.mark.parametrize("sample_rate", [0, 60])
def test_grid_independence(*, sample_rate):
    """Check that the legacy grid setting leaves the focused core unchanged."""
    samples = [
        FlowCell(
            width=250 * ureg.um,
            height=250 * ureg.um,
            sample_volume_flow=sample_rate * ureg.uL / ureg.minute,
            sheath_volume_flow=30 * ureg.mL / ureg.minute,
            n_int=points,
        ).sample
        for points in (2, 20, 200)
    ]
    for sample in samples:
        assert sample.width == samples[0].width
        assert sample.average_flow_speed == samples[0].average_flow_speed
        if sample_rate == 0:
            assert sample.width.m_as("m") == 0
            assert sample.average_flow_speed.m_as("m/s") == 0


def test_wide_channel():
    """Large hyperbolic arguments should still give a finite velocity."""
    channel = FlowCell(
        width=1200 * ureg.um,
        height=60 * ureg.um,
        sample_volume_flow=1 * ureg.uL / ureg.minute,
        sheath_volume_flow=100 * ureg.uL / ureg.minute,
    )
    assert np.isfinite(channel.sample.max_flow_speed.m_as("m/s"))
    assert 0 < channel.sample.average_flow_speed < channel.sample.max_flow_speed


def test_velocity_convergence_parallel_plate_limit():
    """Compare a wide channel center slice with plane Poiseuille flow."""
    height = 60e-6
    offsets = height * np.array([0, 0.13, -0.29, 0.42, 0.5])
    pressure_gradient = -1000.0
    viscosity = 0.001
    reference = -pressure_gradient * ((height / 2) ** 2 - offsets**2) / (2 * viscosity)
    errors = []
    for terms in (4, 16, 64):
        cell = FlowCell(
            width=1200 * ureg.um,
            height=60 * ureg.um,
            sample_volume_flow=1 * ureg.uL / ureg.minute,
            sheath_volume_flow=100 * ureg.uL / ureg.minute,
            viscosity=viscosity * ureg.pascal * ureg.second,
            N_terms=terms,
        )
        velocity = np.array([cell._cpp_get_velocity(0.0, z, pressure_gradient) for z in offsets])
        errors.append(np.max(np.abs(velocity - reference)) / reference[0])
    # At width/height 20 the first lateral correction is below 5e-14.
    assert errors[0] > errors[1] > errors[2]
    assert errors[2] < 2e-6
