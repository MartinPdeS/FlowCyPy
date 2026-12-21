"""Acquisition, stage and dataset contracts through the public composition API."""

from copy import copy
from dataclasses import replace
from FlowCyPy.fluidics import ScattererCollection
import numpy as np
import pytest
import FlowCyPy as fcp
from FlowCyPy.units import ureg
from FlowCyPy.classification import ClassificationProblem, Dataset, LinearDiscriminant, QuadraticDiscriminant, LogisticRegression, Threshold, KMeans, DBSCAN


@pytest.fixture
def experiment():
    """Return a four-channel instrument with two illustrative sphere populations."""
    ev = fcp.samples.EV(concentration=1e8 * ureg.particle / ureg.mL)
    vldl = fcp.samples.VLDL(concentration=1e8 * ureg.particle / ureg.mL)
    sample = fcp.Sample(populations=[ev, vldl], medium_refractive_index=1.33)
    cell = fcp.fluidics.CellGeometry(width=250 * ureg.um, height=250 * ureg.um)
    flow = fcp.fluidics.FlowSettings(flow_cell=cell, sample_flow=60 * ureg.uL / ureg.minute, sheath_flow=30 * ureg.mL / ureg.minute)
    beam = fcp.optics.GaussianBeam(wavelength=488 * ureg.nm, power=20 * ureg.mW, waist_y=20 * ureg.um, waist_z=5 * ureg.um)
    aperture = fcp.optics.Aperture(angle=0 * ureg.degree, numerical_aperture=0.2, obscuration=0.03)
    diode = fcp.electronics.Photodiode()
    forward = fcp.Channel(name="FSC", collection=aperture, detector=diode)
    lantern = fcp.optics.PhotonicLantern(angle=90 * ureg.degree, numerical_aperture=0.4, modes=["LP01", "LP11a", "LP11b"])
    channels = [forward, *lantern.channels(prefix="SSC", detector=diode)]
    instrument = fcp.FlowCytometer(fluidics=flow, illumination=beam, channels=channels)
    return fcp.Experiment(sample=sample, cytometer=instrument)


def test_stage_boundaries(experiment):
    """Stop before downstream computation, preserving seeded particle order."""
    settings = dict(duration=200 * ureg.us, seed=42)
    sampled = experiment.run(**settings, until="sampling")
    assert sampled.events is None
    assert "Velocity" not in sampled.record.event_collection[0].dataframe
    events = experiment.run(**settings, until="fluidics")
    assert events.optical is None
    np.testing.assert_array_equal(sampled.particles.diameter.m_as("m"), events.particles.diameter.m_as("m"))
    assert events.events.position.shape == (len(events.events.time), 2)
    assert np.all(events.events.velocity.magnitude > 0)
    scatter = experiment.run(**settings, until="scattering")
    assert scatter.optical is None
    assert np.all(scatter.events.cross_section.m_as("m**2") > 0)
    collection = experiment.run(**settings, until="collection")
    assert collection.analog is None
    assert collection.optical.dataset().features.shape == (len(events.events.time), 4)
    current = experiment.run(**settings, until="photodetection")
    assert current.analog is None
    assert current.current["FSC"].check("ampere")
    amplified = experiment.run(**settings, until="amplification")
    assert amplified.analog["FSC"].voltage.check("V")
    assert amplified.triggers is None
    triggered = experiment.run(**settings, until="triggering")
    assert triggered.digital is None
    digital = experiment.run(**settings, until="digitization")
    assert digital.peaks is None
    np.testing.assert_array_equal(triggered.triggers, digital.triggers)
    result = experiment.run(**settings)
    np.testing.assert_array_equal(result.triggers, digital.triggers)
    assert result.peaks.height.shape[1] == 4
    np.testing.assert_array_equal(result.peaks.to_dataframe()["Height"].to_numpy(), result.peaks.height)
    assert not result.peaks.height.flags.writeable
    np.testing.assert_array_equal(result.peaks.height[:, 0], result.peaks["FSC"].height)
    truth = result.ground_truth(detector="FSC", tolerance=1 * ureg.us)
    dataset = result.peaks.dataset(truth=truth)
    assert 0 < len(dataset.labels) <= len(result.peaks.height)
    assert len(dataset.keys) == len(dataset.labels)
    assert result.plot.analog().data
    assert result.plot.peaks(x="FSC", y="SSC.LP01").data
    assert not experiment.cytometer.fluidics.scatterer_collection.populations
    with pytest.raises(ValueError):
        experiment.run(**settings, until="unknown")


