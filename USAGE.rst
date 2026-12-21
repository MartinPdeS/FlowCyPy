FlowCyPy usage guide
====================

Moving from 1.x to 2.0
----------------------

* Replace ``FlowCyPy.classifier`` and dataframe-based clustering with
  ``FlowCyPy.classification.KMeans`` or ``DBSCAN``. Pass the numeric feature
  matrix to ``fit_predict(features=...)`` and keep the returned labels in row order.
* In the array workflow, ``result.peaks.keys`` is a two-column integer array.
  Use ``result.peaks.to_dataframe().index`` when you need a MultiIndex.
  For per-detector statistics, select ``result.peaks["FSC"].height``
  (substitute your channel name) and use NumPy reductions such as
  ``np.nanmean`` or ``np.nanstd``.
* ``result.ground_truth(...)`` returns matched arrays for supported scatter
  runs. Use ``truth.tables`` for indexed analyses and ``result.tables`` for
  RunRecord operations. Install ``FlowCyPy[tables]`` for table workflows
  or ``FlowCyPy[fcs]`` for FCS files.

Run an experiment
-----------------

A Sample holds the populations. An Experiment combines that sample with
an instrument for one or more acquisitions. This example uses illustrative
sphere distributions at equal concentrations. The EV convenience preset
uses the existing exosome distribution. Set concentrations explicitly
because the generic population defaults can produce zero events in a short run.

.. code-block:: python

    import FlowCyPy as fcp
    from FlowCyPy.units import ureg

    concentration = 1e8 * ureg.particle / ureg.mL
    ev = fcp.samples.EV(concentration=concentration)
    vldl = fcp.samples.VLDL(concentration=concentration)
    sample = fcp.Sample(populations=[ev, vldl])
    cytometer = fcp.systems.FACSCanto()
    experiment = fcp.Experiment(cytometer=cytometer, sample=sample)
    result = experiment.run(duration=200 * ureg.us, seed=42)
    print(result.record.number_of_scatterers)
    figure = result.plot.analog()

The sample supplied to the experiment replaces the instrument's population
selection for that run only. Existing native populations keep their samplers.
Dilution changes those populations in place. Sample preview plots reseed
their samplers. Use explicit seeds to replay acquisitions. Avoid concurrent
runs that share mutable samplers.

Configure a four-channel instrument
-----------------------------------

The following sections continue from the preceding example. Use a plain
number for numerical aperture. Aperture integrates a cone in air. Its
obscuration is the numerical aperture of the central stop. The electrical
Photodiode has no collection geometry. Each output of the ideal lantern
has the same detector specification and its own signal column.

.. code-block:: python

    cell = fcp.fluidics.CellGeometry(width=250 * ureg.um, height=250 * ureg.um)
    flow = fcp.fluidics.FlowSettings(
        flow_cell=cell,
        sample_flow=60 * ureg.uL / ureg.minute,
        sheath_flow=30 * ureg.mL / ureg.minute,
    )
    beam = fcp.optics.GaussianBeam(
        wavelength=488 * ureg.nm,
        power=20 * ureg.mW,
        waist_y=20 * ureg.um,
        waist_z=5 * ureg.um,
    )
    aperture = fcp.optics.Aperture(angle=0 * ureg.degree, numerical_aperture=0.2, obscuration=0.03)
    diode = fcp.electronics.Photodiode(responsivity=0.4 * ureg.ampere / ureg.watt)
    forward = fcp.Channel(name="FSC", collection=aperture, detector=diode)
    lantern = fcp.optics.PhotonicLantern(
        angle=90 * ureg.degree,
        numerical_aperture=0.4,
        modes=["LP01", "LP11a", "LP11b"],
    )
    side = lantern.channels(prefix="SSC", detector=diode)
    cytometer = fcp.FlowCytometer(fluidics=flow, illumination=beam, channels=[forward, *side])
    experiment = fcp.Experiment(cytometer=cytometer, sample=sample)
    result = experiment.run(duration=200 * ureg.us, seed=42)
    print(result.optical.dataset().feature_names)
    if result.peaks is not None:
        truth = result.ground_truth(detector="FSC", tolerance=1 * ureg.us)
        measurements = result.peaks.dataset(truth=truth)
        print(truth.summary(), measurements.features.shape)

