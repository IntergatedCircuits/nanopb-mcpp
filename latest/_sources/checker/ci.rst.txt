CI integration
==============

GitHub Action
-------------

The repository provides a composite action that runs the breaking check of a
pull request against its base branch, uploads the findings to GitHub code
scanning as SARIF, and annotates the pull request:

.. code-block:: yaml

   on: pull_request
   permissions:
     contents: read
     security-events: write   # for the SARIF upload
   jobs:
     schema:
       runs-on: ubuntu-latest
       steps:
         - uses: actions/checkout@<commit>
           with:
             fetch-depth: 0
         - uses: IntergatedCircuits/nanopb-mcpp/.github/actions/nanopb-mcpp-check@<commit>
           with:
             args: -I proto

Inputs of the action:

``against``
   Baseline; default: the base branch of the pull request, ``origin/<base>``.
``args``
   Further arguments: import paths, files, options.
``version``
   pip requirement to install the checker from; default: the action's own
   checkout of the repository.
``python-version``
   Python version to set up; default ``3.12``.
``sarif-file``
   Where to write the SARIF log; default ``nanopb-mcpp-check.sarif``.
``upload-sarif``
   ``true`` (default) to upload to code scanning.
``category``
   Code scanning category; default ``nanopb-mcpp-check``.

The job fails when an error-level finding remains. Findings appear as
code-scanning alerts on the changed lines and as annotations of the run.

Other CI systems
----------------

Run the command and use the exit status::

   nanopb-mcpp-check breaking --against "origin/$TARGET_BRANCH" -I proto --sarif results.sarif

GitLab and other systems that read SARIF or JSON can use ``--sarif`` or
``--format json``.

pre-commit
----------

The repository is a pre-commit hook repository. The hook ``nanopb-mcpp-check``
runs ``lint`` whenever a ``.proto`` or ``.options`` file changes; it checks
the whole schema, so set the inputs in the configuration:

.. code-block:: yaml

   # .pre-commit-config.yaml
   repos:
     - repo: https://github.com/IntergatedCircuits/nanopb-mcpp
       rev: v0.1.0
       hooks:
         - id: nanopb-mcpp-check

.. code-block:: yaml

   # .nanopb-mcpp-check.yaml
   inputs:
     proto_paths: [proto]
