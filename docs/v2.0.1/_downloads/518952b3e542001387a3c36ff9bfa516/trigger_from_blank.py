"""
Set a trigger from a blank
==========================

Acquire a zero-concentration sample with background and noise enabled. Apply its
threshold to a bead acquisition.

Set a voltage threshold four standard deviations above the blank median. Both test
acquisitions last 5 ms. An arrival in a window does not guarantee a resolved peak.
"""

from FlowCyPy.plotting import panels, COLORS as colors
import plotly.graph_objects as go
import numpy as np
from FlowCyPy.units import ureg
from FlowCyPy.systems.bd import facs_canto
from FlowCyPy.samples.beads import microbeads
from FlowCyPy.digital_processing import DigitalProcessing, discriminator, peak_locator

# %%
# Start with the unfiltered detector signal
# -----------------------------------------

instrument = facs_canto(
    optical_power=200 * ureg.mW,
    background_power=0.1 * ureg.nW,
    include_rin_noise=False,
    include_shot_noise=True,
)

instrument.opto_electronics.analog_processing = []  # Bypass the preset analog filters.
collection = instrument.fluidics.scatterer_collection

blank_beads = microbeads(
    name="Beads",
    diameter=100 * ureg.nm,
    refractive_index=1.39,
    concentration=0 * ureg.particle / ureg.mL,  # Keep the optical background without bead arrivals.
)
collection.add_population(blank_beads)

blank = instrument.acquire(run_time=5 * ureg.ms, random_state=12)
control = blank.signal.analog["forward"].m_as("nV")

threshold = np.median(control) + 4 * np.std(control)

validation = instrument.acquire(run_time=5 * ureg.ms, random_state=25)  # Test on a fresh blank.

beads = microbeads(
    name="Beads",
    diameter=75 * ureg.nm,
    refractive_index=1.39,
    concentration=1e7 * ureg.particle / ureg.mL,
)

collection.populations = [beads]

sample = instrument.acquire(run_time=5 * ureg.ms, random_state=44)

# %%
# Identify an empty window and explain why it is different from a missed bead.

figure, (left, right) = panels(rows=1, columns=2)

figure.update_layout(barmode="stack")

for acquisition, label in [(validation, "Blank"), (sample, "75 nm beads")]:
    signal = acquisition.signal.analog["forward"].m_as("nV")
    counts, edges = np.histogram(signal, bins=np.linspace(0, 1, 100))
    left.series(edges, np.r_[counts, counts[-1]], shape="hv", name=label)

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
    occupancy = result.coincidence_statistics()
    empty = occupancy["EmptySegments"]
    right.add(
        go.Bar(
            x=[label],
            y=[empty],
            name="Empty",
            legendgroup="Empty",
            showlegend=label == "Blank",
            marker_color=colors[1],
        )
    )
    right.add(
        go.Bar(
            x=[label],
            y=[occupancy["TriggerSegments"]],
            name="Occupied",
            legendgroup="Occupied",
            showlegend=label == "Blank",
            marker_color=colors[0],
        )
    )

left.reference(axis="x", start=threshold, color=colors[2], dash="dash", name=f"{threshold:.2f} nV")
left.axes(
    yscale="log",
    xlabel="Forward voltage (nV)",
    ylabel="Samples per bin",
    title="Threshold from an independent blank",
)
right.axes(ylabel="Windows in 5 ms", title="Did an arrival fall inside?")

figure.show()