The default component setup uses a common 10 V/A amplifier with 2 MHz
bandwidth and a 14-bit auto-ranging digitizer at 10 MHz. A four-sigma
dynamic trigger uses the first channel, with 20 samples before and after.
Override amplifier, digitizer, analog_processing and processing on the
cytometer to use other settings. Use the existing OptoElectronics and
Fluidics constructors for a fully assembled instrument.

Peak matrices have one row per segment and peak rank and one column per
channel. Missing values are NaN. Only complete single-arrival matches from
the same acquisition go into the labeled dataset. Peak rank assumes the
same pulse ordering across channels. The matching tolerance above is
illustrative. Review missed events and unmatched peaks separately.

Choose a stage
--------------

Pass until to experiment.run to stop at a specific point. In acquisition
order the stage names are sampling, fluidics, illumination, scattering, collection,
photodetection, amplification, triggering, digitization and peaks.
The scattering stop reports cross sections for one wavelength. Collection
reports powers for each sampled particle. The photodetection stop retains
noisy current traces. Triggering precedes digitization of the windows.
An acquisition with no triggers has no digital windows or peaks.
Use result.record for the underlying record and result.tables for tables.

.. code-block:: python

    optical = experiment.run(duration=200 * ureg.us, seed=42, until="collection")
    print(optical.events.position.shape, optical.optical["FSC"].power[:3])
    figure = beam.plot.intensity()
    figure = flow.plot.velocity_profile()
    figure = sample.plot.phase_space()

Compare configurations and evaluate independent acquisitions
-------------------------------------------------------------

Sweeps operate on component-built instruments. Trial seeds are paired
across the Cartesian product. Use study.iterate to consume one result
at a time. A rate change can also change the number of events.

.. code-block:: python

    study = fcp.Study(experiment=experiment)
    study.sweep(parameter="illumination.power", values=[10, 20] * ureg.mW)
    study.sweep(parameter="channels.0.collection.numerical_aperture", values=[0.1, 0.2])
    for trial in study.iterate(duration=200 * ureg.us, repetitions=2):
        print(trial.parameters, trial.result.optical["FSC"].power.mean())

    training = experiment.run(duration=200 * ureg.us, seed=11, until="collection")
    testing = experiment.run(duration=200 * ureg.us, seed=12, until="collection")
    problem = fcp.classification.ClassificationProblem(
        positive_population="EV",
        negative_population="VLDL",
        abundance={"EV": 1, "VLDL": 1000},
    )
    model = fcp.classification.LinearDiscriminant()
    evaluation = problem.evaluate(
        classifier=model,
        training=training.optical.dataset(),
        testing=testing.optical.dataset(),
    )
    print(evaluation.confusion_matrix(threshold=0))
    figure = evaluation.plot.precision_recall()

These small synthetic acquisitions illustrate the interface. They cannot
establish precision at rare population ratios. Keep any threshold tuning
and detector selection separate from final test acquisitions.

Choose the measurement model
----------------------------

Continue with the four-channel experiment. Use the same seed to compare
the same particle draws across models.

.. code-block:: python

    import numpy as np

    run = experiment.configured(duration=200 * ureg.us, seed=42)
    optical = run.run(model="optical", complex_fields=True)
    print(optical.optical.power.shape, optical.timings)
    statistical = run.run(model="statistical", noise=fcp.NoiseModel(bandwidth=2 * ureg.MHz))
    print(statistical.dataset().features.shape, statistical.noise.budget())
    temporal = run.run(model="temporal")
    print(temporal.summary())

* Optical returns collected watts per particle and channel.
* Statistical returns independent isolated-event voltages. It skips pulse
  overlap, filtering, trigger selection, clipping and peak extraction.
  The noise budget gives input RMS in A or output RMS in V with
  ``output=True``. Shot noise uses Poisson photon counts. Source RIN is shared
  across channels when enabled on the beam. Supply both temperature and
  shunt resistance for thermal noise and an ADC step for the uniform
  quantization approximation. Amplifier noise uses its own bandwidth.
