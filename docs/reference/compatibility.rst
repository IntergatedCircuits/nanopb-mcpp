Compatibility policy
====================

Supported environment
---------------------

.. list-table::
   :header-rows: 1

   * - Item
     - Supported
   * - Language of the generated code and the runtime
     - C++20 or newer. C++17 is not enough: the code uses ``constinit``,
       designated initializers and ``<span>``.
   * - nanopb
     - 0.4.8, 0.4.9 and 1.0.x. 0.4.5 and 0.4.6 lack functions the generator
       uses and are refused with a message.
   * - Python
     - The CPython versions that are not past their end of life at the
       time of a release; 3.11 or newer for 0.1.
   * - protobuf (Python)
     - The versions the supported nanopb releases accept, at least the two
       newest major versions.
   * - protoc
     - 3.21 or newer: a system package, ``protobuf::protoc`` or
       ``grpcio-tools``.
   * - Host compilers
     - GCC 12 or newer, Clang 16 or newer, Apple Clang of the current Xcode,
       MSVC 2022, which checks some initializers at run time
       (:doc:`/reference/generated-api`).
   * - Cross compilers
     - Zephyr SDK GCC, Arm GNU Toolchain. IAR and Arm Compiler 6 where
       licences allow building in CI.
   * - CMake
     - 3.20 or newer.
   * - Zephyr
     - The latest LTS release and the latest release; ``main`` is tested
       nightly without blocking.
   * - Host operating system of the generator
     - Linux, macOS, Windows.

Support for a version ends with the first release after its end of life;
the change is listed in ``CHANGELOG.md``.

Versions
--------

Releases follow `Semantic Versioning <https://semver.org/>`_. The public
interface consists of:

- the generated API: names, types and behaviour of the generated structs,
  their members and constants, the oneof classes and the enums, and the
  member order for a given ``order`` parameter, which designated
  initializers depend on;
- the public runtime API in the inline namespace ``nanopb::mcpp_v1``, used
  as ``nanopb::``: the member types, ``encode()``, ``decode()``, the result
  types, the enum helpers and ``NANOPB_MCPP_ASSERT()``;
- the generator's parameters and the nanopb options it accepts;
- the CMake functions, targets and variables, the Zephyr Kconfig options
  and CMake functions;
- the rule checker's command line, configuration, rule names and output
  formats.

Not part of it: names in ``nanopb::mcpp_v1::mcpp_detail`` and in the
generated ``nanopb_mcpp_detail`` namespaces, the private members of the
member types, the size and binary layout of messages (share the encoded
form, not the objects), and the exact text of the generated files.

An incompatible runtime API can be introduced in a new inline namespace,
``nanopb::mcpp_v2``, next to the old one.

Before 1.0
   A minor release (0.x) may change the generated API. Each change is
   listed in ``CHANGELOG.md`` and visible in the golden files of the
   repository.

From 1.0
   A change of the generated API requires a new major release. Minor
   releases add features in a compatible way; patch releases fix bugs.

Generated code and runtime
--------------------------

Generated code checks at compile time that the runtime fits the generator
version that wrote it: before 1.0 the minor versions must be equal, from
1.0 the major versions must be equal and the runtime must be at least as
new as the generator. Regenerate the code when you update the runtime.

Deprecation
-----------

A feature to be removed is first marked deprecated, in the documentation,
in ``CHANGELOG.md`` and, where possible, with a warning: ``[[deprecated]]``
in C++, a warning of the generator or the checker. It is removed no earlier
than the next minor release before 1.0, and the next major release from
1.0. Deprecations of nanopb options or behaviour follow nanopb's own
releases.
