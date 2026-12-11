FlowCyPy
========

.. image:: https://raw.githubusercontent.com/MartinPdeS/FlowCyPy/HEAD/docs/source/_static/logo.png
   :alt: FlowCyPy logo
   :width: 100%

A package for light scattering computation.

|mps-pypi| |mps-downloads| |mps-pypi-release|

|mps-conda| |mps-conda-downloads| |mps-conda-release|

Follow a particle population from the flow cell through illumination, optical
scattering, analog electronics, and digitization. Inspect the detector waveform
and extract peak heights from triggered segments.

See the `usage guide <https://github.com/MartinPdeS/FlowCyPy/blob/HEAD/USAGE.rst>`__ for further examples and implementation details.
Open the `project notebook in Colab <https://colab.research.google.com/github/MartinPdeS/FlowCyPy/blob/master/notebook.ipynb>`__.

|mps-docs| |mps-python|

Installation
------------

Requires Python ``>=3.11``.

**PyPI**

.. code-block:: bash

   python -m pip install FlowCyPy

**Conda · martinpdes channel**

.. code-block:: bash

   conda install -c martinpdes flowcypy

Simulate a two-size bead mixture
--------------------------------

Simulate 350 nm and 400 nm beads on the 488 nm FACSCanto preset. Plot the
forward-scatter waveform and extract paired forward- and side-scatter peak
heights from the same 400 µs acquisition. The example disables shot noise
and laser intensity noise to make individual pulses easier to see.

.. code-block:: python

   # %%
   import matplotlib.pyplot as plt
   from FlowCyPy.fluidics import distributions, populations
   from FlowCyPy.systems.bd import facs_canto
   from FlowCyPy.units import ureg

   instrument = facs_canto(
       optical_power=200 * ureg.milliwatt,
       threshold=35 * ureg.microvolt,
       include_shot_noise=False,
       include_rin_noise=False,
   )
   bead_index = distributions.Delta(value=1.59)
   for diameter_nm in (350, 400):
       diameter = distributions.Delta(value=diameter_nm * ureg.nanometer)
       beads = populations.SpherePopulation(
           name=f"{diameter_nm} nm beads",
           concentration=5e7 * ureg.particle / ureg.milliliter,
           diameter=diameter,
           refractive_index=bead_index,
           medium_refractive_index=1.33,
       )
       instrument.fluidics.scatterer_collection.add_population(beads)

   record = instrument.run(run_time=400 * ureg.microsecond, random_state=42)

   # %%
   waveform = record.signal.analog
   time_us = waveform["Time"].m_as("microsecond")
   forward_mv = waveform["forward"].m_as("millivolt")
   peaks = record.peaks.get_flattened_dataframe()

   figure, (trace_axis, scatter_axis) = plt.subplots(
       1, 2, figsize=(10.5, 3.8), width_ratios=(1.35, 1), layout="constrained"
   )
   trace_axis.plot(time_us, forward_mv, color="#263b59", linewidth=1.4)
   trace_axis.set(
       title="Forward-scatter waveform", xlabel="Time (µs)", ylabel="Voltage (mV)",
       xlim=(0, 100),
   )
   for events, color, marker in zip(
       record.event_collection.to_dataframes(), ("#087f8c", "#b44c29"), ("o", "D"), strict=True
   ):
       arrival_times_us = events["Time"].m_as("microsecond")
       trace_axis.scatter(
           arrival_times_us, [0.94] * len(events), label=events.attrs["Name"],
           transform=trace_axis.get_xaxis_transform(), color=color, marker=marker, s=22,
       )
   trace_axis.legend(loc="lower right", frameon=False, ncols=2, fontsize=9)

   scatter_axis.scatter(
       peaks["forward-H"], peaks["side-H"],
       color="#087f8c", edgecolors="white", linewidths=0.6, s=53, alpha=0.82,
   )
   scatter_axis.set(
       title=f"Paired peaks · {len(peaks)} trigger windows",
       xlabel="Forward-scatter peak (ADC counts)", ylabel="Side-scatter peak (ADC counts)",
   )
   for axis in (trace_axis, scatter_axis):
       axis.grid(alpha=0.22)
       axis.set_axisbelow(True)

   figure.suptitle("From bead arrivals to scatter peaks", fontsize=17, fontweight="semibold")
   plt.show()

.. figure:: https://raw.githubusercontent.com/MartinPdeS/FlowCyPy/HEAD/docs/images/readme_bead_mixture.png

   Left, the first 100 µs of the forward-scatter waveform, with markers at
   the simulated bead arrival times. Right, the paired peak heights from
   the full acquisition. Each point represents a trigger window, which can
   contain more than one bead arrival.

`View the example source <https://github.com/MartinPdeS/FlowCyPy/blob/HEAD/docs/examples/tutorials/simulate_bead_mixture.py>`__.

Documentation
-------------

Use the `FlowCyPy documentation <https://martinpdes.github.io/FlowCyPy/>`__ to work through
examples and look up the inputs and return values of individual functions.

Citation
--------

|mps-zenodo|

To cite FlowCyPy, use DOI `10.5281/zenodo.19097313 <https://doi.org/10.5281/zenodo.19097313>`__.
Download the BibTeX citation from the linked Zenodo record.

Contributing
------------

|mps-ci| |mps-coverage|

For an editable source installation:

.. code-block:: bash

   git clone https://github.com/MartinPdeS/FlowCyPy.git
   cd FlowCyPy
   python -m pip install -e .

