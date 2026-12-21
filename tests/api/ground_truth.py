"""Regression cases for arrival matching, FCS storage and repeated acquisitions."""

from FlowCyPy.plotting import panels
import numpy as np
import pandas as pd
import pytest
from FlowCyPy.fluidics import populations
from FlowCyPy.io import read_fcs, write_fcs
from FlowCyPy.opto_electronics import SingleModeFiber
from FlowCyPy.response import OpticalResponseTable
from FlowCyPy.run_record import RunRecord, SignalRecord
from FlowCyPy.samples import lipoproteins
from FlowCyPy.sub_frames.triggered import TriggerDataFrame
from FlowCyPy.sub_frames.peaks import PeakDataFrame
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.units import ureg
from types import SimpleNamespace


def make_record(*, arrivals, windows, indices):
    """Build a synthetic acquisition with microsecond windows and second arrivals."""
    events = pd.DataFrame({"Time": np.array(arrivals) * 1e-6, "Population": ["A", "B", "A"][: len(arrivals)]})
    digital = pd.DataFrame(
        [(segment, time) for segment, samples in windows.items() for time in samples],
        columns=["SegmentID", "Time"],
    ).set_index("SegmentID")
    digital.attrs["units"] = {"Time": ureg.microsecond}
    peaks = PeakDataFrame._construct_from_dict(
        {
            segment: {
                "SSC": {
                    "Index": offsets,
                    "Height": [11 + i for i in range(len(offsets))],
                    "Width": [2] * len(offsets),
                }
            }
            for segment, offsets in indices.items()
        }
    )
    return RunRecord(
        run_time=1 * ureg.second,
        event_collection=SimpleNamespace(get_concatenated_dataframe=lambda: events),
        signal=SignalRecord(digital=digital),
        peaks=peaks,
    )


def test_global_assignment_and_population_errors():
    """A greedy nearest match at 3 would strand the peak at 5."""
    record = make_record(arrivals=[1, 4, 12], windows={6: [0, 3, 5, 9]}, indices={6: [1, 2, 3, -1]})
    truth = record.match_ground_truth(detector="SSC", tolerance=2.1 * ureg.microsecond)
    assert truth.summary() == dict(
        Arrivals=3,
        Captured=2,
        Matched=2,
        Missed=1,
        FalsePeaks=1,
        MergeCandidates=1,
        SplitCandidates=1,
        Recall=2 / 3,
        Precision=2 / 3,
    )
    np.testing.assert_allclose(truth.events["TimingError"][:2], [2e-6, 1e-6])
    np.testing.assert_allclose(truth.amplitude_bias(expected_heights=pd.Series([10, 14])), [1, -2])
    labels = pd.Series(["B", "B", "A"], index=truth.peaks.index)
    matrix = truth.confusion_matrix(predictions=labels)
    assert matrix.loc["A", "B"] == matrix.loc["A", "<missed>"] == matrix.loc["<false peak>", "A"] == 1
    assert truth.efficiency().loc["A", "Recall"] == 0.5
    assert truth.efficiency().loc["A", "Matched"] == 1
    grouped = truth.efficiency(by="Time", bins=[0, 6e-6, 15e-6])
    assert grouped["Matched"].tolist() == [2, 0]
    truth.plot_confusion_matrix(predictions=labels)
    truth.plot_detection_efficiency()
    truth.plot_coincidence_matrix()
    truth.plot_timing_error()



@pytest.mark.parametrize("windows", [{5: [0, 5], 2: [2, 3]}, {5: [2, 3], 2: [0, 5]}])
def test_overlapping_windows(windows):
    """Capture honors input order and a duplicated pulse cannot count twice."""
    record = make_record(arrivals=[2, 3, 5], windows=windows, indices={5: [0], 2: [0]})
    assert record.annotate_detected_events()["TriggerID"].tolist()[:2] == [5, 5]
    truth = record.match_ground_truth(detector="SSC", tolerance=3 * ureg.microsecond)
    assert truth.summary()["Matched"] == 2
    assert truth.peaks["EventID"].is_unique
    assert truth.events["Detected"].all()


def test_no_peaks_or_arrivals():
    """Empty acquisitions preserve misses and false peaks."""
    record = make_record(arrivals=[2], windows={}, indices={})
    record.signal.digital = None
    record.peaks = None
    assert record.match_ground_truth(detector="SSC", tolerance=0 * ureg.s).summary()["Missed"] == 1
    record = make_record(arrivals=[], windows={8: [4]}, indices={8: [0]})
    assert record.match_ground_truth(detector="SSC", tolerance=0 * ureg.s).summary()["FalsePeaks"] == 1
    with pytest.raises(ValueError):
        record.match_ground_truth(detector="SSC", tolerance=-1 * ureg.s)


