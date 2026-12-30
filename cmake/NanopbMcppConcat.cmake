# SPDX-License-Identifier: Zlib
#
# Concatenate the files in INPUTS into OUTPUT: cmake -DOUTPUT=... -DINPUTS=a;b -P <this>
set(content "")
foreach(f IN LISTS INPUTS)
  file(READ "${f}" part)
  string(APPEND content "# ${f}\n${part}\n")
endforeach()
file(WRITE "${OUTPUT}.tmp" "${content}")
execute_process(
  COMMAND "${CMAKE_COMMAND}" -E copy_if_different "${OUTPUT}.tmp" "${OUTPUT}"
)
file(REMOVE "${OUTPUT}.tmp")