* Temporal runs the waveform and readout stages. Omitting ``noise`` retains
  the native noise path. A supplied NoiseModel samples independent time
  bins with the selected RMS and the ADC still quantizes the windows.
  Changing the noise bandwidth alone does not impose temporal correlations.

Use ``result.dataset()`` to extract optical or statistical features. For
temporal data, pass ``result.dataset(truth=truth)`` with the matching result
from the same run. This excludes unmatched events, so report capture
efficiency separately from classifier recall.

Array results and table exports
--------------------------------

For explicit, unlabeled particles and one unfiltered scatter laser,
``Experiment.run`` uses NumPy for event columns, peaks, matching, plots and
classification. This includes the default FACSCanto preset. Peak keys have
shape ``(n_peaks, 2)``. The columns are segment ID and peak rank. Missing
detector values are NaN. Use ``result.peaks.to_csv(path="peaks.csv")`` to
export a wide CSV without constructing a table.

For indexed analysis install ``FlowCyPy[tables]``. Use ``result.tables``
for a RunRecord, ``result.peaks.to_dataframe()`` for a wide table, or
``truth.tables`` for indexed arrival and peak analysis. Fluorescence,
multi-laser acquisition and the lower-level RunRecord API use tables.
PyMieSim and some versions of TypedUnit still install pandas transitively.
FCS import and export use ``FlowCyPy[fcs]``.

Clustering now lives in ``FlowCyPy.classification``. Replace calls to the
former dataframe classifier's ``run`` method with ``fit_predict``. Each row
is an observation and each column is a feature. The returned labels are
cluster identifiers. A cluster number has no inherent population identity.

.. code-block:: python

    features = optical.dataset().features
    clustering = fcp.classification.KMeans(number_of_clusters=2)
    clusters = clustering.fit_predict(features=features, seed=42)
    print(clusters.shape)

Examine coherent collection
----------------------------

Complex mode overlaps for homogeneous spheres have two polarization
components in square-root watts. The calculation uses a one-metre far-field
reference and sets the incident phase to zero at each particle. It omits
receiver propagation and path drift. PyMieSim warns that the paraxial
approximation may be inaccurate above NA 0.342, including this 0.4 example.
Agreement with the power solver checks normalization only.

.. code-block:: python

    fields = np.stack(
        [optical.optical[port.name].amplitude.m_as("W**0.5") for port in side],
        axis=1,
    ) * ureg.W**0.5
    output = lantern.transfer(amplitudes=fields, matrix=np.eye(3))
    difference = fcp.interfere(
        signal=output,
        reference=output,
        phase=0 * ureg.degree,
    )
    print(difference.to("W").shape)

The identity transfer and self-reference illustrate the maximum constructive
difference for equal inputs. Replace the matrix with passive complex field
coefficients and supply an independent reference to model a receiver.
These operations are postprocessing and leave the original acquisition intact.

Change the particle distribution
---------------------------------

.. code-block:: python

    joint = fcp.JointDistribution(
        names=("Diameter", "RefractiveIndex"),
        units=("nm", "RIU"),
        mean=[100, 1.4],
        covariance=[[100, 0.04], [0.04, 0.0001]],
    )
    correlated = fcp.Sample(populations=[ev, vldl], joint={ev.name: joint})
    particles = run.replace(sample=correlated).run(until="sampling")
    print(particles.particles.diameter.to("nm")[:3])

These illustrative parameters specify a covariance in products of the
listed units. Empirical observations, weighted mixtures, discrete grid
masses via ``JointDistribution.from_grid`` and bounded rejection sampling
are also available. Bounds condition draws at fixed concentration.

Replay and compare studies
--------------------------

.. code-block:: python

    run.save("instrument.json")
    restored = fcp.Experiment.load("instrument.json")
    statistical.save("measurements.npz")
    measurements = fcp.Result.load("measurements.npz")
    print(measurements.summary())

    trials = study.run(duration=200 * ureg.us, repetitions=2, checkpoint="runs")
    for trial in trials:
        forward_power = trial.result.optical["FSC"].power.to("pW")
        print(trial.parameters, forward_power.mean())


    print(study.cache.hits)
    benchmark = fcp.Benchmark(experiment=restored).run(duration=200 * ureg.us, memory=True)
    print(benchmark.events_per_second, benchmark.peak_bytes)
    report = fcp.validate_numerics()
    report.save("validation.json")
    print(report.passed)

