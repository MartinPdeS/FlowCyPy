.. _cytometer:

Flow cytometer
==============

Predefined systems return a configured :class:`~FlowCyPy.flow_cytometer.FlowCytometer`.
After adding a sample, run all configured stages with the instrument's current settings.

.. code-block:: python

   result = instrument.run(run_time=1 * ureg.millisecond, random_state=42)

To compare trigger settings on the same particle events and noise, acquire once
and process the returned record with each digital processing configuration:

.. code-block:: python

   acquisition = instrument.acquire(run_time=1 * ureg.millisecond, random_state=42)
   low = acquisition.process(digital_processing=low_threshold_processing)
   high = acquisition.process(digital_processing=high_threshold_processing)

Each result has its own triggered segments and peaks. The first processing call
applies the analog circuits, and subsequent calls reuse the filtered waveform.

Plot detected peak heights
--------------------------

For a run with forward and side detectors, pass their names to plot the
detected heights in ADC counts. The histograms show the same pairs as the
scatter plot. Hover over a point to see its window and peak rank. Click a
legend entry to hide or restore a group in all three views.

.. code-block:: python

   result.plot_peaks(x="forward", y="side").show()

   truth = result.match_ground_truth(detector="forward", tolerance=0.5 * ureg.us)
   truth.plot_peaks(x="forward", y="side", color="Population").show()

The second figure labels a point when its forward peak matches the only
arrival in its window. Other points remain visible in grey. To supply your
own categories, use a pandas Series indexed by ``SegmentID`` and ``PeakID``.

With one maximum per detector per window, each point represents one window.
For multiple peaks, pairs share a window and a detector-local rank. Equal
ranks alone cannot establish that the peaks came from the same particle.
To compare different features, use a tuple such as ``y=("forward", "Area")``
when the locator computes area.

Plotly figures and exports
--------------------------

Plotting methods return a Plotly figure. Call ``.show()`` to display it.
Use ``show_arrivals=False`` to hide the timeline or select specific detectors.
The analog threshold is shown when the discriminator has resolved it.

.. code-block:: python

   signals = result.plot_analog(detectors=["forward", "side"], show_threshold=True)
   signals.show()

   figure = truth.plot_peaks(x="forward", y="side", color="Diameter")
   figure.write_html("beads.html")

HTML exports are self-contained. For static images, install
``FlowCyPy[export]`` and Chrome or Chromium, then call
``figure.write_image("beads.png")``. The documentation build also needs
Chrome or Chromium to generate static gallery thumbnails.

To migrate a Matplotlib script, replace ``plt.show()`` with ``figure.show()``
and ``ax=`` with a FlowCyPy panel. Each panel draws into the same Plotly
figure and omits the marginal distributions. For a standalone figure,
pass ``marginals=False`` to omit them or ``scale="log"`` for positive pairs.

.. code-block:: python

   from FlowCyPy.plotting import panels

   figure, (left, right) = panels(sharex=True, sharey=True)
   result.plot_peaks(x="forward", y="side", panel=left, title="Measured")
   truth.plot_peaks(x="forward", y="side", panel=right, title="Arrival labels")
   figure.show()

Use ``plot_type="density"`` for rectangular count bins in place of the old
hexbin view. The optional KDE view uses ``plot_type="kde"``.

Migrating existing scripts
--------------------------

Replace ``Workflow.from_components(...)`` with ``FlowCytometer(...)`` using the
same component keywords. For scripts using the flat ``Workflow(...)``
constructor, start with a named system or follow
:doc:`/gallery/tutorials/assemble_a_flow_cytometer` to build each component.
Edit components directly before the next acquisition. Pass a seed as
``random_state=42`` when calling ``run`` or ``acquire``.

.. autoclass:: FlowCyPy.flow_cytometer.FlowCytometer
   :members:
   :show-inheritance:

Optical power and isolated analog peaks
---------------------------------------

Use :func:`~FlowCyPy.response.sphere_power` for particle and medium sweeps
before detector noise. After an acquisition, use
:meth:`~FlowCyPy.run_record.RunRecord.analog_peaks` to measure the waveform
near known arrivals. To measure detection efficiency, run the trigger and
peak locator and use ``record.match_ground_truth(...).efficiency()`` instead.

.. autofunction:: FlowCyPy.response.sphere_power

.. automethod:: FlowCyPy.run_record.RunRecord.analog_peaks