def test_fcs_round_trip(tmp_path):
    """Keep local indices, widths and peak identifiers through FCSBridge."""
    record = make_record(arrivals=[2], windows={8: [1, 2]}, indices={8: [1, -1]})
    path = tmp_path / "events.FCS"
    record.export_fcs(path=path, cytometer="Virtual", version="3.2")
    dataset = read_fcs(path=path)
    assert dataset.to_dataframe().iloc[0].to_dict() == {
        "SegmentID": 8,
        "PeakID": 0,
        "SSC-H": 11,
        "SSC-W": 2,
        "SSC-I": 1,
    }
    assert len(dataset.to_dataframe()) == 1
    write_fcs(path=tmp_path / "legacy.fcs", data=dataset, version="3.1")
    np.testing.assert_array_equal(read_fcs(path=tmp_path / "legacy.fcs").events, dataset.events)
    write_fcs(path=tmp_path / "copy.fcs", data=dataset, version="3.2", preserve_dtype=True)
    pd.testing.assert_frame_equal(read_fcs(path=tmp_path / "copy.fcs").to_dataframe(), dataset.to_dataframe())


def test_optical_response_and_batches(tmp_path):
    """Compare held-out off-axis scattering and exact fallback to direct PyMieSim."""
    instrument = facs_canto(include_shot_noise=False, include_rin_noise=False, threshold=5 * ureg.picovolt)
    sample = lipoproteins.vldl(concentration=5e7 * ureg.particle / ureg.milliliter)
    instrument.fluidics.scatterer_collection.add_population(sample)
    table = OpticalResponseTable(
        instrument=instrument,
        diameter=np.linspace(50, 60, 11) * ureg.nm,
        refractive_index=np.linspace(1.43, 1.46, 7),
        rtol=0.01,
    ).build(refinements=1)
    assert table.validate().max() < 0.01
    table.save(path=tmp_path / "response.npz")
    table = OpticalResponseTable.load(instrument=instrument, path=tmp_path / "response.npz")
    duration = 400 * ureg.microsecond
    direct = instrument.acquire(run_time=duration, random_state=42).event_collection[0]
    approximate = instrument.acquire(
        run_time=duration, random_state=42, response_table=table
    ).event_collection[0]
    outside = direct["Diameter"].m_as("nm") < 50
    assert outside.any() and not outside.all()
    for channel in ("forward", "side"):
        expected = direct[channel].m_as("W")
        actual = approximate[channel].m_as("W")
        np.testing.assert_allclose(actual, expected, rtol=0.01, atol=0)
        np.testing.assert_array_equal(actual[outside], expected[outside])
        assert (actual != expected).any()
    processed = instrument.run(run_time=duration, random_state=42, response_table=table)
    assert processed.peaks is not None
    replay = processed.locate_peaks(peak_locator=processed.digital_processing.peak_locator)
    pd.testing.assert_frame_equal(replay.peaks, processed.peaks)
    batches = list(
        instrument.stream(
            run_time=duration * 1.5, chunk_duration=duration, random_state=6, response_table=table
        )
    )
    np.testing.assert_allclose([record.run_time.m_as("us") for record in batches], [400, 200])


def test_core_shell_coupling():
    """Equal core and shell indices reproduce a homogeneous sphere of outer diameter."""
    instrument = facs_canto()
    sample = populations.CoreShellPopulation(
        name="Coated",
        concentration=5e7 * ureg.particle / ureg.mL,
        medium_refractive_index=1.33,
        core_diameter=100 * ureg.nm,
        shell_thickness=20 * ureg.nm,
        core_refractive_index=1.45,
        shell_refractive_index=1.45,
    )
    instrument.fluidics.scatterer_collection.add_population(sample)
    coated = instrument.acquire(run_time=200 * ureg.microsecond, random_state=23).event_collection[0]
    reference = facs_canto()
    sphere = populations.SpherePopulation(
        name="Homogeneous",
        concentration=5e7 * ureg.particle / ureg.mL,
        medium_refractive_index=1.33,
        diameter=140 * ureg.nm,
        refractive_index=1.45,
    )
    reference.fluidics.scatterer_collection.add_population(sphere)
    bare = reference.acquire(run_time=200 * ureg.microsecond, random_state=23).event_collection[0]
    assert len(bare) > 0
    for channel in ("forward", "side"):
        assert np.all(coated[channel].m_as("W") > 0)
        np.testing.assert_allclose(coated[channel].m_as("W"), bare[channel].m_as("W"), rtol=1e-8, atol=0)