def test_preset_reuse(experiment):
    """Sample replacement must not contaminate the native preset's populations."""
    cytometer = fcp.systems.FACSCanto()
    sample = experiment.sample
    assert sample.abundance == {"EV": 0.5, "VLDL": 0.5}
    assert sample.total_concentration.m_as("particle/mL") == pytest.approx(2e8)
    sample.dilute(factor=2)
    assert sample.total_concentration.m_as("particle/mL") == pytest.approx(1e8)
    run = fcp.Experiment(cytometer=cytometer, sample=sample)
    settings = dict(duration=200 * ureg.us, seed=5, until="collection")
    combined = run.run(**settings)
    second = replace(run, sample=fcp.Sample(populations=[sample.populations[1]]))
    assert set(second.run(**settings).particles.population) == {"VLDL"}
    assert set(combined.particles.population) == {"EV", "VLDL"}
    assert not cytometer.fluidics.scatterer_collection.populations


def test_paired_study(experiment):
    """Power is linear, angular response changes and paired draws remain identical."""
    study = fcp.Study(experiment=experiment)
    study.sweep(parameter="illumination.power", values=[10, 20] * ureg.mW)
    study.sweep(parameter="illumination.polarization", values=[0, 90] * ureg.degree)
    trials = study.run(duration=100 * ureg.us, repetitions=2)
    assert len(trials) == 8
    first, repeat, rotated, _, doubled, *_ = trials
    assert first.result.seed != repeat.result.seed
    np.testing.assert_array_equal(first.result.events.position.m_as("m"), doubled.result.events.position.m_as("m"))
    np.testing.assert_allclose(first.result.optical.dataset().features * 2, doubled.result.optical.dataset().features, rtol=1e-10, atol=0)
    assert not np.allclose(first.result.optical["SSC.LP01"].power.magnitude, rotated.result.optical["SSC.LP01"].power.magnitude, atol=0)
    assert experiment.cytometer.configuration.illumination.power == 20 * ureg.mW
    with pytest.raises(ValueError):
        study.sweep(parameter="illumination.bad", values=[1])


@pytest.mark.parametrize("model", [Threshold, LinearDiscriminant, QuadraticDiscriminant, LogisticRegression])
def test_fit_reuse(experiment, model):
    """Fit once, preserve channel order, and report held-out population labels."""
    training, testing = [experiment.run(duration=200 * ureg.us, seed=seed, until="collection").optical.dataset() for seed in (1, 2)]
    classifier = model()
    problem = ClassificationProblem(positive_population="EV", negative_population="VLDL", abundance=experiment.sample.abundance)
    evaluation = problem.evaluate(classifier=classifier, training=training, testing=testing)
    prediction = classifier.predict(features=testing.features)
    np.testing.assert_array_equal(prediction == "EV", evaluation.scores >= 0)
    assert evaluation.plot.confusion_matrix(threshold=0).data
    assert evaluation.plot.precision_recall().data
    assert evaluation.plot.threshold_metrics().data
    with pytest.raises(ValueError):
        problem.evaluate(classifier=classifier, training=training, testing=training)
    reordered = Dataset(features=testing.features[:, ::-1], labels=testing.labels, feature_names=testing.feature_names[::-1])
    with pytest.raises(ValueError):
        problem.evaluate(classifier=classifier, training=training, testing=reordered)


def test_native_labels():
    """Cluster non-contiguous detector slices without dataframe expansion."""
    matrix = np.repeat([[1, 1], [9, 9]], 10, axis=0)
    for model in (KMeans(number_of_clusters=2), DBSCAN(epsilon=0.1, minimum_samples=2)):
        labels = model.fit_predict(features=matrix[::-1])
        assert labels.shape == (20,)
        assert labels[0] != labels[-1]
        with pytest.raises(ValueError):
            model.fit_predict(features=np.array([[np.nan]]))


def test_aperture_validation():
    """Prevent units on numerical aperture and repeated physical modes."""
    with pytest.raises(TypeError):
        fcp.optics.Aperture(angle=0 * ureg.degree, numerical_aperture=0.3 * ureg.AU)
    with pytest.raises(ValueError):
        fcp.optics.PhotonicLantern(angle=90 * ureg.degree, numerical_aperture=0.3, modes=["LP11", "LP11a"])


