Rules of your own
=================

Projects add rules in Python, for example about RPC mappings that only one
project uses. A rule sees the same model, configuration and output as the
built-in rules.

.. code-block:: python

   from nanopb_mcpp.checker import Category, Mode, Rule, Severity


   class CommandIdsUnique(Rule):
       id = "ACME_COMMAND_IDS_UNIQUE"
       category = Category.SOURCE
       default = Severity.ERROR
       mode = Mode.LINT
       summary = "Every Command message has its own command_id."
       rationale = "The gateway dispatches on command_id."
       fix = "Give the message a free command_id."

       def check(self, ctx):
           seen = {}
           for msg in ctx.candidate.input_messages():
               ...
               yield self.finding(ctx, msg.location, msg.full_name,
                                  f"{msg.full_name} repeats command_id {n}")


   RULES = [CommandIdsUnique]

Rule API
--------

``Rule`` attributes
   ``id`` (unique, upper case; prefix it with your project), ``category``
   (``wire``, ``nanopb``, ``source``), ``default`` severity, ``mode`` (``LINT``
   or ``BREAKING``), ``summary``, ``rationale``, ``fix``.
``Rule.check(ctx)``
   Yields findings, made with ``self.finding(ctx, location, element, reason,
   fix=None)``. The engine applies the configured severity and suppressions.
``Rule.default_severity(config)``
   Override to make the default depend on the configuration.
``ctx.candidate``, ``ctx.baseline``
   The revision checked and, for ``BREAKING`` rules, the baseline. Each has
   ``schema`` (the nanopb model of ``nanopb_mcpp.model``: files, messages,
   fields with their bounds, enums, maximum encoded sizes), ``fdescs`` (the
   ``FileDescriptorProto`` of each file), ``messages`` and ``enums`` (the raw
   descriptors with their source paths), ``inputs`` (the files to check),
   ``input_messages()``, ``input_enums()`` and location helpers.
``ctx.config``, ``ctx.options(rule_id)``
   The configuration, and the free-form ``options`` the configuration gives
   the rule.

Registering rules
-----------------

Publish a ``Rule`` subclass, an instance or a list of them in the entry-point
group ``nanopb_mcpp.checker.rules`` of your package:

.. code-block:: toml

   [project.entry-points."nanopb_mcpp.checker.rules"]
   acme = "acme_rules:RULES"

or name them in the configuration, for a module next to the configuration
file:

.. code-block:: yaml

   plugins: ["acme_rules:RULES"]

``nanopb-mcpp-check rules`` lists every rule found, with its severity.
