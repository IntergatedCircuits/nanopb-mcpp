#!/bin/sh
# SPDX-License-Identifier: Zlib
#
# Run the conformance tests: run.sh <conformance_test_runner> <testee>
#
# Fails when a test fails that is not in failure_list_proto3.txt, or when a
# listed test passes (then remove it from the list).
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
runner="$1"
testee="$2"
exec "$runner" --failure_list "$here/failure_list_proto3.txt" --enforce_recommended "$testee"
