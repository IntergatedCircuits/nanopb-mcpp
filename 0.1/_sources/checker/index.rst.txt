Rule checker
============

``nanopb-mcpp-check`` finds schema problems that matter to nanopb and
nanopb-mcpp peers: missing bounds, enum sizes, flattened C names and maximum
encoded sizes, which generic tools such as ``buf breaking`` do not know. It
also covers the common wire compatibility rules, so that it can be used on
its own; projects that already run ``buf`` can turn those off
(``categories: {wire: off}``).

It judges a schema with the same nanopb model as the generator: the
``.options`` files, wildcards and inline ``(nanopb)`` options are evaluated
exactly as when code is generated.

- ``nanopb-mcpp-check lint`` checks one revision of a schema.
- ``nanopb-mcpp-check breaking --against <baseline>`` compares a revision
  with a baseline: a git reference, a directory or a descriptor set.

The pages of this section:

- :doc:`usage`: inputs, outputs, exit status and suppressions
- :doc:`configuration`: rules, categories, limits and target assumptions
- :doc:`ci`: the GitHub Action, code scanning and the pre-commit hook
- :doc:`plugins`: rules of your own
- :doc:`rules/index`: one page per rule

.. toctree::
   :hidden:

   rules/index
