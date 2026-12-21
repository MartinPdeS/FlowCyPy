"""
Change the trigger without repeating the simulation
===================================================

Acquire once and reprocess the same waveform with two discriminators.

The voltage samples and noise realization stay fixed. Only the trigger setting
changes.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import plotly.graph_objects as go
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator

instrument = facs_canto(
    optical_power=200 * ureg.mW,
    background_power=0.1 * ureg.nW,
    include_rin_noise=False,
    include_shot_noise=True,
)

instrument.opto_electronics.analog_processing = []  # Bypass the preset analog filters.

beads = microbeads(
    name="Beads",
    diameter=75 * ureg.nm,
    refractive_index=1.39,
    concentration=1e8 * ureg.particle / ureg.mL,
)
instrument.fluidics.scatterer_collection.add_population(beads)

acquisition = instrument.acquire(run_time=2 * ureg.ms, random_state=42)
signal = acquisition.signal.analog
time = signal["Time"].m_as("us")

# %%
# Read the two strips on the same time scale. A crossing can shift the start of a window
# as well as remove it.

figure, (left, right) = panels(rows=1, columns=2)

left.series(time[time < 120], signal["forward"].m_as("nV")[time < 120], color=colors[4], width=1)

for row, threshold in enumerate([0.33, 0.5]):
    trigger = discriminator.FixedWindow(
        trigger_channel="forward",
        threshold=threshold * ureg.nV,
        pre_buffer=5,
        post_buffer=60,
        max_triggers=-1,  # Record every trigger.
    )

    global_locator = peak_locator.GlobalPeakLocator(compute_width=False)

    processing = DigitalProcessing(discriminator=trigger, peak_locator=global_locator)

    result = acquisition.process(digital_processing=processing)

    digital = result.signal.digital
    intervals = digital.groupby(level="SegmentID").Time.agg(["min", "max"])
    start = (intervals["min"].to_numpy() * digital.attrs["units"]["Time"]).m_as("us")
    end = (intervals["max"].to_numpy() * digital.attrs["units"]["Time"]).m_as("us")
    left.reference(
        axis="y", start=threshold, color=colors[row], dash="dash", name=f"{threshold} nV"
    )
    right.add(
        go.Bar(
            x=end - start,
            base=start,
            y=np.full(len(start), row),
            width=0.44,
            orientation="h",
            marker_color=colors[row],
            showlegend=False,
        )
    )

    print(threshold, len(start), "windows over 2 ms")

left.axes(xlabel="Time (µs)", ylabel="Signal (nV)", title="One acquisition", xlim=(0, 120))
right.axes(
    xlabel="Time (µs)",
    yticks=[0, 1],
    yticklabels=["0.33 nV", "0.50 nV"],
    title="Retained intervals",
    xlim=(0, 120),
    ylim=(-0.6, 1.6),
)

figure.show()
