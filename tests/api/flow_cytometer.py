from unittest.mock import patch
import plotly.graph_objects as go
import numpy as np
import pytest
from FlowCyPy.fluidics.population_events import PopulationEvents
from FlowCyPy import FlowCytometer
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator
from FlowCyPy.event_collection import EventCollection
from FlowCyPy.fluidics import (
    FlowCell,
    Fluidics,
    ScattererCollection,
    distributions,
    populations,
)
from FlowCyPy.electronics import Amplifier, Digitizer, circuits
from FlowCyPy.optics import Detector, source
from FlowCyPy import Optics, Electronics
from FlowCyPy.optics.collection import Photodiode, PhotonicLantern, SingleModeFiber
from FlowCyPy.run_record import RunRecord
from FlowCyPy.sub_frames.acquisition import AcquisitionDataFrame
from FlowCyPy.sub_frames.events import EventDataFrame
from FlowCyPy.sub_frames.peaks import PeakDataFrame
from FlowCyPy.systems.bd import facs_canto_ii
from FlowCyPy.systems.cytek import aurora, reference as cytek_reference
from FlowCyPy.systems.sony import id7000_488
from FlowCyPy.units import ureg
from tests.api.event_collection import make_population_events

# ----------------- FIXTURES -----------------


@pytest.fixture
def amplifier():
    return Amplifier(
        gain=100 * ureg.volt / ureg.ampere,
        bandwidth=1 * ureg.megahertz,
    )


@pytest.fixture
def digitizer():
    return Digitizer(
        bit_depth=12,
        sampling_rate=5e6 * ureg.hertz,
        use_auto_range=True,
    )


@pytest.fixture
def detector_0():
    return Detector(
        name="default",
        numerical_aperture=1.0,
        phi_angle=90 * ureg.degree,
        responsivity=1 * ureg.ampere / ureg.watt,
    )


@pytest.fixture
def detector_1():
    return Detector(
        name="default_bis",
        numerical_aperture=1.0,
        phi_angle=90 * ureg.degree,
        responsivity=1 * ureg.ampere / ureg.watt,
    )


@pytest.fixture
def flow_cell():
    return FlowCell(
        sample_volume_flow=1 * ureg.microliter / ureg.second,
        sheath_volume_flow=6 * ureg.microliter / ureg.second,
        width=10 * ureg.micrometer,
        height=6 * ureg.micrometer,
    )


@pytest.fixture
def scatterer_collection():
    scatterer_collection = ScattererCollection()

    diameter_distribution = distributions.Normal(
        mean=1.0 * ureg.micrometer,
        standard_deviation=0.1 * ureg.micrometer,
    )

    refractive_index_distribution = distributions.Normal(
        mean=1.5 * ureg.RIU,
        standard_deviation=0.1 * ureg.RIU,
    )

    sampling_method = populations.ExplicitModel()

    sphere_population = populations.SpherePopulation(
        concentration=5e9 * ureg.particle / ureg.milliliter,
        diameter=diameter_distribution,
        refractive_index=refractive_index_distribution,
        medium_refractive_index=1.33 * ureg.RIU,
        name="Default population",
        sampling_method=sampling_method,
    )

    scatterer_collection.add_population(sphere_population)

    return scatterer_collection


@pytest.fixture
def optics(detector_0, detector_1):
    beam = source.Gaussian(
        waist_z=10 * ureg.micrometer,
        waist_y=60 * ureg.micrometer,
        wavelength=1550 * ureg.nanometer,
        optical_power=100e-3 * ureg.watt,
    )

    return Optics(detectors=[detector_0, detector_1], source=beam)


@pytest.fixture
def electronics(amplifier, digitizer):
    return Electronics(amplifier=amplifier, digitizer=digitizer)


@pytest.fixture
def flow_cytometer(scatterer_collection, flow_cell):
    fluidics = Fluidics(
        scatterer_collection=scatterer_collection,
        flow_cell=flow_cell,
    )

    return FlowCytometer(
        fluidics=fluidics,
        background_power=0.01 * ureg.milliwatt,
    )


