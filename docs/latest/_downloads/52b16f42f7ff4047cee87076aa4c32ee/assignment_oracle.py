"""
Verify one-to-one matching in ambiguous windows
===============================================

Use a small hand-labeled set of arrival and peak times, including duplicate
candidates, missed events and false peaks.

A nearest-first assignment would spend the 4 µs arrival on the 3 µs peak and strand
the 5 µs peak. The test uses a hand-built segment with four sample times.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import numpy as np
import pandas as pd
from FlowCyPy.units import ureg
from types import SimpleNamespace
from FlowCyPy.run_record import RunRecord, SignalRecord
from FlowCyPy.sub_frames.peaks import PeakDataFrame


events = pd.DataFrame({"Time": np.array([1.0, 4.0, 12.0]) * 1e-6, "Population": ["A", "B", "A"]})
collection = SimpleNamespace(get_concatenated_dataframe=events.copy)

digital = pd.DataFrame({"Time": [0.0, 3.0, 5.0, 9.0]}, index=pd.Index([6] * 4, name="SegmentID"))
digital.attrs["units"] = {"Time": ureg.us}

peaks = PeakDataFrame._construct_from_dict({6: {"SSC": {"Index": [1, 2, 3], "Height": [10, 20, 30]}}})
signal = SignalRecord(digital=digital)

record = RunRecord(run_time=15 * ureg.us, event_collection=collection, signal=signal, peaks=peaks)

truth = record.match_ground_truth(detector="SSC", tolerance=2.1 * ureg.us)
summary = truth.summary()
assert summary["Matched"] == 2 and summary["FalsePeaks"] == summary["Missed"] == 1
np.testing.assert_allclose(truth.events.TimingError[:2], [2e-6, 1e-6])

print(summary)

# %%
# Check maximum match count, total timing error and the absence of duplicate assignments.

figure, (axis,) = panels(rows=1, columns=1)

axis.series([1, 4, 12], [1] * 3, mode="markers", size=12.8)
axis.series([3, 5, 9], [0] * 3, mode="markers", color=colors[1], symbol="square", size=12.8)

for start, stop in [(1, 3), (4, 5)]:
    axis.series([start, stop], [1, 0], color=colors[0], width=2)

axis.series([4, 3], [1, 0], name="Rejected candidate", color=colors[4], dash="dash")
axis.axes(
    yticks=[0, 1],
    yticklabels=["Peaks", "Arrivals"],
    ylim=(-0.4, 1.4),
    xlabel="Time (µs)",
    title="Two matches, one missed arrival and one unmatched peak",
)

figure.show()
