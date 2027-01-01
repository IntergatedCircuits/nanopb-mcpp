Usage
=====

The checker is part of the ``nanopb-mcpp`` Python distribution::

   pip install 'nanopb-mcpp[protoc]'

The ``protoc`` extra adds ``grpcio-tools``, which compiles ``.proto`` files
in-process; it is not needed when you give a descriptor set.

Inputs
------

.. code-block:: text

   nanopb-mcpp-check lint [-I DIR]... [-f OPTIONS_FILE]... [--options-path DIR]...
                          [--descriptor-set FILE] [--nanopb-opt OPT]... [FILE.proto]...
   nanopb-mcpp-check breaking --against BASELINE [the same options]
   nanopb-mcpp-check rules

``-I``
   Import path of the proto files, as for ``protoc``. nanopb also looks for
   ``<name>.options`` there. Without ``-I`` the working directory is used.
``FILE.proto``
   The files to check. Without files, every ``.proto`` file below the import
   paths is checked (hidden directories and ``build/`` are skipped).
``-f``, ``--options-path``, ``--nanopb-opt``
   nanopb's options file, further options search paths and further nanopb
   command-line options (``-s``), with the meaning nanopb gives them.
``--descriptor-set``
   A ``FileDescriptorSet`` with source info (``protoc --include_imports
   --include_source_info --descriptor_set_out=...``) instead of proto files.
``--nanopb-dir``
   A nanopb checkout whose generator to use, as for the generator; by default
   the ``nanopb`` Python package. ``NANOPB_DIR`` works as well.

Inputs can also be set in the configuration (``inputs``); the command line
takes precedence.

Baselines
---------

``--against`` names the baseline of ``breaking``:

- a **git reference** (``origin/main``, a tag, a commit): its tree is taken as
  if it were the working directory, so the same relative ``-I`` paths and file
  names apply;
- a **directory** laid out like the working directory;
- a **descriptor set** file of the baseline; its options are read from the
  current tree.

Only types of the baseline's files are compared; new files have nothing to
compare.

Outputs
-------

``--format`` selects ``text`` (default), ``json``, ``sarif`` (SARIF 2.1.0, for
GitHub code scanning) or ``github`` (workflow annotations). ``--output``
writes to a file; ``--sarif FILE`` and ``--json FILE`` write a further SARIF
or JSON file in the same run.

A text finding names the rule, the place, the element, the reason and the
fix::

   ENUM_SIZE_KEPT: device.proto:14: enum Kind grows from 1 to 2 bytes (value 256); peers built with the old schema reject messages carrying the new value. Add a new enum type with enum_intsize: IS_32 and a new field number.

Findings of rules whose severity is not ``error`` show it after the rule ID,
as ``NAME_KEPT (warning): ...``.

Exit status
-----------

==== =====================================================
0    no finding of severity ``error``
1    at least one finding of severity ``error``
2    the inputs or the configuration cannot be read
==== =====================================================

Suppressions
------------

A comment suppresses findings of the next line that is not blank or a
comment, or of its own line when it follows code:

.. code-block:: protobuf

   enum Level {
     LEVEL_UNSPECIFIED = 0;
     // nanopb-mcpp-check: ignore ENUM_NO_NEGATIVE all peers are built from this schema
     LEVEL_LOW = -1;
   }

Several rule IDs are separated by commas, and wildcards (``STYLE_*``) are
allowed. In ``.options`` files the comment starts with ``#``. The reason is
mandatory: a suppression without one suppresses nothing and is itself a
finding (:ref:`rule-suppression-reason`), as is one naming an unknown rule.
