FlowCyPy
========

.. image:: https://raw.githubusercontent.com/MartinPdeS/FlowCyPy/HEAD/docs/images/logo-light.svg#gh-light-mode-only
   :alt: FlowCyPy logo
   :width: 100%

.. image:: https://raw.githubusercontent.com/MartinPdeS/FlowCyPy/HEAD/docs/images/logo-dark.svg#gh-dark-mode-only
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

Can you distinguish two bead sizes by scatter alone?
----------------------------------------------------

Mix equal concentrations of 90 nm and 110 nm beads. Give each population
a spread of diameters and run the FACSCanto preset for 100 ms with shot
noise and laser intensity noise enabled. Match the detected peaks to
simulated arrivals to see where the populations overlap.

.. code-block:: python

   from FlowCyPy.fluidics.distributions import Normal
   from FlowCyPy.samples.beads import microbeads
   from FlowCyPy.systems.bd import facs_canto
   from FlowCyPy.units import ureg

   instrument = facs_canto(
       optical_power=200 * ureg.mW,
       background_power=0.1 * ureg.nW,
       threshold=0.4 * ureg.nV,
       include_shot_noise=True,
       include_rin_noise=True,
   )
   density = 1e7 * ureg.particle / ureg.mL
   small = Normal(mean=90 * ureg.nm, standard_deviation=4 * ureg.nm)
   large = Normal(mean=110 * ureg.nm, standard_deviation=5 * ureg.nm)
   beads_90 = microbeads(name="90 nm", diameter=small, refractive_index=1.39, concentration=density)
   beads_110 = microbeads(name="110 nm", diameter=large, refractive_index=1.39, concentration=density)
   instrument.fluidics.scatterer_collection.add_population(beads_90, beads_110)

   record = instrument.run(run_time=100 * ureg.ms, random_state=42)
   truth = record.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
   figure = truth.plot_peaks(
       x="forward",
       y="side",
       title="Can we distinguish 90 nm and 110 nm beads?",
       scatter_size=6,
       scatter_alpha=0.6,
       figure_size=(9, 5.5),
   )
   figure.show()

.. figure:: https://raw.githubusercontent.com/MartinPdeS/FlowCyPy/HEAD/docs/images/readme_bead_heights.png

   Each dot pairs the forward and side peak heights from one trigger window.
   The two populations overlap near 4,000 forward ADC counts. The histograms
   show why forward scatter separates these beads more clearly than side
   scatter. Gray points lack a unique single-arrival match within 0.5 µs.

`View the example source <https://github.com/MartinPdeS/FlowCyPy/blob/HEAD/docs/readme_figures/workflow.py>`__.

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