# ----------------- HELPERS -----------------


def make_run_record_with_peaks() -> RunRecord:
    peak_dataframe = PeakDataFrame._construct_from_dict(
        {
            0: {
                "default": {
                    "Height": [1.0, 2.0],
                    "Area": [10.0, 12.0],
                },
                "default_bis": {
                    "Height": [1.5, 2.5],
                    "Area": [11.0, 13.0],
                },
            }
        }
    )

    return RunRecord(
        run_time=1 * ureg.millisecond,
        event_collection=EventCollection(
            events_list=[
                make_population_events(name="A"),
            ]
        ),
        peaks=peak_dataframe,
    )


def make_short_run_record(flow_cytometer, optics, electronics) -> RunRecord:
    return flow_cytometer.run(
        run_time=0.05 * ureg.millisecond,
        optics=optics,
        electronics=electronics,
        digital_processing=DigitalProcessing(),
        random_state=42,
    )


def test_configured_cytometer_reuses_acquisition_settings(flow_cytometer, optics, electronics):
    trigger = discriminator.DynamicWindow(
        trigger_channel="default",
        threshold="3 sigma",
        max_triggers=-1,
        pre_buffer=20,
        post_buffer=20,
    )
    instrument = FlowCytometer(
        fluidics=flow_cytometer.fluidics,
        optics=optics,
        electronics=electronics,
        digital_processing=DigitalProcessing(discriminator=trigger),
    )
    settings = {"run_time": 0.05 * ureg.millisecond, "random_state": 123}
    acquisition = instrument.acquire(**settings)
    processed = instrument.run(**settings)
    assert acquisition.digital_processing is None
    assert processed.digital_processing is instrument.digital_processing
    np.testing.assert_array_equal(
        acquisition.signal.analog["default"].to("volt").magnitude,
        processed.signal.analog["default"].to("volt").magnitude,
    )


@pytest.mark.parametrize("use_filter", [False, True])
def test_process_thresholds_in_either_order(optics, electronics, use_filter):
    if use_filter:
        electronics.analog_processing = [
            circuits.BaselineRestorationServo(time_constant=100 * ureg.microsecond)
        ]
    waveform = np.zeros(100)
    waveform[20:24] = 2
    waveform[60:64] = 4
    analog = {
        "Time": np.arange(100) / electronics.digitizer.sampling_rate,
        "default": waveform * ureg.volt,
        "default_bis": waveform * ureg.volt,
    }
    acquisition = RunRecord(
        run_time=100 / electronics.digitizer.sampling_rate,
        event_collection=EventCollection(),
        optics=optics,
        electronics=electronics,
    )
    acquisition.signal.analog = AcquisitionDataFrame._construct_from_signal_dict(analog)
    other = AcquisitionDataFrame._construct_from_signal_dict(
        {**analog, "default": waveform * 0 * ureg.volt}
    )
    assert acquisition.signal.analog.raw_data is not other.raw_data

    settings = [
        DigitalProcessing(
            discriminator=discriminator.FixedWindow(
                trigger_channel="default",
                threshold=level * ureg.volt,
                pre_buffer=2,
                post_buffer=5,
                max_triggers=-1,
            ),
            peak_locator=peak_locator.GlobalPeakLocator(),
        )
        for level in (1, 3)
    ]
    low, high = [
        acquisition.process(digital_processing=setting) for setting in settings
    ]
    high_again, low_again = [
        acquisition.process(digital_processing=setting)
        for setting in reversed(settings)
    ]
    assert low.number_of_triggers == 2
    assert high.number_of_triggers == 1
    assert acquisition.signal.digital is None
    assert acquisition.peaks is None
    for record, repeated in ((low, low_again), (high, high_again)):
        assert record.signal.analog.raw_data is low.signal.analog.raw_data
        assert record.signal.digital.equals(repeated.signal.digital)
        assert record.peaks.equals(repeated.peaks)


