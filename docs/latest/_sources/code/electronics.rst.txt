Electronics
===========

The electronics convert detector signals to voltage, apply analog filters and digitize the result.
Changing the digitizer leaves the optical channels unchanged.

.. code-block:: python

   from FlowCyPy.systems.bd import facs_canto

   instrument = facs_canto()
   instrument.electronics.analog_processing = []  # Bypass the preset filters.
   instrument.electronics.digitizer.bit_depth = 16

.. autoclass:: FlowCyPy.Electronics
   :members:

Amplification
-------------

Amplifier classes model the analog front-end that converts detector photocurrent into voltage.

In FlowCyPy, this stage is typically represented by a transimpedance amplifier, which applies a current-to-voltage gain, a finite bandwidth, and optional electronic noise contributions.

This stage strongly influences pulse amplitude, temporal smoothing, and baseline noise before digitization.

.. autoclass:: FlowCyPy.electronics.amplifier.Amplifier
   :members:
   :show-inheritance:

Digitization
------------

The digitizer converts analog voltage signals into sampled digital traces.

Its configuration controls the sampling rate, quantization depth, and channel range strategy.

These settings determine the temporal resolution, integer encoding, clipping behavior, and effective dynamic range of the recorded waveforms.

.. autoclass:: FlowCyPy.electronics.digitizer.Digitizer
   :members:
   :show-inheritance:

Analog processing circuits
--------------------------

Analog processing circuits represent signal conditioning stages applied before digitization.

Typical examples include baseline restoration, low-pass filtering, and other bandwidth-limiting or shaping operations that affect the continuous detector signal.

.. automodule:: FlowCyPy.electronics.circuits
   :members:
   :undoc-members:
   :show-inheritance:
