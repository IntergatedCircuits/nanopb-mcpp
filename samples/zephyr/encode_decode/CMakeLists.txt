# SPDX-License-Identifier: Zlib

cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(nanopb_mcpp_encode_decode)

target_sources(app PRIVATE src/main.cpp)
zephyr_nanopb_mcpp_sources(app src/sample/v1/status.proto IMPORT_DIRS src)