@pytest.mark.parametrize("override", ["optics", "electronics"])
def test_independent_acquisition_override(flow_cytometer, optics, electronics, override):
    """Use one replacement for a single acquisition and keep both defaults intact."""
    instrument = facs_canto_ii()
    instrument.fluidics = flow_cytometer.fluidics
    defaults = instrument.optics, instrument.electronics
    replacement = optics if override == "optics" else electronics

    record = instrument.acquire(
        run_time=0.05 * ureg.millisecond,
        random_state=123,
        **{override: replacement},
    )

    assert record.optics is (optics if override == "optics" else defaults[0])
    assert record.electronics is (electronics if override == "electronics" else defaults[1])
    assert (instrument.optics, instrument.electronics) == defaults


def test_run_overrides_configured_components(flow_cytometer, optics, electronics):
    instrument = facs_canto_ii()
    instrument.fluidics = flow_cytometer.fluidics
    original_optics = instrument.optics
    processing = DigitalProcessing()
    record = instrument.run(
        run_time=0.05 * ureg.millisecond,
        optics=optics,
        electronics=electronics,
        digital_processing=processing,
        random_state=123,
    )
    assert record.optics is optics
    assert record.electronics is electronics
    assert record.digital_processing is processing
    assert instrument.optics is original_optics
    assert instrument.digital_processing is not processing


@pytest.mark.parametrize("duplicate", [False, True])
def test_acquisition_requires_distinct_detectors(flow_cytometer, optics, electronics, detector_0, duplicate):
    optics.detectors = [detector_0, detector_0] if duplicate else []
    message = "Detector names must be unique" if duplicate else "at least one detector"
    with pytest.raises(ValueError, match=message):
        flow_cytometer.acquire(run_time=1 * ureg.millisecond, optics=optics, electronics=electronics)


def test_cytek_reference_scatter_channels():
    """Keep the original bead study's optical paths and sensitivities paired."""
    instrument = cytek_reference()
    detectors = {detector.name: detector for detector in instrument.optics.detectors}
    forward, side = detectors["FSC"], detectors["SSC"]
    assert forward.phi_angle.m_as("degree") == pytest.approx(0)
    assert forward.numerical_aperture == pytest.approx(0.10)
    assert forward.cache_numerical_aperture == pytest.approx(0.04)
    assert forward.responsivity.m_as("A/W") == pytest.approx(1 / 6)
    assert side.phi_angle.m_as("degree") == pytest.approx(90)
    assert side.numerical_aperture == pytest.approx(1.1)
    assert side.responsivity.m_as("A/W") == pytest.approx(1)


def test_preset_requires_sample():
    with pytest.raises(ValueError, match="at least one population"):
        facs_canto_ii().acquire(run_time=1 * ureg.millisecond)


def test_acquisition_requires_optics(flow_cytometer):
    with pytest.raises(ValueError, match="optics"):
        flow_cytometer.acquire(run_time=1 * ureg.millisecond)


@pytest.mark.parametrize(
    "run_time, exception",
    [(0 * ureg.second, ValueError), (-1 * ureg.second, ValueError), (1, TypeError)],
)
def test_flow_cytometer_rejects_invalid_run_time(
    flow_cytometer,
    optics, electronics,
    run_time,
    exception,
):
    with pytest.raises(exception, match="run_time"):
        flow_cytometer.acquire(run_time=run_time, optics=optics, electronics=electronics)


def test_flow_cytometer_acquisition(flow_cytometer, optics, electronics):
    run_record = make_short_run_record(
        flow_cytometer=flow_cytometer,
        optics=optics,
        electronics=electronics,
    )

    assert run_record.signal.analog["default"].units == ureg.volt
    assert np.std(run_record.signal.analog["default"].magnitude) > 0


