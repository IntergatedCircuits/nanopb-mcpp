# SPDX-License-Identifier: Zlib
"""Sphinx configuration of the nanopb-mcpp documentation.

The runtime API reference is rendered from the Doxygen comments of the
headers through Breathe. When Doxygen is not installed, the build still
succeeds and that page says how to get it.

Environment variables:

- ``NANOPB_MCPP_DOCS_VERSION``: version shown in the page title, for the
  versioned builds of the docs workflow (default: the package version).
- ``DOXYGEN``: the Doxygen executable (default: ``doxygen`` on the path);
  ``NANOPB_MCPP_DOXYGEN_DIR``: where its XML goes (default: ``build/docs/doxygen``).
- ``NANOPB_MCPP_BENCH_RESULTS``: directory with the ``<set>.json`` files
  of ``bench/run_bench.py``; the performance page then shows them as the
  latest results of the main branch.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _package_version() -> str:
    with open(os.path.join(ROOT, "generator", "nanopb_mcpp", "__init__.py"), encoding="utf-8") as f:
        m = re.search(r'__version__ = "([^"]+)"', f.read())
    return m.group(1) if m else "unknown"


project = "nanopb-mcpp"
author = "nanopb-mcpp contributors"
copyright = ""
html_show_copyright = False
release = _package_version()
version = os.environ.get("NANOPB_MCPP_DOCS_VERSION", release)

extensions = [
    "sphinx.ext.todo",
    "sphinx.ext.githubpages",
    "myst_parser",
    "sphinx_copybutton",
]
source_suffix = {".rst": "restructuredtext", ".md": "markdown"}
root_doc = "index"
exclude_patterns = ["_build", "_generated/*.inc", "Thumbs.db", ".DS_Store"]
html_theme = "furo"
html_title = f"nanopb-mcpp {version}"
html_theme_options: dict[str, Any] = {
    "source_repository": "https://github.com/IntergatedCircuits/nanopb-mcpp/",
    "source_branch": "main",
    "source_directory": "docs/",
}
myst_heading_anchors = 3
nitpicky = False
# Pages written by other parts of the project are included by glob patterns
# in index.rst; _drop_empty_globs() removes the patterns that match nothing.
linkcheck_ignore = [
    r"https://github\.com/IntergatedCircuits/nanopb-mcpp.*",  # before the first publication
    r"https://intergatedcircuits\.github\.io/nanopb-mcpp/.*",
]
linkcheck_timeout = 30
linkcheck_retries = 2

# --- Doxygen and Breathe -------------------------------------------------------

DOXYGEN_XML = os.path.join(
    os.environ.get("NANOPB_MCPP_DOXYGEN_DIR", os.path.join(ROOT, "build", "docs", "doxygen")), "xml"
)
HAVE_DOXYGEN = False


def _run_doxygen() -> bool:
    exe = os.environ.get("DOXYGEN", "doxygen")
    if shutil.which(exe) is None:
        print("docs: doxygen not found; the runtime API page shows a note instead", file=sys.stderr)
        return False
    os.makedirs(os.path.dirname(DOXYGEN_XML), exist_ok=True)
    with open(os.path.join(HERE, "Doxyfile"), encoding="utf-8") as f:
        cfg = f.read()
    cfg += f"\nOUTPUT_DIRECTORY = {os.path.dirname(DOXYGEN_XML)}\n"
    cfg += f"INPUT = {os.path.join(ROOT, 'include', 'nanopb_mcpp')}\n"
    r = subprocess.run([exe, "-"], input=cfg, text=True, capture_output=True, check=False)
    if r.returncode != 0:
        print(f"docs: doxygen failed:\n{r.stderr}", file=sys.stderr)
        return False
    return os.path.isfile(os.path.join(DOXYGEN_XML, "index.xml"))


HAVE_DOXYGEN = _run_doxygen()
if HAVE_DOXYGEN:
    extensions.append("breathe")
    breathe_projects = {"nanopb_mcpp": DOXYGEN_XML}
    breathe_default_project = "nanopb_mcpp"
    breathe_domain_by_extension = {"hpp": "cpp", "h": "cpp"}

_NO_DOXYGEN = """
.. note::

   This build of the documentation was made without Doxygen, so the
   reference generated from the header comments is missing. Install Doxygen
   (``apt install doxygen``, ``brew install doxygen``) and build again, or
   read the comments in ``include/nanopb_mcpp/``.
"""


def _strip_breathe(app: Any, docname: str, source: list[str]) -> None:
    """Replace the Breathe directives with a note when Doxygen is missing."""
    if HAVE_DOXYGEN or not source:
        return
    text = source[0]
    if "doxygen" not in text:
        return
    out: list[str] = []
    skipping = False
    noted = False
    for line in text.split("\n"):
        if line.startswith(".. doxygen"):
            skipping = True
            if not noted:
                out.append(_NO_DOXYGEN)
                noted = True
            continue
        if skipping and (line.startswith("   ") or not line.strip()):
            continue
        skipping = False
        out.append(line)
    source[0] = "\n".join(out)


# --- benchmark results ----------------------------------------------------------


def _bench_results() -> None:
    """Write the latest benchmark tables for the performance page, if results exist."""
    out_dir = os.path.join(HERE, "_generated")
    os.makedirs(out_dir, exist_ok=True)
    target = os.path.join(out_dir, "bench-latest.inc")
    results = os.environ.get("NANOPB_MCPP_BENCH_RESULTS", "")
    text = ""
    if results and os.path.isdir(results):
        sys.path.insert(0, os.path.join(ROOT, "bench"))
        try:
            from results import Results
            from summarize import summarize

            parts = []
            for name in ("telemetry", "synthetic"):
                path = os.path.join(results, f"{name}.json")
                if os.path.exists(path):
                    parts.append(summarize(Results.load(path, name), "rst"))
            text = "\n".join(parts)
        finally:
            sys.path.pop(0)
    if not text:
        text = (
            "No results of the main branch are attached to this build; see the "
            "measured results below.\n"
        )
    with open(target, "w", encoding="utf-8") as f:
        f.write(text)


_bench_results()


def _drop_empty_globs(app: Any, docname: str, source: list[str]) -> None:
    """Remove toctree glob patterns of the index that match no page yet."""
    if docname != "index" or not source:
        return
    import fnmatch
    import glob

    pages = [
        os.path.splitext(os.path.relpath(p, HERE))[0].replace(os.sep, "/")
        for p in glob.glob(os.path.join(HERE, "**", "*.rst"), recursive=True)
        + glob.glob(os.path.join(HERE, "**", "*.md"), recursive=True)
    ]
    out = []
    taken: set[str] = {"index"}
    for line in source[0].split("\n"):
        entry = line.strip()
        if line.startswith("   ") and entry and not entry.startswith(":") and " " not in entry:
            matches = {p for p in pages if fnmatch.fnmatchcase(p, entry)} - taken
            if not matches:
                continue
            taken |= matches
            # the rule pages belong under the checker's own index once it exists
            if entry.startswith("checker/rules/") and "checker/index" in pages:
                continue
        out.append(line)
    source[0] = "\n".join(out)


def setup(app: Any) -> None:
    app.connect("source-read", _strip_breathe)
    app.connect("source-read", _drop_empty_globs)
