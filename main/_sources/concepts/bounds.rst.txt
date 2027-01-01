Bounds
======

A message has a fixed size in memory, so every field whose size depends on
its content needs a limit:

.. list-table::
   :header-rows: 1

   * - Field
     - nanopb option
     - Storage
   * - ``string``
     - ``max_length`` (characters, without the terminator) or ``max_size``
       (with it)
     - ``nanopb::inplace_string<N>``: ``char[N + 1]``
   * - ``bytes``
     - ``max_size``
     - ``nanopb::inplace_bytes<N>``, an ``inplace_vector`` of octets: size
       and ``N`` octets
   * - ``bytes`` with ``fixed_length``
     - ``max_size``
     - ``std::array<std::uint8_t, N>``: exactly ``N`` octets
   * - ``repeated``
     - ``max_count``
     - ``nanopb::inplace_vector<T, N>``: count and ``N`` items
   * - ``repeated`` with ``fixed_count``
     - ``max_count``
     - ``std::array<T, N>``: exactly ``N`` items
   * - ``map``
     - ``max_count``, and the bounds of a string or bytes key and value
       (``LabelsEntry.key``)
     - ``nanopb::inplace_map<K, V, N>``: count and ``N`` entries

The bound is a template argument of the member type, so it shows in the
header and in ``sizeof`` of the message.

Bounds are set in an options file, ``<name>.options`` next to
``<name>.proto`` (or the file given with ``-f``), one line per field or
wildcard:

.. code-block:: text

   example.v1.Reading.unit          max_length:7
   example.v1.Reading.history       max_count:8
   example.v1.*.name                max_length:31
   example.v1.Config.ValuesEntry.key max_length:15

or inline, with ``import "nanopb.proto"``:

.. code-block:: proto

   string unit = 3 [(nanopb).max_length = 7];

A field without a bound stops the generator with an error such as::

   sensor.proto:14: field example.v1.Reading.unit (string) has no bound: set
   max_length in the .options file, for example 'example.v1.Reading.unit max_length:16'

nanopb C would make such a field a callback; nanopb-mcpp does not
support callbacks.

What a bound means at run time
------------------------------

- A constant over the bound does not compile: a string literal longer than
  ``N`` characters, or more items in a brace-enclosed list than the bound.
- A run-time value goes through a ``try_...`` function, which is
  ``[[nodiscard]]``: ``unit.try_assign(s)`` returns ``false`` and leaves the
  field unchanged when ``s`` is longer than the bound,
  ``history.try_push_back(v)`` and ``labels.try_emplace(key)`` return
  ``nullptr`` when the field holds ``max_count`` items.
- Decoding a message whose field exceeds the bound fails:
  ``nanopb::decode()`` returns an error (``"string overflow"``, ``"array
  overflow"``) and leaves the message empty. nanopb does not truncate.
- ``max_encoded_size`` of a message is computed from the bounds, so a
  ``nanopb::buffer_for`` the message holds any value of it whose enum fields
  hold declared values (:ref:`nanopb-behaviour`).

Bounds and compatibility
------------------------

The bound of a field is part of the interface between peers. A decoder
rejects a message whose field exceeds its own bound, so

- lowering a bound breaks the new decoder on messages from older peers, and
- raising one breaks older decoders on messages from the new revision.

The rule checker reports changed bounds (``BOUNDS_KEPT``) and growing
maximum sizes (``MAX_SIZE_GROWTH``); see :doc:`/checker/index`.