JSON recipes require supported declarative components or an unmodified
FACSCanto preset and populations constructed with sphere presets. NPZ
files store array measurements without pickle. Set the seed before saving
a recipe to repeat the draws. Exact replay also depends on installed versions.
Use a fresh checkpoint directory after modifying source code locally.

A serial Study reuses unchanged stage and channel arrays. A checkpoint
restores complete trials. For process workers set ``workers=2`` in a script
under an ``if __name__ == "__main__"`` guard. Both checkpointing and process
workers require replayable configurations. The default Cartesian grid
pairs seeds across settings. Sequential mode pairs corresponding entries.
Monte Carlo mode draws one discrete combination per repetition. Use
``mode="sequential"`` or ``mode="monte_carlo"``. Sensitivity estimates
assume a balanced factorial grid. Benchmark memory covers Python-traced
allocations in a separate replay. Numerical checks use synthetic references.

Evaluate rare-event classification
-----------------------------------

.. code-block:: python

    validation = experiment.run(duration=200 * ureg.us, seed=13, model="optical")
    candidates = problem.compare_channels(
        classifier=model,
        training=training.optical.dataset(),
        validation=validation.optical.dataset(),
        maximum=3,
    )

    precision = {channels: scores.average_precision for channels, scores in candidates.items()}

    for channels in sorted(precision, key=precision.get, reverse=True)[:4]:
        print(channels, precision[channels])

    print(evaluation.confidence_intervals(threshold=0))
    figure = evaluation.plot.abundance_sensitivity(threshold=0)

Rank detector subsets on validation acquisitions. Freeze the chosen columns
and cutoff before opening a fresh test acquisition. The example above
keeps the previous full-channel evaluation separate. Use
``problem.validate_threshold`` with training, validation and testing datasets
to select a threshold for a target minimum precision. It raises if no
validation point reaches the target. For correlated observations use
``grouped_validation`` and bootstrap whole acquisitions with ``groups``.
Wilson bounds assume independent observations and fixed abundance.
Zero observed false positives can still leave a wide precision interval.

Assemble a native pipeline
--------------------------

Simulate a simple flow cytometer experiment:

..  code-block:: python

    from FlowCyPy.units import ureg
    from FlowCyPy.fluidics import (
        Fluidics,
        FlowCell,
        ScattererCollection,
        populations,
        SampleFlowRate,
        SheathFlowRate,
    )

    # from FlowCyPy.sampling_method import GammaModel, ExplicitModel
    from FlowCyPy.fluidics import distributions

    flow_cell = FlowCell(
        sample_volume_flow=SampleFlowRate.MEDIUM.value,
        sheath_volume_flow=SheathFlowRate.MEDIUM.value,
        width=400 * ureg.micrometer,
        height=150 * ureg.micrometer,
    )

    scatterer_collection = ScattererCollection()

    medium_refractive_index = distributions.Delta(1.33)

    diameter_dist = distributions.RosinRammler(
        scale=200 * ureg.nanometer,
        shape=10,
    )

    ri_dist = distributions.Normal(
        mean=1.44,
        standard_deviation=0.002,
        low_cutoff=1.33,
    )

    sampling_method = populations.ExplicitModel()

    population_0 = populations.SpherePopulation(
        name="Pop 0",
        medium_refractive_index=medium_refractive_index,
        concentration=1e10 * ureg.particle / ureg.milliliter,
        diameter=diameter_dist,
        refractive_index=ri_dist,
        sampling_method=sampling_method,
    )


    diameter_dist = distributions.RosinRammler(
        scale=30 * ureg.nanometer,
        shape=50,
    )

    ri_dist = distributions.Normal(
        mean=1.44,
        standard_deviation=0.002,
        low_cutoff=1.33,
    )

    population_1 = populations.SpherePopulation(
        name="Pop 1",
        medium_refractive_index=medium_refractive_index,
        concentration=5e11 * ureg.particle / ureg.milliliter,
        diameter=diameter_dist,
        refractive_index=ri_dist,
        sampling_method=populations.GammaModel(number_of_samples=5_000),
    )

    scatterer_collection.add_population(population_0, population_1)

    scatterer_collection.dilute(factor=80)

    fluidics = Fluidics(scatterer_collection=scatterer_collection, flow_cell=flow_cell)

    # %%
    # Step 2: Define Optical Subsystem
    # --------------------------------
    from FlowCyPy.opto_electronics import (
        Detector,
        Digitizer,
        OptoElectronics,
        Amplifier,
        source,
        circuits,
    )

    analog_processing = [
        circuits.BaselineRestorationServo(time_constant=100 * ureg.microsecond),
        circuits.BesselLowPass(cutoff_frequency=2 * ureg.megahertz, order=4, gain=2),
    ]

    source = source.Gaussian(
        waist_z=10e-6 * ureg.meter,  # Beam waist along flow direction (z-axis)
        waist_y=60e-6 * ureg.meter,
        wavelength=405 * ureg.nanometer,
        optical_power=200 * ureg.milliwatt,
        rin=-140 * ureg.dB_per_Hz,
        bandwidth=10 * ureg.megahertz,
    )

    detectors = [
        Detector(
            name="side",
            phi_angle=90 * ureg.degree,
            numerical_aperture=1.1,
            responsivity=1 * ureg.ampere / ureg.watt,
        ),
        Detector(
            name="forward",
            phi_angle=0 * ureg.degree,
            numerical_aperture=0.3,
            cache_numerical_aperture=0.1,
            responsivity=1 * ureg.ampere / ureg.watt,
        ),
    ]

    digitizer = Digitizer(
        sampling_rate=60 * ureg.megahertz,
        bit_depth=14,
        use_auto_range=True,
        channel_range_mode="shared",
    )

    amplifier = Amplifier(
        gain=10 * ureg.volt / ureg.ampere,
        bandwidth=10 * ureg.megahertz,
        voltage_noise_density=0.0 * ureg.nanovolt / ureg.sqrt_hertz,
        current_noise_density=0.0 * ureg.femtoampere / ureg.sqrt_hertz,
    )

    opto_electronics = OptoElectronics(
        digitizer=digitizer,
        detectors=detectors,
        source=source,
        amplifier=amplifier,
        analog_processing=analog_processing,
    )


    # %%
    # Step 3: Signal Processing Configuration
    # ---------------------------------------
    from FlowCyPy.digital_processing import (
        DigitalProcessing,
        peak_locator,
        discriminator,
    )

    triggering = discriminator.FixedWindow(
        trigger_channel="side",
        threshold="4sigma",
        pre_buffer=40,
        post_buffer=40,
        max_triggers=-1,
    )

    peak_algo = peak_locator.GlobalPeakLocator()

    digital_processing = DigitalProcessing(
        discriminator=triggering,
        peak_locator=peak_algo,
    )

    # %%
    # Step 4: Run Simulation
    # ----------------------
    from FlowCyPy import FlowCytometer

    cytometer = FlowCytometer(
        fluidics=fluidics,
        background_power=0.001 * ureg.milliwatt,
    )

    run_record = cytometer.run(
        opto_electronics=opto_electronics,
        digital_processing=digital_processing,
        run_time=1 * ureg.millisecond,
    )

    run_record.event_collection.plot(x="Diameter").show()

    run_record.event_collection.plot(x="forward").show()

    run_record.plot_analog().show()

    run_record.plot_digital().show()


    run_record.peaks.plot(x=("forward", "Height")).show()



|readme_events|


..  code-block:: python

    _ = run_record.plot_analog(
        figure_size=(12, 8),
        save_as=f"{dir_path}/../images/readme_analog.png",
    )

|readme_analog|


..  code-block:: python

    _ = run_record.plot_digital(
        figure_size=(12, 8),
        save_as=f"{dir_path}/../images/readme_digital.png",
    )

|readme_digital|

