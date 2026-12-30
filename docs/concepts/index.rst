Concepts
========

nanopb-mcpp is a C++ front end over nanopb. It writes a C++20 struct per
message, whose public members have types that show their bounds and store
their data as nanopb expects, and a descriptor per struct that tells nanopb's
runtime where each field is. Encoding and decoding are free functions of the
runtime that call nanopb's own code.

.. code-block:: text

   .proto + .options
        │
        ▼
   protoc ──► protoc-gen-nanopb_mcpp ──► nanopb's generator model
                                                │  (bounds, options, sizes)
                                                ▼
                              <name>.pb.hpp   structs, oneof classes, enums
                              <name>.pb.cpp   descriptors, layout checks
                                                │
                                                ▼
        your code ──► nanopb::encode() / decode() ──► pb_encode() / pb_decode()
                      (runtime, src/runtime.cpp)

The following pages explain the parts:

- :doc:`backend`: what nanopb does and what nanopb-mcpp adds.
- :doc:`bounds`: why every string, bytes and repeated field has a limit.
- :doc:`static-storage`: how a message is stored, and why there is no heap.
- :doc:`member-layout`: how the members are laid out, and in which order.
- :doc:`descriptors`: what the generated descriptors are and how they are
  built at compile time.
