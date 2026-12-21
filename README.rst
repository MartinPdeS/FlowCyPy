FlowCyPy
========

.. image:: https://raw.githubusercontent.com/MartinPdeS/FlowCyPy/HEAD/docs/images/logo-light.svg#gh-light-mode-only
   :alt: FlowCyPy logo
   :width: 100%

.. image:: https://raw.githubusercontent.com/MartinPdeS/FlowCyPy/HEAD/docs/images/logo-dark.svg#gh-dark-mode-only
   :alt: FlowCyPy logo
   :width: 100%

|mps-pypi| |mps-downloads| |mps-pypi-release|

|mps-conda| |mps-conda-downloads| |mps-conda-release|

**FlowCyPy simulates flow cytometry in Python.** Define a particle mixture,
choose an instrument and follow each particle from the laser beam to the
recorded detector peaks. Use the known particle identities to check which
events the instrument missed and which populations it can distinguish.

`Usage guide <https://github.com/MartinPdeS/FlowCyPy/blob/HEAD/USAGE.rst>`__ ·
`Example gallery <https://martinpdes.github.io/FlowCyPy/examples.html>`__ ·
`Open in Colab <https://colab.research.google.com/github/MartinPdeS/FlowCyPy/blob/master/notebook.ipynb>`__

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

Can scatter distinguish two bead sizes?
---------------------------------------

Mix equal concentrations of 90 nm and 110 nm beads with the same refractive
index. Run the FACSCanto preset for 100 ms, then match the recorded peaks
to simulated arrivals. The colors reveal the bead identities.

.. code-block:: python

   import FlowCyPy as fcp
   from FlowCyPy.samples.beads import microbeads
   from FlowCyPy.units import ureg

   concentration = 1e7 * ureg.particle / ureg.mL

   small = fcp.distributions.Normal(mean=90 * ureg.nm, standard_deviation=4 * ureg.nm)
   large = fcp.distributions.Normal(mean=110 * ureg.nm, standard_deviation=5 * ureg.nm)

   beads_90 = microbeads(name="90 nm", diameter=small, refractive_index=1.39, concentration=concentration)
   beads_110 = microbeads(name="110 nm", diameter=large, refractive_index=1.39, concentration=concentration)

   sample = fcp.Sample(populations=[beads_90, beads_110])

   instrument = fcp.systems.FACSCanto(
       optical_power=200 * ureg.mW,
       background_power=0.1 * ureg.nW,
       threshold=0.4 * ureg.nV,  # Trigger on forward scatter.
   )

   experiment = fcp.Experiment(sample=sample, cytometer=instrument)

   result = experiment.run(duration=100 * ureg.ms, seed=42)

   truth = result.ground_truth(detector="forward", tolerance=0.5 * ureg.us)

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

   Each point pairs the forward and side peak heights from one trigger
   window. The top histogram shows less overlap than the histogram on
   the right, so forward scatter separates these beads more clearly.
   Gray points lack a unique match within 0.5 µs.

`View the example source <https://github.com/MartinPdeS/FlowCyPy/blob/HEAD/docs/readme_figures/workflow.py>`__.

Documentation
-------------

* **Start with a measurement.** `Run your first acquisition <https://github.com/MartinPdeS/FlowCyPy/blob/HEAD/docs/examples/tutorials/first_acquisition.py>`__
  and compare the scatter plot before and after matching particle identities.
* **Design an instrument.** `Build a four-channel detector <https://github.com/MartinPdeS/FlowCyPy/blob/HEAD/docs/examples/tutorials/compare_detector_noise.py>`__
  and compare ideal optical power with noisy voltage readings.
* **Evaluate a classifier.** `Compare detector combinations <https://github.com/MartinPdeS/FlowCyPy/blob/HEAD/docs/examples/studies/select_detector_channels.py>`__
  and measure precision on an independent acquisition.

See the `full documentation <https://martinpdes.github.io/FlowCyPy/>`__ for
API details. For FCS file import and export, install ``FlowCyPy[fcs]``.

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
