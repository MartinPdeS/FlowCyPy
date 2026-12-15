Examples
========

Start with :doc:`a two-size bead mixture <gallery/tutorials/first_acquisition>`.
Each example includes a static figure and a downloadable Python script.
Examples using measured data link to the files they need.

.. grid:: 1 2 2 2
   :gutter: 3

   .. grid-item-card:: Tutorials
      :link: /gallery/tutorials/index
      :link-type: doc

      Follow a sample from preparation to an FCS file.

   .. grid-item-card:: Recipes
      :link: /gallery/recipes/index
      :link-type: doc

      Reuse a focused calculation in your own analysis.

   .. grid-item-card:: Studies
      :link: /gallery/studies/index
      :link-type: doc

      Explore how a measurement decision changes the result.

   .. grid-item-card:: Validation
      :link: /gallery/validation/index
      :link-type: doc

      Check the simulation against known limits.

.. contents:: Find a topic
   :local:
   :depth: 2

Tutorials
---------

Your first acquisition
~~~~~~~~~~~~~~~~~~~~~~

* **01**  :doc:`gallery/tutorials/first_acquisition`
* **02**  :doc:`gallery/tutorials/read_a_run`
* **03**  :doc:`gallery/tutorials/sample_volume`
* **04**  :doc:`gallery/tutorials/peak_height_distribution`
* **05**  :doc:`gallery/tutorials/repeat_acquisitions`

Define a sample
~~~~~~~~~~~~~~~

* **06**  :doc:`gallery/tutorials/size_spread`
* **07**  :doc:`gallery/tutorials/index_contrast`
* **08**  :doc:`gallery/tutorials/mixture_proportions`
* **09**  :doc:`gallery/tutorials/serial_dilution`
* **10**  :doc:`gallery/tutorials/coated_particles`

Build an instrument
~~~~~~~~~~~~~~~~~~~

* **11**  :doc:`gallery/tutorials/focused_flow`
* **12**  :doc:`gallery/tutorials/beam_position`
* **13**  :doc:`gallery/tutorials/build_a_reusable_scatter_system`
* **14**  :doc:`gallery/tutorials/assemble_a_flow_cytometer`
* **15**  :doc:`gallery/tutorials/transfer_a_sample`

From signals to analysis
~~~~~~~~~~~~~~~~~~~~~~~~

* **16**  :doc:`gallery/tutorials/trigger_from_blank`
* **17**  :doc:`gallery/tutorials/peak_features`
* **18**  :doc:`gallery/tutorials/detect_labeled_beads`
* **19**  :doc:`gallery/tutorials/first_gate`
* **20**  :doc:`gallery/studies/match_arrivals_and_export_peaks`

Recipes
-------

Samples and measurements
~~~~~~~~~~~~~~~~~~~~~~~~

* **01**  :doc:`gallery/recipes/stock_counts`
* **02**  :doc:`gallery/recipes/platelets_and_debris`
* **03**  :doc:`gallery/recipes/truncate_a_population`
* **04**  :doc:`gallery/recipes/independent_batches`
* **05**  :doc:`gallery/recipes/paired_detectors`

Digital processing
~~~~~~~~~~~~~~~~~~

* **06**  :doc:`gallery/recipes/replay_thresholds`
* **07**  :doc:`gallery/recipes/compare_peak_locators`
* **08**  :doc:`gallery/studies/choose_digitizer_voltage_range`
* **09**  :doc:`gallery/recipes/baseline_drift`
* **10**  :doc:`gallery/recipes/filter_bandwidth`

Fluorescence and controls
~~~~~~~~~~~~~~~~~~~~~~~~~

* **11**  :doc:`gallery/recipes/import_emission_spectrum`
* **12**  :doc:`gallery/recipes/label_density`
* **13**  :doc:`gallery/recipes/label_variability`
* **14**  :doc:`gallery/tutorials/define_custom_dye_spectra`
* **15**  :doc:`gallery/studies/measure_fluorescence_gate_loss`

