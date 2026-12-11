"""Public population factories and independent sampling."""

import numpy as np
import pytest
from FlowCyPy.fluidics.populations import SpherePopulation
from FlowCyPy.samples import beads, cells, lipoproteins, vesicles
from FlowCyPy.units import ureg


@pytest.mark.parametrize(
    ("factory", "default_name"),
    [
        (vesicles.exosome, "Exosome"),
        (vesicles.microvesicle, "MicroVesicle"),
        (vesicles.apoptotic_bodies, "ApoptoticBodies"),
        (lipoproteins.hdl, "HDL"),
        (lipoproteins.ldl, "LDL"),
        (lipoproteins.vldl, "VLDL"),
        (cells.platelet, "Platelet"),
        (cells.cellular_debris, "CellularDebris"),
    ],
)
def test_preset_builds_independent_populations(factory, default_name):
    """Advancing one population's sampler leaves the other at its original seed."""
    concentration = 5 * ureg.particle / ureg.milliliter
    first = factory(name="first", concentration=concentration)
    second = factory(concentration=concentration)
    assert isinstance(first, SpherePopulation)
    assert first.name == "first" and second.name == default_name
    assert first.concentration == second.concentration == concentration
    first.seed(123)
    second.seed(123)
    expected = first.sample(16)
    first.sample(9)
    actual = second.sample(16)
    for column in expected:
        np.testing.assert_array_equal(
            actual[column].m_as(expected[column].units), expected[column].magnitude
        )


def test_microbeads_have_fixed_diameter_and_refractive_index():
    """Every sampled bead has the requested diameter and refractive index."""
    diameter = 0.3 * ureg.micrometer
    index = 1.59 * ureg.RIU
    sample = beads.microbeads(name="beads", diameter=diameter, refractive_index=index)
    properties = sample.sample(3)
    np.testing.assert_allclose(properties["Diameter"].m_as("nm"), [300] * 3)
    np.testing.assert_allclose(properties["RefractiveIndex"].m_as("RIU"), [1.59] * 3)


def test_exosome_cutoff_scales_effective_concentration_once():
    """The Rosin–Rammler survival probability at its scale is exp(-1)."""
    concentration = 5 * ureg.particle / ureg.milliliter
    population = vesicles.exosome(
        concentration=concentration,
        minimum_diameter=70 * ureg.nanometer,
        maximum_diameter=1000 * ureg.nanometer,
    )
    retained_fraction = (population.get_effective_concentration() / concentration).m_as("")
    assert retained_fraction == pytest.approx(np.exp(-1))
    diameters = population.sample(100)["Diameter"].m_as("nanometer")
    assert np.all((70 <= diameters) & (diameters <= 1000))


def test_rosetta_beads_preserve_the_six_size_mixture():
    """Each size has its own concentration, normal diameter spread and index."""
    concentration = 2e6 * ureg.particle / ureg.milliliter
    mixture = beads.rosetta_beads(concentration_per_size=concentration)
    for population, diameter_nm in zip(mixture, (70, 100, 125, 147, 203, 293), strict=True):
        assert population.name == f"{diameter_nm} nm"
        assert population.concentration == concentration
        population.seed(42)
        properties = population.sample(4096)
        sizes = properties["Diameter"].m_as("nm")
        assert sizes.mean() == pytest.approx(diameter_nm, rel=0.002)
        assert sizes.std() == pytest.approx(0.02 * diameter_nm, rel=0.05)
        np.testing.assert_allclose(properties["RefractiveIndex"].m_as("RIU"), 1.80)
