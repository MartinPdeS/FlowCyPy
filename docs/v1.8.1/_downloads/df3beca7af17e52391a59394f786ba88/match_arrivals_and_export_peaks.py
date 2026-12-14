"""
Match individual particles and exchange peak tables
===================================================

Several particles can share a trigger even when the peak finder returns only
one maximum. Use a low threshold with source noise disabled to expose weak
pulses in this example.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from FlowCyPy.io import read_fcs
import matplotlib.pyplot as plt
from FlowCyPy.samples import lipoproteins, vesicles
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.units import ureg

instrument = facs_canto(
    optical_power=200 * ureg.milliwatt,
    threshold=100 * ureg.picovolt,
    include_shot_noise=False,
    include_rin_noise=False,
)
concentration = 5e7 * ureg.particle / ureg.milliliter
exosomes = vesicles.exosome(concentration=concentration)
vldl = lipoproteins.vldl(concentration=concentration)
instrument.fluidics.scatterer_collection.add_population(exosomes, vldl)

record = instrument.run(run_time=400 * ureg.microsecond, random_state=42)

# %%
# Match peaks to simulated arrivals
# ---------------------------------
# Each peak can explain one arrival within its segment and each arrival can
# be used once across overlapping segments. The assignment maximizes the
# number of matches, then minimizes total absolute timing error. The tolerance
# includes any filter delay. Choose it from timing calibration for your system.

truth = record.match_ground_truth(detector="forward", tolerance=0.5 * ureg.microsecond)
print(truth.summary())
print(truth.efficiency())
truth.plot_detection_efficiency()
plt.tight_layout()
plt.show()

# %%
# Inspect possible merges and splits
# ----------------------------------
# Multiple candidates indicate timing ambiguity. Timing alone cannot establish
# whether a pair of physical pulses actually merged. Inspect signed errors in
# seconds and compare the underlying waveforms when interpreting these flags.

print(truth.peaks.query("Candidates > 1"))
print(truth.events.query("Candidates > 1"))
truth.plot_timing_error()
plt.show()

# %%
# Read back the detector table
# ----------------------------
# The FCSBridge dataset stores the measured peak features, without simulated
# population labels. Each row represents a segment and a peak rank. For
# multi-peak locators the ranks are ordered by height within each detector
# and may refer to different particles. Indices are local sample positions.

with TemporaryDirectory() as directory:
    path = Path(directory) / "mixture.FCS"
    record.export_fcs(path=path, cytometer="FACSCanto simulation")
    dataset = read_fcs(path=path)
    measured = dataset.to_dataframe()
    print(measured.head())
    np.testing.assert_array_equal(measured.to_numpy(), record.peaks.get_flattened_dataframe().to_numpy())