Analysis, data and performance
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

* **16**  :doc:`gallery/recipes/timing_tolerance`
* **17**  :doc:`gallery/recipes/peak_rank_pairing`
* **18**  :doc:`gallery/recipes/inspect_fcs`
* **19**  :doc:`gallery/recipes/reuse_response_table`
* **20**  :doc:`gallery/recipes/save_parameter_sweep`

Studies
-------

Detection and counting
~~~~~~~~~~~~~~~~~~~~~~

* **01**  :doc:`gallery/studies/concentration_sweep`
* **02**  :doc:`gallery/studies/limit_of_detection`
* **03**  :doc:`gallery/studies/threshold_sensitivity`
* **04**  :doc:`gallery/studies/trigger_window_bias`
* **05**  :doc:`gallery/studies/rare_events`

Mixtures and selection bias
~~~~~~~~~~~~~~~~~~~~~~~~~~~

* **06**  :doc:`gallery/studies/vesicle_gate`
* **07**  :doc:`gallery/studies/compare_size_exclusion_cutoffs`
* **08**  :doc:`gallery/studies/brightness_or_concentration`
* **09**  :doc:`gallery/studies/size_selection`
* **10**  :doc:`gallery/studies/background_approximation`

Calibration and measured data
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

* **11**  :doc:`gallery/studies/reproduce_rosetta_mix_markers`
* **12**  :doc:`gallery/studies/compare_scatter_with_cytek_bead_data`
* **13**  :doc:`gallery/studies/bead_equivalent_size`
* **14**  :doc:`gallery/studies/membrane_response`
* **15**  :doc:`gallery/studies/fcs_comparison`

Instrument design
~~~~~~~~~~~~~~~~~

* **16**  :doc:`gallery/studies/collection_geometry`
* **17**  :doc:`gallery/studies/wavelength_comparison`
* **18**  :doc:`gallery/studies/compare_scatter_systems`
* **19**  :doc:`gallery/studies/illumination_range`
* **20**  :doc:`gallery/studies/flow_throughput`

Fluorescence and classification
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

* **21**  :doc:`gallery/studies/label_detection`
* **22**  :doc:`gallery/studies/filter_selection`
* **23**  :doc:`gallery/tutorials/excite_one_bead_with_two_lasers`
* **24**  :doc:`gallery/tutorials/cluster_particles_by_scatter`
* **25**  :doc:`gallery/studies/false_dual_positives`

Validation
----------

Optical and numerical checks
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

* **01**  :doc:`gallery/validation/unit_invariance`
* **02**  :doc:`gallery/validation/conditional_distribution`
* **03**  :doc:`gallery/validation/homogeneous_limit`
* **04**  :doc:`gallery/validation/linear_power`
* **05**  :doc:`gallery/validation/interpolation_error`

Acquisition and analysis checks
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

* **06**  :doc:`gallery/validation/background_variance`
* **07**  :doc:`gallery/validation/j_estimator`
* **08**  :doc:`gallery/validation/k_estimator`
* **09**  :doc:`gallery/validation/assignment_oracle`
* **10**  :doc:`gallery/validation/adc_convergence`

More worked examples
--------------------

* :doc:`gallery/studies/compare_analog_filters`
* :doc:`gallery/studies/compare_laser_intensity_noise`
* :doc:`gallery/studies/map_particle_velocities_in_the_flow_cell`
* :doc:`gallery/studies/measure_blank_trigger_rate`
* :doc:`gallery/tutorials/acquire_scatter_on_facs_canto`
* :doc:`gallery/tutorials/select_a_laser_on_sony_id7000`
* :doc:`gallery/tutorials/simulate_ev_lipoprotein_mixture`

.. toctree::
   :hidden:
   :maxdepth: 2

   /gallery/tutorials/index
   /gallery/recipes/index
   /gallery/studies/index
   /gallery/validation/index
