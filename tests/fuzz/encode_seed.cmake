# SPDX-License-Identifier: Zlib
#
# Encode the text-format seed IN as message TYPE of PROTO into OUT.
# PROTOC is the protoc command, its arguments separated by '|'.

string(REPLACE "|" ";" protoc "${PROTOC}")
execute_process(
  COMMAND ${protoc} "-I${ROOT}" "--encode=${TYPE}" "${PROTO}"
  INPUT_FILE "${IN}"
  OUTPUT_FILE "${OUT}"
  RESULT_VARIABLE result
)
if(NOT result EQUAL 0)
  file(REMOVE "${OUT}")
  message(FATAL_ERROR "cannot encode ${IN}")
endif()
