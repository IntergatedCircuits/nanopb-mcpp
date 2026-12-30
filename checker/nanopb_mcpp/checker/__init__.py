# SPDX-License-Identifier: Zlib
"""Check schemas for problems specific to nanopb and nanopb-mcpp.

``nanopb-mcpp-check lint`` checks one revision of a schema,
``nanopb-mcpp-check breaking --against <baseline>`` compares a revision
with a baseline. Rules judge the schema with the same nanopb model as the
generator. Projects add rules through the entry-point group
``nanopb_mcpp.checker.rules`` (see `nanopb_mcpp.checker.rules.Rule`).
"""

from .findings import Category, Finding, Mode, Severity
from .rules import Context, Rule

__all__ = ["Category", "Context", "Finding", "Mode", "Rule", "Severity"]