def test_explicit_pulses_wrap_with_mixed_units(flow_cytometer, optics, electronics):
    """Check boundary pulses and detector amplitudes against explicit periodic copies."""
    frame = EventDataFrame()
    frame.set_column("Time", [1000, 50000, 99000], unit=ureg.nanosecond)
    frame.set_column("Velocity", [100, 200, 300], unit=ureg.centimeter / ureg.second)
    frame.set_column("default", [2, 3, 5], unit=ureg.microwatt)
    frame.set_column("default_bis", [7, 11, 13], unit=ureg.nanowatt)
    events = PopulationEvents(
        dataframe=frame,
        population=object(),
        sampling_method=populations.ExplicitModel(),
        name="boundary events",
        scatterer_type="Sphere",
        metadata={},
    )
    sample_times = np.arange(100) * ureg.microsecond
    signals = {
        "Time": sample_times,
        "default": np.ones(100) * ureg.nanowatt,
        "default_bis": np.ones(100) * ureg.nanowatt,
    }
    flow_cytometer._add_explicit_model_signals(
        event_collection=EventCollection(events_list=[events]),
        signal_dict=signals,
        optics=optics,
    )

    for detector in optics.detectors:
        expected = optics.source.generate_pulses(
            velocities=np.array([3, 1, 2, 3, 1]) * ureg.meter / ureg.second,
            pulse_centers=np.array([-1, 1, 50, 99, 101]) * ureg.microsecond,
            pulse_amplitudes=events.get_quantity(detector.name)[[2, 0, 1, 2, 0]].to(
                "watt"
            ),
            time_array=sample_times.to("second"),
            base_level=1 * ureg.nanowatt,
        )
        assert signals[detector.name].shape == sample_times.shape
        np.testing.assert_allclose(
            signals[detector.name].magnitude, expected.to("nanowatt").magnitude
        )


def test_sphere_coupling_accepts_scaled_refractive_index_units(
    flow_cytometer, optics, electronics
):
    """The same refractive indices in milli-RIU yield the same coupled powers."""
    events = flow_cytometer.fluidics.generate_event_collection(
        run_time=0.01 * ureg.millisecond,
        sampling_rate=electronics.digitizer.sampling_rate,
        random_state=123,
    )
    scaled = events.convert_units(
        column_units={
            "RefractiveIndex": "milliRIU",
            "MediumRefractiveIndex": "milliRIU",
        },
        inplace=False,
    )
    for collection in (events, scaled):
        optics.add_coupling_to_dataframe(event_collection=collection)
    for detector in optics.detectors:
        expected = events[0].get_quantity(detector.name).to("watt")
        assert expected.size > 0
        np.testing.assert_allclose(
            scaled[0].get_quantity(detector.name).m_as("watt"),
            expected.magnitude,
            rtol=1e-10,
            atol=0,
        )


def test_flow_cytometer_multiple_detectors(flow_cytometer, optics, electronics):
    run_record = make_short_run_record(
        flow_cytometer=flow_cytometer,
        optics=optics,
        electronics=electronics,
    )

    detector_0_signal = run_record.signal.analog["default"]
    detector_1_signal = run_record.signal.analog["default_bis"]

    assert not np.all(detector_0_signal == 0 * ureg.volt)
    assert not np.all(detector_1_signal == 0 * ureg.volt)


def test_gamma_and_explicit_models_complete_acquisition(flow_cytometer, optics, electronics):
    explicit_record = flow_cytometer.acquire(
        0.05 * ureg.millisecond, optics, electronics, random_state=123
    )

    gamma_population = populations.SpherePopulation(
        name="Gamma population",
        concentration=5e9 * ureg.particle / ureg.milliliter,
        diameter=distributions.Delta(1 * ureg.micrometer),
        refractive_index=distributions.Delta(1.5 * ureg.RIU),
        medium_refractive_index=1.33 * ureg.RIU,
        sampling_method=populations.GammaModel(number_of_samples=250),
    )
    gamma_instrument = FlowCytometer(
        fluidics=Fluidics(
            flow_cell=flow_cytometer.fluidics.flow_cell,
            scatterer_collection=ScattererCollection(populations=[gamma_population]),
        ),
        optics=optics,
        electronics=electronics,
    )
    gamma_record = gamma_instrument.acquire(0.05 * ureg.millisecond, random_state=123)

    for record in (explicit_record, gamma_record):
        signal = record.signal.analog["default"].to("volt").magnitude
        assert signal.size > 0
        assert np.all(np.isfinite(signal))
        assert np.std(signal) > 0

    gamma_events = gamma_record.event_collection[0]
    assert gamma_events.metadata["ExpectedNumberOfParticles"] > 0
    assert "ParticleTrace" in gamma_events.metadata


