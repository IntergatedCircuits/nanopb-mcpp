Options reference
=================

The generator takes one parameter string, given with
``--nanopb_mcpp_opt`` or by ``nanopb_mcpp_generate()``. It holds the
generator's own parameters as ``key=value`` and nanopb's command-line
options, separated by commas::

   protoc --nanopb_mcpp_out=gen \
          --nanopb_mcpp_opt=enum_size=int,order=aligned,-Iproto,-fcommon.options \
          -Iproto proto/example/v1/sensor.proto

A token of the form ``key=value`` that is not the value of a nanopb option is
a generator parameter. An unknown key or value stops the generator with an
error that lists the allowed ones.

Generator parameters
--------------------

.. list-table::
   :header-rows: 1
   :widths: 15 25 60

   * - Parameter
     - Values (default first)
     - Effect
   * - ``enum_size``
     - ``nanopb``, ``int``
     - ``nanopb``: an enum with ``enum_intsize`` has a base of that width,
       signed when it has negative values; an enum without it has the
       smallest base that holds its values, the size nanopb's C enum has
       with short enums. ``int``: every enum has the base ``int``, as in the
       protobuf C++ API. See :doc:`/guides/enum-size`.
   * - ``order``
     - ``declared``, ``aligned``
     - ``declared`` keeps the order of the ``.proto`` file, nanopb's member
       order; ``aligned`` orders the members of a struct by descending
       alignment, which removes padding. Designated initializers follow the
       member order (:doc:`/concepts/member-layout`). The wire format does
       not depend on it.
   * - ``nanopb_dir``
     - a path
     - Use the nanopb generator of this nanopb checkout instead of the
       ``nanopb`` Python package. The environment variable ``NANOPB_DIR``
       does the same; the parameter takes precedence.

nanopb's command-line options
-----------------------------

nanopb's options have the meaning nanopb gives them.

.. list-table::
   :header-rows: 1
   :widths: 30 15 55

   * - Option
     - Status
     - Notes
   * - ``-I``, ``--options-path``, ``--proto-path``
     - honoured
     - Directories to look for ``<name>.options`` in.
   * - ``-f``, ``--options-file``
     - honoured
     - Options file name or pattern (``%s.options`` by default).
   * - ``-s``
     - honoured
     - An option for all elements, as ``-smax_size:16``. Options files and
       inline options are more specific and win.
   * - ``-x``
     - honoured
     - A file not to include in the generated header.
   * - ``--error-on-unmatched``, ``--no-error-on-unmatched``
     - honoured
     - An options file line that matches no element is an error, or a
       warning (default).
   * - ``-v``, ``-q``, ``-V``
     - honoured
     - Verbose, quiet, version.
   * - ``-e``, ``-H``, ``-S``, ``-Q``, ``-L``, ``-C``, ``-T``, ``-t``,
       ``-D``, ``--strip-path``, ``--no-strip-path``, ``--cpp-descriptors``,
       ``--protoc-opt``, ``--protoc-insertion-points``, ``--custom-style``
     - ignored
     - They change nanopb's C output only.

Any other option starting with ``-`` stops the generator with an error.

nanopb options
--------------

nanopb options are set in ``.options`` files, inline with ``[(nanopb).x =
y]``, or with ``-s``. The generator evaluates them with nanopb's own code, so
they match the same elements and give the same bounds as for nanopb's C
output.