def test_component_plots(experiment):
    """Use physical units and the same velocity and irradiance as simulation."""
    configuration = experiment.cytometer.configuration
    flow = configuration.fluidics
    profile = flow.plot.velocity_profile()
    np.testing.assert_allclose(np.max(profile.data[0].z), experiment.cytometer.fluidics.flow_cell._cpp_u_center)
    assert len(flow.plot.sample_distribution(count=19).data[0].x) == 19
    assert configuration.illumination.plot.intensity().data[0].z.shape == (121, 121)
    assert configuration.channels[0].collection.plot.acceptance_cone().data
    assert len(experiment.sample.plot.phase_space(count=10).data) == 2
    assert len(experiment.sample.plot.diameter(count=10).data) == 2
    assert len(experiment.sample.plot.refractive_index(count=10).data) == 2


@pytest.mark.parametrize("model", ["optical", "statistical", "temporal"])
def test_replay(experiment, tmp_path, model):
    """Round-trip both recipes and realized measurements."""
    exp = experiment.configured(duration=200 * ureg.us, seed=42, model=model)
    exp.save(tmp_path / "recipe.json")
    original = exp.run()
    replay = fcp.Experiment.load(tmp_path / "recipe.json").run()
    original.save(tmp_path / "result.npz")
    for result in (replay, fcp.Result.load(tmp_path / "result.npz")):
        np.testing.assert_array_equal(result.optical.power.magnitude, original.optical.power.magnitude)
        if model == "statistical":
            np.testing.assert_array_equal(result.statistics.m_as("V"), original.statistics.m_as("V"))
        if model == "temporal":
            np.testing.assert_array_equal(result.peaks.height, original.peaks.height)


def test_physics_cache(experiment):
    """Reuse electronics-independent responses and recompute for illumination changes."""
    cache = fcp.StageCache()
    settings = dict(duration=200 * ureg.us, seed=42, model="optical", cache=cache)
    first = experiment.run(**settings)
    experiment.replace(**{"channels.0.detector.responsivity": 0.2 * ureg.A / ureg.W}).run(**settings)
    assert cache.hits["collection"] == 4
    second = experiment.replace(**{"illumination.power": 40 * ureg.mW}).run(**settings)
    assert cache.hits["collection"] == 4
    np.testing.assert_allclose(second.optical.power.magnitude, 2 * first.optical.power.magnitude, rtol=1e-8, atol=0)


def test_balanced_fields(experiment):
    """The two polarizations must reproduce power, including a reference phase reversal."""
    result = experiment.run(duration=50 * ureg.us, seed=42, model="optical", complex_fields=True)
    for channel in experiment.cytometer.optics.detectors[1:]:
        optical = result.optical[channel.name]
        for phase, sign in [(0, 1), (180, -1)]:
            power = fcp.interfere(signal=optical.amplitude, reference=optical.amplitude, phase=phase * ureg.degree)
            np.testing.assert_allclose(power.m_as("W"), sign * 2 * optical.power.m_as("W"), rtol=1e-5, atol=1e-35)


def test_statistical_shot(experiment):
    """Compare native time samples and event noise with the predicted RMS."""
    optics = experiment.cytometer.optics
    electronics = experiment.cytometer.electronics
    count = 30000
    power = np.full((count, 4), 1e-9) * ureg.W
    rate = electronics.digitizer.sampling_rate
    report = fcp.NoiseModel(bandwidth=rate / 2, detector_noise=False, amplifier_noise=False, dark_current_noise=False).measure(power=power, optics=optics, electronics=electronics, seed=42)
    native = optics.source.add_shot_noise_to_signal(power[:, 0], np.arange(count) / rate, seed=18)
    expected = report.budget()["shot"].m_as("A")[0]
    assert expected > 0
    assert (native * optics.detectors[0].responsivity).m_as("A").std() == pytest.approx(expected, rel=0.03)
    assert report.measured[:, 0].std() == pytest.approx(expected, rel=0.03)
    frequency, density = report.spectrum(sampling_rate=rate)
    np.testing.assert_allclose(density.magnitude.sum(axis=0) * frequency.magnitude[1], report.measured.var(axis=0), atol=0)


def test_joint_distributions():
    """Preserve correlation, conditioning and physical units."""
    distribution = fcp.JointDistribution(names=("Diameter", "RefractiveIndex"), units=("nm", "RIU"), mean=[100, 1.42], covariance=[[100, 0.08], [0.08, 0.0001]])
    samples = distribution.sample(count=10000, seed=2)
    assert np.corrcoef(samples["Diameter"].m_as("m"), samples["RefractiveIndex"].m_as("RIU"))[0, 1] == pytest.approx(0.8, abs=0.02)
    empirical = fcp.JointDistribution(names=("Diameter",), units=("nm",), observations=[[3], [7]], bounds=[[5, 9]])
    np.testing.assert_array_equal(empirical.sample(count=20, seed=2)["Diameter"].magnitude, 7)