def test_analog_plot_displays_each_acquired_channel(flow_cytometer, optics, electronics):
    """Each detector axis shows its acquired voltages on the acquisition time grid."""
    record = make_short_run_record(flow_cytometer, optics, electronics)
    analog = record.signal.analog
    time = analog["Time"]
    voltages = {name: analog[name] for name in record.detector_names}

    with patch.object(go.Figure, "show") as show:
        figure = record.plot_analog(include_scatterer=False)
    show.assert_not_called()
    unit = max(abs(value).max() for value in voltages.values()).to_compact().units
    for name, trace in zip(record.detector_names, figure.data, strict=True):
        assert name == trace.name
        np.testing.assert_allclose(trace.x, time.m_as(time.max().to_compact().units))
        np.testing.assert_allclose(trace.y, voltages[name].m_as(unit))
    assert (
        record.plot_analog(detectors=record.detector_names[:1], show_arrivals=False).data[0].name
        == record.detector_names[0]
    )


def test_run_reports_maximum_of_each_digitized_segment(
    flow_cytometer, optics, electronics
):
    """Verify every reported peak against the recorded ADC samples for that channel."""
    electronics.analog_processing = [
        circuits.BaselineRestorationServo(time_constant=10 * ureg.microsecond),
        circuits.BesselLowPass(cutoff_frequency=1 * ureg.megahertz, order=4, gain=2),
    ]
    record = flow_cytometer.run(
        run_time=0.05 * ureg.millisecond,
        optics=optics,
        electronics=electronics,
        digital_processing=DigitalProcessing(
            discriminator=discriminator.DynamicWindow(
                trigger_channel="default", threshold="1 sigma",
                pre_buffer=4, post_buffer=4, max_triggers=-1,
            ),
            peak_locator=peak_locator.GlobalPeakLocator(),
        ),
        random_state=42,
    )

    assert record.number_of_triggers > 0
    assert record.signal.digital["default"].nunique() > 1
    assert len(record.peaks) == record.number_of_triggers * len(record.detector_names)
    for segment_id, segment in record.signal.digital.groupby(level="SegmentID"):
        for detector in record.detector_names:
            samples = segment[detector].to_numpy()
            peak = record.peaks.loc[(detector, segment_id, 0)]
            assert samples.min() >= 0
            assert samples.max() < 2**electronics.digitizer.bit_depth
            assert peak["Height"] == samples.max()
            assert peak["Index"] == np.argmax(samples)


def test_run_record_plot_peak_hist_returns_figure():
    run_record = make_run_record_with_peaks()

    figure = run_record.plot_peaks(
        x=("default", "Height"),
    )

    assert isinstance(figure, go.Figure)


def test_run_record_plot_peak_hist_applies_event_style_options(tmp_path):
    run_record = make_run_record_with_peaks()

    output_path = tmp_path / "peak_hist.html"

    figure = run_record.plot_peaks(
        x=("default", "Height"),
        xscale="log",
        yscale="linear",
        figure_size=(7, 5),
        title="Custom Peak Hist",
        xlabel="Custom Peak X",
        ylabel="Custom Peak Y",
        save_as=str(output_path),
    )

    axes = figure.layout

    assert (figure.layout.width / 100, figure.layout.height / 100) == pytest.approx((7.0, 5.0))
    assert axes.title.text == "Custom Peak Hist"
    assert axes.xaxis.title.text == "Custom Peak X"
    assert axes.yaxis.title.text == "Custom Peak Y"
    assert axes.xaxis.type == "log"
    assert axes.yaxis.type == "linear"
    assert output_path.exists()
    assert output_path.stat().st_size > 0


