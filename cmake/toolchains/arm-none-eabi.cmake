# SPDX-License-Identifier: Zlib
#
# Cross-compile for bare-metal Cortex-M with the Arm GNU Toolchain
# (arm-none-eabi-gcc, newlib):
#
#   cmake -S . -B build -DCMAKE_TOOLCHAIN_FILE=cmake/toolchains/arm-none-eabi.cmake \
#         -DARM_CPU=cortex-m33
#
# Only libraries are built; executables would need a linker script.

set(CMAKE_SYSTEM_NAME Generic)
set(CMAKE_SYSTEM_PROCESSOR arm)

set(ARM_CPU "cortex-m33" CACHE STRING "Value of -mcpu")
set(ARM_TOOLCHAIN_PREFIX "arm-none-eabi-" CACHE STRING "Prefix of the toolchain programs")
set(ARM_TOOLCHAIN_DIR "" CACHE PATH "Directory of the toolchain programs, if not in PATH")

if(ARM_TOOLCHAIN_DIR)
  set(_arm_prefix "${ARM_TOOLCHAIN_DIR}/${ARM_TOOLCHAIN_PREFIX}")
else()
  set(_arm_prefix "${ARM_TOOLCHAIN_PREFIX}")
endif()
set(CMAKE_C_COMPILER "${_arm_prefix}gcc")
set(CMAKE_CXX_COMPILER "${_arm_prefix}g++")
set(CMAKE_ASM_COMPILER "${_arm_prefix}gcc")
set(CMAKE_AR "${_arm_prefix}ar" CACHE FILEPATH "")
set(CMAKE_RANLIB "${_arm_prefix}ranlib" CACHE FILEPATH "")
set(CMAKE_SIZE "${_arm_prefix}size" CACHE FILEPATH "")

# Compiler checks link a program; build a static library instead.
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)

set(_arm_fpu "")
if(ARM_CPU MATCHES "cortex-m(4|7|33|55|85)")
  set(_arm_fpu "-mfloat-abi=hard -mfpu=auto")
endif()
set(_arm_flags "-mcpu=${ARM_CPU} -mthumb ${_arm_fpu} -ffunction-sections -fdata-sections")
set(CMAKE_C_FLAGS_INIT "${_arm_flags}")
set(CMAKE_CXX_FLAGS_INIT "${_arm_flags} -fno-exceptions -fno-rtti -fno-threadsafe-statics")
set(CMAKE_EXE_LINKER_FLAGS_INIT "--specs=nano.specs --specs=nosys.specs -Wl,--gc-sections")

set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)
