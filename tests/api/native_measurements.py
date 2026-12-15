import numpy as np
import pytest
from FlowCyPy.event_collection import EventCollection
from FlowCyPy.fluidics.population_events import PopulationEvents
from FlowCyPy.response import sphere_power
from FlowCyPy.run_record import RunRecord, SignalRecord
from FlowCyPy.sub_frames.events import EventDataFrame
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.units import ureg


def test_isolated_analog_peaks():
    """Exclude neighbors across populations and incomplete boundary windows."""
    events = EventCollection()
    for name, times in (("A", [1, 10, 20]), ("B", [5, 11, 29])):
        frame = EventDataFrame(index=range(len(times)))
        frame.set_column("Time", np.array(times) * ureg.us)
        events.append(
            PopulationEvents(
                dataframe=frame,
                name=name,
                population=None,
                sampling_method=None,
                scatterer_type="SpherePopulation",
                metadata={},
            )
        )
    samples = np.zeros(30)
    samples[[0, 6, 11, 19, 28]] = [20, 3, 5, 4, 20]
    signal = SignalRecord(analog={"Time": np.arange(30) * ureg.us, "side": samples * ureg.nV})
    record = RunRecord(run_time=30 * ureg.us, event_collection=events, signal=signal)
    settings = dict(detector="side", half_window=1.5 * ureg.us, minimum_separation=2 * ureg.us)
    peaks = record.analog_peaks(**settings)
    np.testing.assert_allclose(peaks["Height"].m_as("nV"), [3, 4])
    np.testing.assert_allclose(peaks["Delay"].m_as("us"), [1, -1])
    filtered = record.analog_peaks(**settings, waveform=2 * samples * ureg.uV)
    np.testing.assert_allclose(filtered["Height"].m_as("uV"), [6, 8])
    with pytest.raises(ValueError, match="time grid"):
        record.analog_peaks(**settings, waveform=samples[:-1] * ureg.nV)
    record.event_collection = EventCollection()
    assert record.analog_peaks(**settings).empty


def test_sphere_power_broadcast():
    """Check length units, broadcast shape and the equal-index coating limit."""
    settings = dict(instrument=facs_canto(), detector="side", refractive_index=1.4)
    power = sphere_power(
        **settings, diameter=np.array([100, 120]) * ureg.nm, medium=np.array([[1.33], [1.35]])
    )
    assert power.shape == (2, 2)
    assert np.all(power.m_as("W") > 0)
    coated = sphere_power(
        **settings, diameter=0.1 * ureg.um, shell_thickness=10 * ureg.nm, shell_index=1.4
    )
    np.testing.assert_allclose(coated.m_as("W"), power[0, 0].m_as("W"), rtol=1e-5, atol=0)
    with pytest.raises(ValueError, match="core diameter"):
        sphere_power(
            **settings, diameter=100 * ureg.nm, shell_thickness=60 * ureg.nm, shell_index=1.4
        )
