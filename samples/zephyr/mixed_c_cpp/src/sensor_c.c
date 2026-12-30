/* SPDX-License-Identifier: Zlib */
/** \file
 *  \brief Write and check telemetry records with nanopb's C structures.
 */
#include <string.h>

#include <pb_decode.h>
#include <pb_encode.h>

#include "sensor_c.h"
#include "src/mixed/v1/telemetry.pb.h"

size_t sensor_c_encode(uint8_t *buffer, size_t size)
{
	mixed_v1_Telemetry t = mixed_v1_Telemetry_init_zero;

	t.level = mixed_v1_Level_LEVEL_WARNING;
	strcpy(t.source, "c-module");
	t.track_count = 2;
	t.track[0].x = 10;
	t.track[0].y = -20;
	t.track[1].x = 30;
	t.track[1].y = -40;
	t.raw.size = 3;
	t.raw.bytes[0] = 0xde;
	t.raw.bytes[1] = 0xad;
	t.raw.bytes[2] = 0x01;
	t.which_value = mixed_v1_Telemetry_reading_tag;
	t.value.reading = 2.5f;

	pb_ostream_t stream = pb_ostream_from_buffer(buffer, size);

	if (!pb_encode(&stream, mixed_v1_Telemetry_fields, &t)) {
		return 0;
	}
	return stream.bytes_written;
}

bool sensor_c_check(const uint8_t *buffer, size_t size)
{
	mixed_v1_Telemetry t = mixed_v1_Telemetry_init_zero;
	pb_istream_t stream = pb_istream_from_buffer(buffer, size);

	if (!pb_decode(&stream, mixed_v1_Telemetry_fields, &t)) {
		return false;
	}
	return t.level == mixed_v1_Level_LEVEL_INFO && strcmp(t.source, "cpp-module") == 0 &&
	       t.track_count == 1 && t.track[0].x == -7 && t.track[0].y == 8 && t.raw.size == 2 &&
	       t.raw.bytes[0] == 0x55 && t.raw.bytes[1] == 0xaa &&
	       t.which_value == mixed_v1_Telemetry_note_tag &&
	       strcmp(t.value.note, "from C++") == 0;
}