For development setup, tests, and pull requests, see the `contributing guide <https://github.com/MartinPdeS/FlowCyPy/blob/HEAD/CONTRIBUTING.md>`__.

Contact
-------

For questions, contact `Martin Poinsinet de Sivry-Houle <mailto:martin.poinsinet.de.sivry@gmail.com?subject=FlowCyPy>`__.

License
-------

Read the `FlowCyPy license <https://github.com/MartinPdeS/FlowCyPy/blob/HEAD/LICENSE>`__.

.. |mps-python| image:: https://img.shields.io/pypi/pyversions/flowcypy.svg?style=flat&labelColor=282D35&logoColor=white&label=Python&logo=python&color=505E70
   :height: 22px
   :alt: Supported Python versions
   :target: https://pypi.org/project/flowcypy/

.. |mps-pypi| image:: https://img.shields.io/pypi/v/flowcypy.svg?style=flat&labelColor=282D35&logoColor=white&label=PyPI&logo=pypi&color=23679C
   :width: 110px
   :height: 22px
   :alt: PyPI version
   :target: https://pypi.org/project/flowcypy/

.. |mps-downloads| image:: https://img.shields.io/badge/dynamic/xml?url=https%3A%2F%2Fpepy.tech%2Fbadge%2Fflowcypy&query=%28%2F%2F%2A%5Blocal-name%28%29%3D%27text%27%5D%29%5Blast%28%29%5D%2Ftext%28%29&style=flat&labelColor=282D35&logoColor=white&label=Total+downloads&logo=simpleanalytics&color=23679C
   :width: 165px
   :height: 22px
   :alt: Total PyPI downloads
   :target: https://pepy.tech/projects/flowcypy

.. |mps-pypi-release| image:: https://img.shields.io/badge/dynamic/xml?url=https%3A%2F%2Fpypi.org%2Frss%2Fproject%2Fflowcypy%2Freleases.xml&query=substring%28%2Frss%2Fchannel%2Fitem%5B1%5D%2FpubDate%2C+6%2C+11%29&style=flat&labelColor=282D35&logoColor=white&label=Released&logo=pypi&color=23679C
   :width: 167px
   :height: 22px
   :alt: Latest PyPI release date
   :target: https://pypi.org/project/flowcypy/#history

.. |mps-docs| image:: https://img.shields.io/github/actions/workflow/status/MartinPdeS/FlowCyPy/deploy_documentation.yml?style=flat&labelColor=282D35&logoColor=white&label=Docs&logo=readthedocs
   :height: 22px
   :alt: Documentation
   :target: https://martinpdes.github.io/FlowCyPy/

.. |mps-ci| image:: https://img.shields.io/github/actions/workflow/status/MartinPdeS/FlowCyPy/tests.yml?style=flat&labelColor=282D35&logoColor=white&label=Tests&logo=githubactions
   :height: 22px
   :alt: Tests
   :target: https://github.com/MartinPdeS/FlowCyPy/actions/workflows/tests.yml

.. |mps-coverage| image:: https://img.shields.io/badge/dynamic/xml?url=https%3A%2F%2Fraw.githubusercontent.com%2FMartinPdeS%2FFlowCyPy%2Fpython-coverage-comment-action-data%2Fbadge.svg&query=%28%2F%2F%2A%5Blocal-name%28%29%3D%27text%27%5D%29%5Blast%28%29%5D%2Ftext%28%29&style=flat&labelColor=282D35&logoColor=white&label=Coverage&logo=codecov&color=505E70
   :height: 22px
   :alt: Test coverage
   :target: https://htmlpreview.github.io/?https://github.com/MartinPdeS/FlowCyPy/blob/python-coverage-comment-action-data/htmlcov/index.html

.. |mps-conda| image:: https://img.shields.io/conda/vn/martinpdes/flowcypy?style=flat&labelColor=282D35&logoColor=white&label=Conda&logo=anaconda&color=286A50
   :width: 110px
   :height: 22px
   :alt: Conda version
   :target: https://anaconda.org/martinpdes/flowcypy

.. |mps-conda-downloads| image:: https://img.shields.io/conda/dn/martinpdes/flowcypy?style=flat&labelColor=282D35&logoColor=white&label=Total+downloads&logo=simpleanalytics&color=286A50
   :width: 165px
   :height: 22px
   :alt: Total Conda downloads
   :target: https://anaconda.org/martinpdes/flowcypy

.. |mps-conda-release| image:: https://img.shields.io/badge/dynamic/xml?url=https%3A%2F%2Fanaconda.org%2Fmartinpdes%2Fflowcypy%2Fbadges%2Flatest_release_date.svg&query=%28%2F%2F%2A%5Blocal-name%28%29%3D%27text%27%5D%29%5Blast%28%29%5D%2Ftext%28%29&style=flat&labelColor=282D35&logoColor=white&label=Released&logo=anaconda&color=286A50
   :width: 167px
   :height: 22px
   :alt: Latest Conda release date
   :target: https://anaconda.org/martinpdes/flowcypy

.. |mps-zenodo| image:: https://img.shields.io/badge/DOI-10.5281%2Fzenodo.19097313-282D35?style=flat&labelColor=282D35&logoColor=white&label=DOI&logo=zenodo&color=505E70
   :height: 22px
   :alt: Cite FlowCyPy on Zenodo
   :target: https://doi.org/10.5281/zenodo.19097313
