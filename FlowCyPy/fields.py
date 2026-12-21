"""Complex angular overlap for spherical scatterers, following PyMieSim's mesh basis."""

import numpy as np
from .units import ureg


def modal_field(*, block, source, detector):
    """Return complex horizontal and vertical amplitudes, shape (events, 2), in sqrt(W).

    The reference is a one-meter far-field sphere with zero input phase at
    each particle. No propagation phase between the particle and a receiver
    is inferred. This deliberately uses the same scalar weighting as PyMieSim.
    """
    from PyMieSim.single import Simulation
    from PyMieSim.single.detector import CoherentMode
    from PyMieSim.single.source import PlaneWave
    from PyMieSim.single.scatterer import Sphere

    if block.scatterer_type != "SpherePopulation":
        raise ValueError("Complex overlaps currently require homogeneous spheres.")
    collector = CoherentMode(
        mode_number=detector.mode_number, rotation=detector.rotation, phi_offset=detector.phi_angle, gamma_offset=detector.gamma_angle, numerical_aperture=detector.numerical_aperture, cache_numerical_aperture=detector.cache_numerical_aperture, sampling=detector.sampling, medium=1.0
    )
    wave = PlaneWave(wavelength=source.wavelength, polarization=source.polarization, amplitude=1 * ureg.V / ureg.m)
    amplitudes = np.empty((len(block), 2), complex)
    for i, (diameter, index, medium) in enumerate(zip(block["Diameter"], block["RefractiveIndex"].m_as("RIU"), block["MediumRefractiveIndex"].m_as("RIU"), strict=True)):
        particle = Sphere(diameter=diameter, material=index, medium=medium)
        simulation = Simulation(scatterer=particle, source=wave, detector=collector)
        collector.get_coupling(scatterer=particle, source=wave)
        mesh = collector.mesh
        elevation, azimuth = simulation.get_farfields(phi=mesh.spherical.phi, theta=mesh.spherical.theta, distance=1 * ureg.m)
        scale = np.sqrt(medium * mesh.d_omega.m_as("sr") / (2 * 376.730313)) * block["IncidentField"][i].m_as("V/m")
        for j, axis in enumerate(("horizontal", "vertical")):
            projection = azimuth.m_as("V/m") * getattr(mesh, axis + "_to_perpendicular") - elevation.m_as("V/m") * getattr(mesh, axis + "_to_parallel")
            amplitudes[i, j] = scale * (projection @ collector.scalar_field)
    return amplitudes * ureg.watt**0.5


def interfere(*, signal, reference, phase):
    """Balanced difference power for matched complex amplitudes with trailing polarization axis.

    Inputs are in sqrt(W). Phase is an angular quantity, positive for a
    phase advance of the reference. Output is the difference of the two
    ideal 50:50 combiner powers in W.
    """
    left = signal.m_as("W**0.5")
    right = reference.m_as("W**0.5")
    if np.shape(left)[-1:] != (2,) or np.shape(right)[-1:] != (2,):
        raise ValueError("Expected two polarization components.")
    return 2 * np.real(np.sum(left * np.conj(right), axis=-1) * np.exp(-1j * phase.m_as("rad"))) * ureg.W
