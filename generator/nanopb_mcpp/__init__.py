# SPDX-License-Identifier: Zlib
"""Generate C++ classes over nanopb storage from proto3 files.

The package holds the ``protoc`` plugin (`nanopb_mcpp.plugin`) and the
schema rule checker (`nanopb_mcpp.checker`).
"""

from pkgutil import extend_path

# The rule checker lives in a separate source directory (checker/) and is
# merged into this package; the wheel holds both in one directory.
__path__ = extend_path(__path__, __name__)

__version__ = "0.1.0rc1"
