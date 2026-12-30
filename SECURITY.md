# Security policy

## Supported versions

Security fixes go into the latest release. Before 1.0, only the latest minor
release is supported; from 1.0, the latest minor release of each supported
major version (see the compatibility policy in the documentation).

## Reporting a vulnerability

Do not open a public issue. Report the vulnerability privately through
GitHub's private vulnerability reporting of the repository
[IntergatedCircuits/nanopb-mcpp](https://github.com/IntergatedCircuits/nanopb-mcpp/security/advisories/new):
on the repository page, open **Security**, then **Report a vulnerability**.

Include what you can of:

- the affected component (generator, runtime library, CMake or Zephyr
  integration, rule checker);
- the version of nanopb-mcpp and of nanopb;
- a proto file, options and input data that show the problem;
- the impact you expect, for example a buffer overflow when decoding
  untrusted input.

The maintainers acknowledge a report within 7 days, agree on a disclosure
date with the reporter, and publish an advisory with the fixed release.

## Scope

The runtime decodes untrusted input with nanopb. A vulnerability in nanopb
itself belongs to nanopb; report it to
[nanopb](https://github.com/nanopb/nanopb/security). If you are unsure,
report it here and we forward it.