def test_parallel_study(experiment, tmp_path):
    """Compare fresh parallel, resumed and serial results in grid order."""
    study = fcp.Study(experiment=experiment)
    study.sweep(parameter="illumination.power", values=[10, 20] * ureg.mW)
    options = dict(duration=100 * ureg.us, model="optical", seed=45)
    parallel = study.run(**options, workers=2, checkpoint=tmp_path)
    for other in (study.run(**options, checkpoint=tmp_path), study.run(**options)):
        for left, right in zip(parallel, other, strict=True):
            np.testing.assert_array_equal(left.result.optical.power.magnitude, right.result.optical.power.magnitude)


def test_installed_reference_checks(tmp_path, experiment):
    """Reference checks include physical quantities and projected classification metrics."""
    result = fcp.Benchmark(experiment=experiment).run(duration=120 * ureg.us, repetitions=2, memory=True)
    assert result.events_per_second > 0 and result.peak_bytes > 0
    assert result.channels == 4 and result.stages["collection"].shape == (2,)
    assert result.plot().data
    report = fcp.validate_numerics()
    report.save(tmp_path / "validation.json")
    assert report.passed, report.checks
    assert report.plot().data


def test_readout_replacement(experiment):
    """Native settings can change independently and the implicit seed is replayable."""
    changed = experiment.replace(**{"amplifier.gain": 20 * ureg.V / ureg.A, "digitizer.bit_depth": 12})
    assert changed.cytometer.electronics.digitizer.bit_depth == 12
    assert experiment.cytometer.electronics.digitizer.bit_depth == 14
    first = changed.run(duration=100 * ureg.us, model="statistical")
    second = changed.run(duration=100 * ureg.us, model="statistical", seed=first.seed)
    np.testing.assert_array_equal(first.statistics.magnitude, second.statistics.magnitude)


def test_transfer_and_grid():
    """Conserve power for unitary mixing and reject optical gain."""
    lantern = fcp.optics.PhotonicLantern(angle=90 * ureg.degree, numerical_aperture=0.2, modes=["LP01", "LP11a"])
    fields = np.array([[[1, 1j], [1j, 1]]]) * ureg.W**0.5
    matrix = np.array([[1, 1], [1, -1]]) / np.sqrt(2)
    result = lantern.transfer(amplitudes=fields, matrix=matrix, polarizer=0 * ureg.degree)
    assert np.sum(abs(result.magnitude) ** 2) == pytest.approx(2)
    with pytest.raises(ValueError):
        lantern.transfer(amplitudes=fields, matrix=matrix * 2)
    grid = fcp.JointDistribution.from_grid(names=("Diameter", "RefractiveIndex"), units=("nm", "RIU"), axes=[[20, 50], [1.3, 1.4]], weights=[[0, 1], [0, 0]])
    sample = grid.sample(count=30, seed=12)
    np.testing.assert_array_equal(sample["Diameter"].magnitude, 20)
    np.testing.assert_array_equal(sample["RefractiveIndex"].magnitude, 1.4)


def test_native_equivalence(experiment):
    """Compare the array path with the original acquisition for identical inputs."""
    from copy import copy

    native = copy(experiment.cytometer)
    from FlowCyPy.fluidics import ScattererCollection

    collection = ScattererCollection(populations=list(experiment.sample.populations))
    native.fluidics = fcp.Fluidics(flow_cell=native.fluidics.flow_cell, scatterer_collection=collection)
    native_record = native.acquire(run_time=200 * ureg.us, random_state=42, until="amplification", medium_refractive_index=experiment.sample.medium_refractive_index)
    processed = native_record.process(digital_processing=native.digital_processing, until="peaks")
    reference = fcp.Result(record=processed, stage="peaks", seed=42)
    result = experiment.run(duration=200 * ureg.us, seed=42)
    np.testing.assert_allclose(result.events.position.m_as("m"), reference.events.position.m_as("m"))
    np.testing.assert_allclose(result.optical.power.m_as("W"), reference.optical.power.m_as("W"), rtol=1e-8, atol=0)
    np.testing.assert_array_equal(result.triggers, reference.triggers)
    np.testing.assert_array_equal(result.peaks.height, reference.peaks.height)


def test_shared_rin(experiment):
    """A single source produces identical fractional fluctuations across ports."""
    exp = experiment.replace(**{"illumination.include_rin_noise": True, "illumination.rin": -100 * ureg.dB_per_Hz, "illumination.bandwidth": 2 * ureg.MHz})
    report = fcp.NoiseModel(shot_noise=False, bandwidth=2 * ureg.MHz).measure(power=np.ones((20000, 4)) * ureg.nW, optics=exp.cytometer.optics, electronics=exp.cytometer.electronics, seed=123)
    fractions = report.measured / report.ideal
    np.testing.assert_allclose(fractions[:, 0], fractions[:, 3])
    assert fractions[:, 0].std() == pytest.approx(np.sqrt(2e-4), rel=0.025)


