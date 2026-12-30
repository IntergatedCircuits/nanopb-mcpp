# SPDX-License-Identifier: Zlib

cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(nanopb_mcpp_mixed_c_cpp)

# One schema, two generators: nanopb's C structures for the C module and
# nanopb_mcpp's classes for the C++ module.
list(APPEND CMAKE_MODULE_PATH ${ZEPHYR_BASE}/modules/nanopb)
include(nanopb)
zephyr_nanopb_sources(app src/mixed/v1/telemetry.proto)
zephyr_nanopb_mcpp_sources(app src/mixed/v1/telemetry.proto IMPORT_DIRS src)

target_sources(app PRIVATE src/main.cpp src/sensor_c.c)
