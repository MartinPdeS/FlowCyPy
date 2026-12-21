Optics
======

Use ``instrument.optics`` to configure the illumination source and detector channels.

.. autoclass:: FlowCyPy.Optics
   :members:

Scattering model
-----------------

The native scattering model connects a configured source and detector to the
population event data and computes the detected optical response.

.. autoclass:: FlowCyPy.optics.coupling_model.ScatteringModel
   :members:
   :show-inheritance:

Fluorescence and spectral filtering
-----------------------------------

Attach a label to an explicit population and a bandpass to a detector channel.
See :doc:`/fluorescence_model` for the power and time conventions.

.. autoclass:: FlowCyPy.fluorescence.Fluorophore

.. autoclass:: FlowCyPy.fluorescence.Label

.. autoclass:: FlowCyPy.fluorescence.Bandpass
   :members: transmits

Light sources
-------------

Source classes define the spatial profile and optical properties of the illuminating beam.

They specify quantities such as wavelength, optical power, beam waist, and relative intensity noise, which together determine the incident optical field seen by particles traversing the interrogation region.

Gaussian source
+++++++++++++++

The Gaussian source models a focused beam with Gaussian transverse intensity profiles.

It is suitable for most tightly focused flow cytometry illumination geometries.

.. autoclass:: FlowCyPy.optics.source.Gaussian
   :members:
   :show-inheritance:

Flat-top source
+++++++++++++++

The flat-top source models an illumination profile with a more uniform intensity over the beam cross-section.

It is useful when approximating excitation geometries that are intentionally homogenized across the interrogation region.

.. autoclass:: FlowCyPy.optics.source.FlatTop
   :members:
   :show-inheritance:

Detectors
---------

Detector classes describe how scattered light is collected and converted into electrical current.

A detector typically defines its angular position, numerical aperture, and responsivity.

These parameters determine the optical collection efficiency and the conversion from collected optical power to photocurrent.

.. autoclass:: FlowCyPy.optics.detector.Detector
   :members:
   :show-inheritance:
