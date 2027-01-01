Configuration
=============

The checker reads ``.nanopb-mcpp-check.yaml``, or the table
``[tool.nanopb-mcpp-check]`` of ``pyproject.toml``, from the working
directory or the nearest parent up to the root of the git repository.
``--config FILE`` names a file, ``--no-config`` ignores them. Paths in the
file are relative to it.

.. code-block:: yaml

   rules:                    # severity per rule: error, warning, note or off
     ENUM_SIZE_KEPT: error
     STYLE_*: warning        # wildcards enable or disable groups of rules
     FILE_KEPT: off
   categories:               # wire, nanopb, source
     wire: off               # off turns a whole category off; another severity
                             # applies to the category's rules that are on by default
   limits:
     max_encoded_size: 256   # turns MAX_SIZE on, as an error
     messages:
       sensor.v1.Reading: 64 # a limit per message
   target:                   # what the peers are built with
     short_enums: true       # nanopb C peers size enums by their values (ARM EABI default)
     enum_size: nanopb       # the enum_size parameter of nanopb-mcpp peers (default)
     peers: [nanopb_c, mcpp] # whose enum sizes ENUM_SIZE_KEPT judges
   bounds:
     allow_increase: false   # BOUNDS_KEPT accepts larger bounds
   field_types:
     strict: false           # FIELD_TYPE_KEPT also reports wire-compatible changes
   roots: [sensor.v1.Reading]  # messages UNUSED_TYPE treats as used
   plugins: ["my_rules:RULES"] # rules to load besides the entry points
   inputs:                   # defaults of the command line
     proto_paths: [proto]
     files: []
     options_files: []
     options_paths: []
   options:                  # options of plugin rules, per rule ID
     MY_RULE: {limit: 3}

In ``pyproject.toml`` the same keys form TOML tables:

.. code-block:: toml

   [tool.nanopb-mcpp-check]
   roots = ["sensor.v1.Reading"]

   [tool.nanopb-mcpp-check.rules]
   "STYLE_*" = "warning"

   [tool.nanopb-mcpp-check.target]
   short_enums = true

Severity of a rule
------------------

The first that applies wins:

#. ``--enable RULE[=SEVERITY]`` and ``--disable RULE`` on the command line,
   then the rule ID in ``rules``;
#. the longest wildcard in ``rules`` that matches;
#. the rule's category in ``categories``: ``off`` turns the rule off, another
   severity replaces the severity of a rule that is on by default;
#. the rule's default (see the :doc:`rules/index`). ``MAX_SIZE`` is on, as an
   error, as soon as a limit is configured.

Target assumptions
------------------

``ENUM_SIZE_KEPT`` asks how many octets each peer stores an enum in:

- a **nanopb C** peer: the ``enum_intsize`` width if set; otherwise the
  smallest integer that holds the values when ``short_enums`` is true (GCC
  for the ARM EABI, which Zephyr keeps), else 4 octets;
- a **nanopb-mcpp** peer: 4 octets with ``enum_size: int``, the same as nanopb C
  with short enums with ``enum_size: nanopb``.

The :doc:`/guides/enum-size` explains why the size matters on the wire.