def test_closest_peak_wins_in_overlapping_segments():
    """Only one of two candidate peaks can resolve a single arrival."""
    record = make_record(arrivals=[3], windows={6: [0, 2, 4], 9: [1, 3, 5]}, indices={6: [1], 9: [1]})
    truth = record.match_ground_truth(detector="SSC", tolerance=2 * ureg.us)
    assert truth.events.loc[0, "TriggerID"] == 6
    assert truth.events.loc[0, "SegmentID"] == 9
    assert truth.summary()["FalsePeaks"] == 1
    assert truth.peaks.loc[(9, 0), "TimingError"] == 0


def test_window_assignment_against_exhaustive_search():
    """Check first-match priority with unsorted, nested, empty and shared endpoints."""
    generator = np.random.default_rng(42)
    arrivals = generator.integers(0, 300, size=600)
    starts = generator.integers(0, 300, size=100)
    for lower in (starts, np.sort(starts)):
        upper = lower + generator.integers(0, 12, size=len(lower))
        windows = {i: [a, b] for i, (a, b) in enumerate(zip(lower, upper, strict=True))}
        windows[100] = [np.nan, np.nan]
        record = make_record(arrivals=[], windows=windows, indices={})
        events = pd.DataFrame({"Time": arrivals * 1e-6, "Population": "A"})
        record.event_collection.get_concatenated_dataframe = lambda: events
        expected = [next((i for i, (a, b) in windows.items() if a <= t <= b), -1) for t in arrivals]
        np.testing.assert_array_equal(record.annotate_detected_events()["TriggerID"].fillna(-1), expected)


def test_single_arrival_labels_count_overlapping_windows():
    """An arrival assigned to the first trigger still occupies the next window."""
    record = make_record(arrivals=[1, 3], windows={0: [0, 1, 2], 1: [1, 2, 3]}, indices={0: [1], 1: [2]})
    truth = record.match_ground_truth(detector="SSC", tolerance=0 * ureg.us)
    assert truth.peaks["WindowArrivals"].tolist() == [1, 2]
    labels = truth.population_labels()
    assert labels.loc[(0, 0)] == "A"
    assert pd.isna(labels.loc[(1, 0)])


def test_detector_height_scatter_alignment_and_labels():
    """Align missing ranks and shuffled labels, excluding padded peak slots."""
    record = make_record(arrivals=[], windows={0: [0]}, indices={0: [0]})
    record.peaks = PeakDataFrame._construct_from_dict(
        {
            1: {
                "FSC": {"Height": [1, 2, 3], "Index": [0, 1, 2]},
                "SSC": {"Height": [10, 20, -1], "Index": [0, 1, -1]},
            },
            2: {"FSC": {"Height": [4], "Index": [0]}},
        }
    )
    labels = pd.Series(
        ["B", "A"], index=pd.MultiIndex.from_tuples([(1, 1), (1, 0)], names=["SegmentID", "PeakID"])
    )
    figure = record.plot_peaks(x="FSC", y="SSC", labels=labels)
    assert figure.layout.xaxis2.title.text == "FSC height (ADC counts)"
    traces = list(figure.select_traces(selector={"type": "scatter"}))
    assert [list(zip(trace.x, trace.y)) for trace in traces] == [[(1, 10)], [(2, 20)]]
    assert (
        sum(
            sum(bar.y)
            for bar in figure.select_traces(selector={"type": "bar"})
            if bar.orientation == "v"
        )
        == 2
    )
    assert (
        sum(
            sum(bar.x)
            for bar in figure.select_traces(selector={"type": "bar"})
            if bar.orientation == "h"
        )
        == 2
    )
    figure = record.plot_peaks(x="FSC", y="SSC", labels=labels.iloc[:1], show_marginals=False)
    assert [trace.name for trace in figure.data] == ["B (1)", "Unassigned (1)"]

    with pytest.raises(ValueError, match="unique"):
        record.plot_peaks(x="FSC", y="SSC", labels=pd.concat([labels, labels]))