**Honoured**: the generated code follows them as nanopb's C output does.

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Option
     - Effect on the C++ code
   * - ``max_size``, ``max_length``
     - Bound of a ``string`` (``nanopb::inplace_string<N>``, ``max_length``
       characters) or ``bytes`` field (``nanopb::inplace_bytes<N>``).
   * - ``max_count``
     - Bound of a repeated or map field (``nanopb::inplace_vector<T, N>``,
       ``nanopb::inplace_map<K, V, N>``).
   * - ``fixed_length``
     - A ``bytes`` field of exactly ``max_size`` octets
       (``std::array<std::uint8_t, N>``). nanopb encodes it always, also when
       all octets are zero, so a protobuf peer sees ``max_size`` zero octets
       instead of an empty field.
   * - ``fixed_count``
     - A repeated field of exactly ``max_count`` items
       (``std::array<T, N>``), always encoded with all of them.
   * - ``int_size``
     - Storage width of an integer field (``std::int8_t`` ...); assigning a
       wider value warns with ``-Wconversion``.
   * - ``enum_intsize``
     - Base of an enum with ``enum_size=nanopb``; ignored for the base with
       ``enum_size=int``. Values that do not fit stop the generator with
       ``enum_size=nanopb``. Needs nanopb 0.4.9 or newer.
   * - ``type``
     - ``FT_DEFAULT`` and ``FT_STATIC``: static storage. ``FT_IGNORE``: the
       field or message is left out. ``FT_POINTER`` and ``FT_CALLBACK`` are
       rejected.
   * - ``skip_message``
     - The message is left out.
   * - ``type_override``
     - The wire type and C++ type of the field change as nanopb changes
       them.
   * - ``sort_by_tag``
     - Member order with ``order=declared``.
   * - ``discard_deprecated``
     - Deprecated fields and messages are left out (nanopb 0.4.9 and newer).

**Ignored**: they change only nanopb's C output, or the C++ output follows
the same intent on its own. Setting them has no effect.

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Option
     - Why it has no effect
   * - ``long_names``, ``mangle_names``, ``package``
     - C names; C++ names follow the package and the nesting.
   * - ``packed_enum``
     - The enum base follows ``enum_size``.
   * - ``enum_to_string``, ``enum_validate``
     - ``nanopb::enum_name()``, ``nanopb::enum_cast()`` and
       ``nanopb::enum_is_defined()`` work for every enum.
   * - ``descriptorsize``
     - Each field's descriptor takes the narrowest format automatically.
   * - ``include``, ``exclude``
     - Extra C includes. (``exclude`` also leaves a file out of the
       generated includes, as ``-x`` does.)
   * - ``msgid``
     - No message IDs are generated.
   * - ``fallback_type``
     - Fields without a bound are an error either way.
   * - ``discard_unused_automatic_types``, ``proto3``
     - Handled by nanopb when it reads the schema.

**Rejected**: the generator stops with an error at the element that sets
them, because the C++ output cannot honour them.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Option
     - Reason
   * - ``type:FT_POINTER``
     - Fields allocated on the heap are not supported.
   * - ``type:FT_CALLBACK``, ``submsg_callback``, ``callback_datatype``,
       ``callback_function``
     - Fields with callbacks are not supported.
   * - ``packed_struct``
     - Packed structures cannot hold the C++ storage types.
   * - ``no_unions``, ``anonymous_oneof``
     - A ``oneof`` is always stored as a named union.
   * - ``proto3_singular_msgs``
     - Submessages keep their presence (``nanopb::optional<T>``), as in
       protobuf.
   * - ``default_has``
     - Fields start without a value: every member starts empty.
   * - ``label_override``
     - proto3 has no required fields.
   * - ``initializer``
     - Messages are zero-initialized.

A rejected option is reported once, at the most general element that sets
it: a file-wide option at the file, a message option at the message.

Fields without a bound
----------------------

A ``string``, ``bytes``, repeated or map field needs a bound. Without one the
generator stops and names the option to set::

   sensor.proto:12: field example.v1.Reading.unit (string) has no bound: set
   max_length in the .options file, for example
   'example.v1.Reading.unit max_length:16'

A message that contains itself, directly or through other messages, cannot be
stored statically either and is reported the same way.

Well-known types
----------------

``proto/google/protobuf/*.options`` give ``Any``, ``FieldMask``,
``StringValue`` and ``BytesValue`` default bounds. ``nanopb_mcpp_generate()``
adds that directory at the end of the options path; an options file with the
same path earlier in the path replaces it.
