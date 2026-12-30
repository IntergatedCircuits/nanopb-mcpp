# SPDX-License-Identifier: Zlib
"""Make the test helpers importable and pick the nanopb under test."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