def test_peak_scatter_clips_by_key_and_reuses_axes():
    """Different tails must remove whole pairs rather than shift their ranks."""
    record = make_record(arrivals=[], windows={0: [0]}, indices={0: [0]})
    record.peaks = PeakDataFrame._construct_from_dict(
        {
            0: {"FSC": {"Height": [1, 2, 99]}, "SSC": {"Height": [99, 20, 30]}},
        }
    )
    figure, (left, right) = panels()
    assert record.plot_peaks(x="FSC", y="SSC", panel=right, clip_data=50) is figure
    assert len(figure.data) == 1
    assert figure.data[0].xaxis == "x2"
    assert list(zip(figure.data[0].x, figure.data[0].y)) == [(2, 20)]


def test_truth_plot_keeps_unassigned_points_and_event_units():
    """Numeric event colors and labels use the same unambiguous matches."""
    record = make_record(arrivals=[1, 3], windows={0: [0, 1, 2], 1: [1, 2, 3]}, indices={0: [1], 1: [2]})
    truth = record.match_ground_truth(detector="SSC", tolerance=0 * ureg.us)
    truth.events["Diameter"] = [90, 110]
    truth.events.attrs["units"] = {"Diameter": ureg.nm}
    figure = truth.plot_peaks(x="SSC", y=("SSC", "Width"), color="Diameter", marginals=False)
    matched, unassigned = figure.data
    assert list(matched.marker.color) == [90]
    assert figure.layout.coloraxis.colorbar.title.text == "Diameter [nm]"
    assert list(unassigned.customdata[0]) == [1, 0]
    assert unassigned.name == "Unassigned (1)"
    assert len(truth.plot_coincidence_matrix().data) == 1
    assert len(truth.plot_detection_efficiency().data) == 2
    assert len(truth.plot_timing_error().data) == 1
    assert (
        truth.plot_confusion_matrix(predictions=truth.population_labels().fillna("Unknown")).data[0].type
        == "heatmap"
    )


def test_log_marginals_keep_extremes_and_nonpositive_filtering():
    """The marginal totals include both endpoints and only positive pairs."""
    record = make_record(arrivals=[], windows={0: [0]}, indices={0: [0]})
    record.peaks = PeakDataFrame._construct_from_dict(
        {0: {"FSC": {"Height": [-1, 0.3, 83.1]}, "SSC": {"Height": [5, 0.7, 99.9]}}}
    )
    figure = record.plot_peaks(x="FSC", y="SSC", scale="log")
    top, side, points = figure.data
    assert sum(top.y) == sum(side.x) == len(points.x) == 2
    assert list(points.customdata[:, 1]) == [1, 2]


def test_digital_timeline_preserves_gaps_and_original_units():
    """Separate windows with NaN breaks and retain the original time metadata."""
    record = make_record(arrivals=[], windows={0: [0, 1], 1: [8, 9]}, indices={0: [1], 1: [1]})
    digital = TriggerDataFrame(record.signal.digital)
    digital.attrs["units"] = {"Time": ureg.us}
    digital["SSC"] = [1, 2, 3, 4]
    record.signal.digital = digital
    record.opto_electronics = SimpleNamespace(detectors=[SimpleNamespace(name="SSC")])
    figure = record.plot_digital(show_arrivals=False)
    np.testing.assert_allclose(figure.data[0].x, [0, 1, np.nan, 8, 9])
    np.testing.assert_allclose(figure.data[0].y, [1, 2, np.nan, 3, 4])
    assert digital.attrs["units"]["Time"] == ureg.us


@pytest.mark.parametrize("mode", ["LP11b", "LP21", "HG00", "LG01"])
def test_mode_response_cache(mode):
    """Changing only the mode or orientation invalidates the response."""
    instrument = facs_canto(include_shot_noise=False, include_rin_noise=False)
    optics = instrument.opto_electronics
    settings = dict(name="SSC", direction="side", numerical_aperture=0.25)
    original = SingleModeFiber(mode=mode, **settings)
    optics.detectors = [original]
    table = OpticalResponseTable(
        instrument=instrument,
        diameter=np.array([100, 120]) * ureg.nm,
        refractive_index=np.array([1.45, 1.48]),
    ).build()
    assert np.isfinite(table.validate()).all()
    replacement = SingleModeFiber(mode="LP11a", **settings)
    optics.detectors = [replacement]
    with pytest.raises(ValueError, match="current optical configuration"):
        table.apply(event_collection=[], optics=optics)
