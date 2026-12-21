API reference
=============

This document provides the API documentation for the Flow Cytometer simulation package, which models
the flow of particles through a flow cytometer and generates particle arrival times based on a
Poisson process. The classes and functions documented here are automatically generated from the
codebase using Sphinx `autoclass` directives.




.. grid:: 1 2 2 2
   :gutter: 2

   .. grid-item-card:: Flow cytometer
      :link: code/flow_cytometer
      :link-type: doc

      Configure and run a flow cytometry simulation.

   .. grid-item-card:: Fluidics
      :link: code/fluidics
      :link-type: doc

      Model particle flow and event generation.

   .. grid-item-card:: Optics
      :link: code/optics
      :link-type: doc

      Configure illumination and detector channels.

   .. grid-item-card:: Electronics
      :link: code/electronics
      :link-type: doc

      Set amplification, filtering and digitization.

   .. grid-item-card:: Digital processing
      :link: code/digital_processing
      :link-type: doc

      Process and analyse acquired signals.

.. toctree::
   :hidden:
   :maxdepth: 2

   code/flow_cytometer
   code/fluidics
   code/optics
   code/electronics
   code/digital_processing