def test_joint_plots_and_features(experiment):
    """Keep empirical properties aligned across plots and both event-based models."""
    population = experiment.sample.populations[0]
    joint = fcp.JointDistribution(names=("Diameter", "RefractiveIndex"), units=("nm", "RIU"), observations=[[75, 1.42]])
    sample = replace(experiment.sample, joint={population.name: joint})
    exp = experiment.replace(sample=sample)
    settings = dict(duration=200 * ureg.us, seed=10)
    event = exp.run(model="statistical", **settings)
    optical = exp.run(model="optical", **settings)
    np.testing.assert_array_equal(event.dataset().labels, optical.dataset().labels)
    np.testing.assert_array_equal(event.dataset(channels=["FSC"]).features[:, 0], event.statistics.m_as("V")[:, 0])
    count = np.sum(event.events.population == population.name)
    np.testing.assert_allclose(sample.plot.phase_space(count=int(count), seed=10).data[0].x, event.events.diameter.m_as("nm")[:count])
    temporal = exp.run(model="temporal", noise=fcp.NoiseModel(amplifier_noise=False), **settings)
    with pytest.raises(ValueError):
        temporal.dataset()
    truth = temporal.ground_truth(detector="FSC", tolerance=1 * ureg.us)
    assert temporal.dataset(truth=truth).features.shape[1] == 4


@pytest.mark.parametrize("preset", [True, False])
def test_array_acquisition_without_table_materialization(experiment, preset, monkeypatch, tmp_path):
    """Simulate, match, plot and classify without constructing a table adapter."""
    from FlowCyPy.arrays import ArrayRecord

    if preset:
        experiment = replace(experiment, cytometer=fcp.systems.FACSCanto())
    result = experiment.run(duration=500 * ureg.us, seed=42)
    assert isinstance(result.record, ArrayRecord)
    first, second = result.record.detector_names[:2]
    monkeypatch.delattr(ArrayRecord, "tables")
    truth = result.ground_truth(detector=first, tolerance=1 * ureg.us)
    assert result.dataset(truth=truth).features.shape[1] == len(result.record.detector_names)
    assert result.peaks.keys.shape[1] == 2
    assert result.plot.analog().data
    assert result.plot.digital().data
    assert result.plot.particles(x="Diameter", y="RefractiveIndex").data
    assert result.plot.peaks(x=first, y=second).data
    assert truth.plot_peaks(x=first, y=second).data
    assert truth.plot_peaks(x=first, y=second, color="Diameter").data
    result.peaks.to_csv(path=tmp_path / "peaks.csv")
    assert (tmp_path / "peaks.csv").read_text() == result.peaks.to_dataframe().to_csv()
    assert "tables" not in vars(result.record)


def test_matching_against_indexed_records(experiment):
    """Match the same acquisition through array and indexed representations."""
    result = experiment.run(duration=500 * ureg.us, seed=88)
    options = dict(detector="FSC", tolerance=1 * ureg.us)
    truth = result.ground_truth(**options)
    indexed = result.tables.match_ground_truth(**options)
    assert truth.summary() == indexed.summary()
    expected = indexed.population_labels().reindex(result.peaks.to_dataframe().index).fillna("-").to_numpy()
    np.testing.assert_array_equal([label or "-" for label in truth.population_labels()], expected)
    np.testing.assert_array_equal(result.dataset(truth=truth).keys, result.dataset(truth=indexed).keys)


def test_response_grid_on_arrays(experiment):
    """Off-grid points use the direct solver and preserve peak row alignment."""
    from FlowCyPy.response import OpticalResponseTable

    grid = OpticalResponseTable(
        instrument=experiment.cytometer,
        diameter=np.linspace(800, 900, 3) * ureg.nm,
        refractive_index=np.linspace(1.41, 1.44, 3),
        medium=1.33,
        rtol=0.1,
    ).build()
    settings = dict(duration=200 * ureg.us, seed=45, model="optical")
    direct = experiment.run(**settings)
    cached = experiment.run(**settings, response_table=grid)
    assert np.all(direct.events.diameter.m_as("nm") < 800)
    np.testing.assert_allclose(direct.optical.power.magnitude, cached.optical.power.magnitude, atol=0, rtol=1e-10)
    assert "tables" not in vars(cached.record)
