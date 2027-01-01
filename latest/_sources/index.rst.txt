nanopb-mcpp
===========

nanopb-mcpp generates C++20 structs from proto3 files. A message is an
aggregate whose public members have types that show their bounds, over static
storage that the `nanopb <https://jpa.kapsi.fi/nanopb/>`_ runtime encodes and
decodes directly: no heap, no exceptions, no RTTI.

It reuses nanopb's generator model and its ``.options`` files, so field
bounds and maximum encoded sizes mean the same in C and in C++, and a nanopb
C peer and a nanopb-mcpp peer can share one schema.

.. literalinclude:: ../examples/cmake/main.cpp
   :language: cpp
   :start-after: // [build]
   :end-before: // [build]
   :dedent: 4

.. literalinclude:: ../examples/cmake/main.cpp
   :language: cpp
   :start-after: // [encode]
   :end-before: // [encode]
   :dedent: 4

Every operation that can fail on a bound is a ``[[nodiscard]]``
``try_...`` function, and a constant over its bound does not compile.
:doc:`/reference/generated-api` describes the generated code; its
:ref:`coming-from-protobuf` maps the protobuf C++ API to it.

nanopb-mcpp is an independent project. It is not part of nanopb and not
maintained by the nanopb authors; report problems with it to this project.

.. toctree::
   :maxdepth: 2
   :caption: Getting started
   :glob:

   getting-started/cmak[e]
   getting-started/zephy[r]
   getting-started/proto[c]
   getting-started/*

.. toctree::
   :maxdepth: 2
   :caption: Concepts
   :glob:

   concepts/inde[x]
   concepts/*

.. toctree::
   :maxdepth: 2
   :caption: Guides
   :glob:

   guides/*

.. toctree::
   :maxdepth: 2
   :caption: Zephyr
   :glob:

   zephyr/*

.. toctree::
   :maxdepth: 2
   :caption: Rule checker
   :glob:

   checker/inde[x]
   checker/*
   checker/rules/inde[x]

.. toctree::
   :maxdepth: 2
   :caption: Reference
   :glob:

   reference/generated-ap[i]
   reference/option[s]
   reference/cmak[e]
   reference/runtime-ap[i]
   reference/compatibilit[y]
   reference/*

.. toctree::
   :maxdepth: 1
   :caption: Project
   :glob:

   performanc[e]