def test_run_record_plot_peak_hist_savefig_can_be_mocked(tmp_path):
    run_record = make_run_record_with_peaks()

    output_path = tmp_path / "mocked_peak_hist.html"

    with patch.object(go.Figure, "write_html", autospec=True) as mocked_savefig:
        figure = run_record.plot_peaks(
            x=("default", "Height"),
            save_as=str(output_path),
        )

    mocked_savefig.assert_called_once()
    assert mocked_savefig.call_args.args[0] is figure
    assert mocked_savefig.call_args.args[1] == str(output_path)
    assert not output_path.exists()


def test_run_record_plot_peak_2d_returns_figure():
    run_record = make_run_record_with_peaks()

    figure = run_record.plot_peaks(
        x=("default", "Height"),
        y=("default_bis", "Height"),
        plot_type="scatter",
    )

    assert isinstance(figure, go.Figure)


def test_run_record_plot_peak_2d_has_marginals_by_default():
    run_record = make_run_record_with_peaks()

    figure = run_record.plot_peaks(
        x=("default", "Height"),
        y=("default_bis", "Height"),
    )

    assert figure.layout.xaxis2.title.text.startswith("default | Height")
    assert figure.layout.yaxis2.title.text.startswith("default_bis | Height")
    assert not figure.layout.xaxis.visible
    assert not figure.layout.yaxis3.visible
    assert len(list(figure.select_traces(selector={"type":"bar"})))==2


if __name__ == "__main__":
    pytest.main(["-W", "error", __file__])


def test_preset_uses_live_optics_and_sample(scatterer_collection):
    """Use modified sampling settings on every acquisition and isolate samples."""
    first = facs_canto_ii()
    other = facs_canto_ii()
    first.fluidics.scatterer_collection.add_population(*scatterer_collection.populations)
    optics = first.optics
    electronics = first.electronics
    electronics.digitizer.sampling_rate = 5 * ureg.megahertz
    assert isinstance(first, FlowCytometer)
    assert first.optics is optics
    assert first.electronics is electronics
    assert not hasattr(optics, "digitizer")
    assert not hasattr(electronics, "source")
    assert other.electronics.digitizer.sampling_rate == 10 * ureg.megahertz
    assert not other.fluidics.scatterer_collection.populations
    record = first.run(run_time=0.05 * ureg.millisecond, random_state=123)
    times = record.signal.analog["Time"].to("second").magnitude
    np.testing.assert_allclose(np.diff(times), 1 / 5e6)


@pytest.mark.parametrize(
    ("factory", "wavelength_nm", "names", "apertures"),
    [
        (facs_canto_ii, 488, ["SSC", "FSC"], [1.2, 0.18]),
        (aurora, 405, ["SSC", "FSC"], [1.2, 0.16]),
        (id7000_488, 488, ["FSC"], [0.18]),
    ],
)
def test_rosettax_scattering_geometry(factory, wavelength_nm, names, apertures):
    """Match catalog wavelengths and collection cones and trigger on a modeled channel."""
    system = factory()
    optics = system.optics
    assert optics.source.wavelength.to("nm").magnitude == pytest.approx(wavelength_nm)
    assert [d.name for d in optics.detectors] == names
    assert [d.numerical_aperture for d in optics.detectors] == pytest.approx(apertures)
    assert system.digital_processing.discriminator.trigger_channel == names[0]


