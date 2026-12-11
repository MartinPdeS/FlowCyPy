"""Reference bead populations and mixtures."""

from FlowCyPy.fluidics import distributions
from FlowCyPy.fluidics.populations import ExplicitModel, SpherePopulation
from FlowCyPy.units import ureg


def microbeads(
    *,
    diameter: ureg.Quantity,
    refractive_index,
    name: str,
    concentration: ureg.Quantity = 1 * ureg.particle / ureg.milliliter,
    medium_refractive_index=1.33,
    sampling_method=None,
    labels=(),
) -> SpherePopulation:
    """Build a population of identical spherical beads.

    Parameters
    ----------
    diameter : length quantity
        Bead diameter.
    refractive_index : float or refractive-index quantity
        Bead refractive index.
    name : str
        Population name used in simulation results.
    concentration : quantity, optional
        Particle count per unit volume.
    medium_refractive_index : float or distribution, optional
        Refractive index of the suspending medium.
    sampling_method : BaseSamplingMethod, optional
        Particle sampling strategy. Defaults to explicit event sampling.
    labels : sequence of Label, optional
        Fluorescent labels for explicit sampling.

    Returns
    -------
    SpherePopulation
        Population ready to add to a scatterer collection.
    """
    return SpherePopulation(
        name=name,
        diameter=diameter,
        refractive_index=refractive_index,
        concentration=concentration,
        medium_refractive_index=medium_refractive_index,
        sampling_method=ExplicitModel() if sampling_method is None else sampling_method,
        labels=labels,
    )


def rosetta_beads(
    *,
    concentration_per_size: ureg.Quantity = 1e6 * ureg.particle / ureg.milliliter,
) -> tuple[SpherePopulation, ...]:
    """Build the six scatter populations modeled in the Cytek Rosetta bead study.

    Parameters
    ----------
    concentration_per_size : quantity, optional
        Number concentration of each size, defaulting to one million beads/mL.

    Returns
    -------
    tuple of SpherePopulation
        Fresh populations with nominal diameters of 70, 100, 125, 147, 203,
        and 293 nm, in that order. Each uses a normal diameter distribution
        with 2% CV and refractive index 1.80 in a medium of index 1.33.
    """
    mixture = []
    for diameter_nm in (70, 100, 125, 147, 203, 293):
        diameter = diameter_nm * ureg.nanometer
        size = distributions.Normal(mean=diameter, standard_deviation=0.02 * diameter)
        population = SpherePopulation(
            name=f"{diameter_nm} nm",
            diameter=size,
            concentration=concentration_per_size,
            refractive_index=1.80,
            medium_refractive_index=1.33,
        )
        mixture.append(population)
    return tuple(mixture)