Explore more examples in the `FlowCyPy Examples <https://martinpdes.github.io/FlowCyPy/docs/latest/examples.html>`_.

Code structure
--------------

Here is the architecture for a standard workflow using FlowCyPy:


|arch|

.. |arch| image:: https://github.com/MartinPdeS/FlowCyPy/raw/master/docs/images/architecture.png
    :align: middle
    :alt: FlowCyPy Logo

.. |readme_events| image:: https://github.com/MartinPdeS/FlowCyPy/raw/master/docs/images/readme_events.png
    :width: 600px
    :align: middle
    :alt: Readme Events

.. |readme_analog| image:: https://github.com/MartinPdeS/FlowCyPy/raw/master/docs/images/readme_analog.png
    :width: 800px
    :align: middle
    :alt: Readme Analog

.. |readme_digital| image:: https://github.com/MartinPdeS/FlowCyPy/raw/master/docs/images/readme_digital.png
    :width: 800px
    :align: middle
    :alt: Readme Digital

Scoring individual peaks and reading FCS files
----------------------------------------------

After running the README mixture, compare capture and resolution with a
detector-specific timing tolerance. Each arrival and each peak participate
in at most one match. Timing errors are measured peak time minus simulated
arrival time in seconds. In overlapping windows, TriggerID records the
first capture and SegmentID identifies the actual matched peak.

.. code-block:: python

    from FlowCyPy.io import read_fcs, write_fcs

    record = result.tables
    truth = record.match_ground_truth(detector="forward", tolerance=0.5 * ureg.microsecond)
    print(truth.summary())
    print(truth.efficiency())
    truth.plot_detection_efficiency().show()
    record.export_fcs(path="mixture.FCS", cytometer="Virtual cytometer")
    dataset = read_fcs(path="mixture.FCS")
    print(dataset.to_dataframe().head())
    write_fcs(path="copy.fcs", data=dataset, preserve_dtype=True)

Use truth.confusion_matrix(predictions=labels) with a Series indexed by
(SegmentID, PeakID) and truth.amplitude_bias(expected_heights=reference)
with a Series of digital counts indexed by arrival row. A peak with several
candidate arrivals is ambiguous. A split candidate has several nearby peaks.
Neither flag by itself establishes the physical cause.

FCSBridge reads stored values without transforming channels. FCS export
uses one row per segment and detector-local peak rank. Incomplete ranks
are rejected. Standard float32 export can round large identifiers or peak
features. Pass preserve_dtype=True to request exact storage. An FCS
table does not contain the simulated arrivals or original waveform.

Reusing expensive stages
------------------------

Use acquisition.process(digital_processing=processing) to change thresholds
on a shared filtered waveform. Call record.locate_peaks(peak_locator=locator)
to reuse the digitized samples when only the peak algorithm changes.

For repeated single-laser, unfiltered sphere scattering simulations, build
a table covering the sample's diameter and real refractive index. The default
simulation continues to call PyMieSim directly.

.. code-block:: python

    import numpy as np
    from FlowCyPy.response import OpticalResponseTable

    table = OpticalResponseTable(
        instrument=instrument,
        diameter=np.linspace(40, 75, 25) * ureg.nanometer,
        refractive_index=np.linspace(1.40, 1.48, 12),
        medium=1.33,
        rtol=0.01,
    ).build(refinements=1)
    print(table.validate().max())
    table.save(path="response.npz")
    cached = OpticalResponseTable.load(instrument=instrument, path="response.npz")
    record = instrument.run(run_time=400 * ureg.microsecond, random_state=42, response_table=cached)

The table interpolates power per squared field and applies the local beam
amplitude at each particle. Refinement bisects intervals where a cell midpoint
fails the direct comparison. Remaining failing cells, out-of-grid particles
and other medium indices use direct scattering. Check independent samples
against direct calculations before use, particularly near narrow resonances.
Midpoint errors do not bound the error throughout a cell.

For bounded memory across independent replicates, consume each batch as it
arrives. The final batch may be shorter.

.. code-block:: python

    for batch in instrument.stream(
        run_time=10 * ureg.millisecond,
        chunk_duration=1 * ureg.millisecond,
        random_state=42,
        response_table=cached,
    ):
        print(batch.number_of_triggers)

Each batch uses local time, independent periodic pulse boundaries, rounded
particle counts and fresh filter, trigger and digitizer state. Small batches
can suppress rare populations through rounding. Use a single run when
continuous acquisition across boundaries matters.

Forward and side collection
---------------------------

For four signals, use one masked photodiode and three ideal lantern ports.
Use this list as the detectors argument to OptoElectronics.

.. code-block:: python

    from FlowCyPy.opto_electronics import Photodiode, PhotonicLantern, SingleModeFiber

    forward = Photodiode(
        name="FSC",
        direction="forward",
        numerical_aperture=0.2,
        cache_numerical_aperture=0.03,
    )
    side = PhotonicLantern(
        name="SSC",
        direction="side",
        numerical_aperture=0.4,
        modes=["LP01", "LP11a", "LP11b"],
    )
    detectors = [forward, *side]
    print([channel.name for channel in detectors])

The acquisition channels are FSC, SSC.LP01, SSC.LP11a and SSC.LP11b.
Either direction works for any of the three collector types. For a single
fiber, use SingleModeFiber with the same direction and aperture arguments
and a single mode such as mode="LP01". Detector still accepts custom angles.

Forward and side use polar offsets of 0 and 90 degrees respectively.
Pass both numerical apertures as plain dimensionless floats.
The collection medium is air. The cache NA blocks the central cone.
Only scattered light enters the mode calculation. PyMieSim computes the
coherent overlap and FlowCyPy records its power in watts before applying
responsivity and electronics. This model does not return optical phase.

Each lantern accepts one family of PyMieSim modes (LP, HG or LG) with
two single-digit indices. LP radial indices begin at one. For nonzero
azimuthal order m, the b orientation rotates the a orientation by 90/m
degrees. The unsuffixed LP mode is the a orientation.

Ports assume ideal mode selection without insertion loss or crosstalk.
A masked pupil or finite sampling can break orthogonality. Check convergence
by increasing sampling and compare the summed power against a photodiode
with the same aperture before interpreting the ports as a power partition.

Binary classification with NumPy
--------------------------------

Use one row per observation and one column per detector feature. Keep
the same column order and physical units across acquisitions. Split entire
acquisitions before training. This example uses separate synthetic draws
for training, validation and testing.

.. code-block:: python

    import numpy as np
    from FlowCyPy.classification import ClassificationProblem, classifiers

    generator = np.random.default_rng(42)
    labels = np.repeat(["target", "background"], 500)
    centers = np.where(labels[:, None] == "target", [4., 1.], [1., 4.])
    training, validation, testing = generator.normal(centers, 0.6, size=(3, 1000, 2))

    problem = ClassificationProblem(
        positive_population="target",
        negative_population="background",
        abundance={"target": 1, "background": 1000},
    )
    model = classifiers.LinearDiscriminant()
    fit_inputs = dict(
        classifier=model,
        training_features=training,
        training_labels=labels,
    )
    validation_result = problem.evaluate(**fit_inputs, features=validation, labels=labels)
    cutoff = validation_result.select_threshold(minimum_precision=0.95)
    result = problem.evaluate(**fit_inputs, features=testing, labels=labels)
    print(result.confusion_matrix(threshold=cutoff))
    print(result.confusion_matrix(threshold=cutoff, expected_events=1001000))
    print(result.metrics(threshold=cutoff))
    thresholds, precision, recall = result.precision_recall_curve()

Rows represent truth and columns represent predictions, negative first.
The first matrix contains observed counts. The second projects those rates
onto a population of 1,001,000 events. The projection assumes stable score
distributions within each class. Only 500 independent background examples
were tested here. A zero observed false-positive count does not establish
95% precision at this abundance.

Threshold, LinearDiscriminant, QuadraticDiscriminant and LogisticRegression
produce scores increasing toward the target. For external scores, use
problem.from_scores(labels=labels, scores=scores). All metrics apply to
the supplied rows. Missed particles and unmatched peaks require a separate
acquisition analysis.