def test_plotly_projection_modes_and_html(tmp_path):
    """Cover native projections, WebGL selection, log clipping and offline exports."""
    record = make_run_record_with_peaks()
    x = ("default", "Height")
    y = ("default_bis", "Height")
    z = ("default", "Area")
    figure = record.plot_peaks(x=x, y=y, z=z)
    assert figure.data[0].type == "scatter3d"
    assert list(figure.data[0].z) == [10, 12]
    assert record.plot_peaks(x=x, y=y, plot_type="density").data[-1].type == "histogram2d"
    with pytest.raises(ValueError, match="tolerance"):
        record.plot_peaks(x=x, y=y, color="Population")
    path = tmp_path / "scatter.html"
    record.plot_peaks(x="default", y="default_bis", save_as=path)
    assert "Plotly.newPlot" in path.read_text(encoding="utf-8")
    values = np.arange(3000)
    record.peaks = PeakDataFrame._construct_from_dict(
        {0: {"a": {"Height": values}, "b": {"Height": values[::-1]}}}
    )
    figure = record.plot_peaks(x="a", y="b", marginals=False)
    assert figure.data[0].type == "scattergl"
    np.testing.assert_array_equal(figure.data[0].y, values[::-1])


@pytest.mark.parametrize("direction", ["forward", "side"])
def test_mode_power_budget(flow_cytometer, optics, electronics, direction):
    """Compare modal powers with a co-located integrating photodiode."""
    settings = dict(direction=direction, numerical_aperture=0.3, sampling=1024)
    diode = Photodiode(name="total", **settings)
    fiber = SingleModeFiber(name="fiber", **settings)
    lantern = PhotonicLantern(name="ports", modes=["LP01", "LP11a", "LP11b"], **settings)
    optics.detectors = [diode, fiber, *lantern]
    events = flow_cytometer.fluidics.generate_event_collection(
        run_time=0.01 * ureg.millisecond,
        sampling_rate=electronics.digitizer.sampling_rate,
        random_state=123,
    )
    optics.add_coupling_to_dataframe(event_collection=events)
    total, fundamental, *ports = [
        events[0].get_quantity(detector.name).m_as("W")
        for detector in optics.detectors
    ]
    assert total.size > 0
    assert np.all(total > 0)
    np.testing.assert_allclose(fundamental, ports[0], rtol=1e-12, atol=0)
    assert np.all(np.array(ports) >= 0)
    assert np.all(np.sum(ports, axis=0) <= total)
    if direction == "side":
        assert np.max(np.abs(ports[1] - ports[2]) / total) > 0.01
    else:
        # Odd modes cancel for centered forward scatter up to mesh error.
        assert np.max((ports[1] + ports[2]) / total) < 1e-5


@pytest.mark.parametrize("modes", [[], ["LP00"], ["LP01b"], ["LP11", "LP11a"], ["LP11xxx"], ["LP01", "HG00"]])
def test_invalid_lantern(modes):
    """Reject ambiguous, repeated or invalid modes before native evaluation."""
    with pytest.raises(ValueError):
        PhotonicLantern(name="side", modes=modes, direction="side", numerical_aperture=0.25)


def test_gaussian_power_integral(optics):
    """Integrate peak-field irradiance over the asymmetric focal plane."""
    beam = optics.source
    y, z = np.meshgrid(np.linspace(-300, 300, 121), np.linspace(-50, 50, 121))
    field = beam.get_amplitude_signal(
        x=np.zeros(y.size) * ureg.um,
        y=y.ravel() * ureg.um,
        z=z.ravel() * ureg.um,
    ).m_as("V/m")
    impedance = 376.730313
    pixel_area = (600e-6 / 120) * (100e-6 / 120)
    power = np.sum(field**2) * pixel_area / (2 * impedance)
    assert power == pytest.approx(beam.optical_power.m_as("W"), rel=1e-4)


def test_four_channel_acquisition(flow_cytometer, optics, electronics):
    """Carry a masked forward detector and three side ports through electronics."""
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
    optics.detectors = [forward, *side]
    record = flow_cytometer.acquire(
        run_time=0.05 * ureg.millisecond,
        optics=optics,
        electronics=electronics,
        random_state=123,
    )
    for name in ("FSC", "SSC.LP01", "SSC.LP11a", "SSC.LP11b"):
        voltage = record.signal.analog[name].m_as("V")
        assert voltage.size > 0
        assert np.all(np.isfinite(voltage))
