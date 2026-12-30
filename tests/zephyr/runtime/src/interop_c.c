/* SPDX-License-Identifier: Zlib */
/** \file
 *  \brief Encode and check the reference record with nanopb's C structures.
 */
#include <string.h>

#include <pb_decode.h>
#include <pb_encode.h>

#include "interop_c.h"
#include "src/c/interop.pb.h"

static void fill(interop_Record *r)
{
	r->id = 4242;
	r->kind = interop_Kind_KIND_B;
	strcpy(r->name, "eleven char");
	r->blob.size = 6;
	memcpy(r->blob.bytes, "\x01\x02\x03\x04\x05\x06", 6);
	r->items_count = 2;
	r->items[0].value = -5;
	strcpy(r->items[0].label, "first");
	r->items[1].value = 1000;
	r->has_ratio = true;
	r->ratio = 0.5f;
	r->which_payload = interop_Record_item_tag;
	r->payload.item.value = 7;
	strcpy(r->payload.item.label, "inner");
	r->kinds_count = 3;
	r->kinds[0] = interop_Kind_KIND_A;
	r->kinds[1] = interop_Kind_KIND_B;
	r->kinds[2] = interop_Kind_KIND_UNSPECIFIED;
	r->labels_count = 1;
	r->labels[0].key = 3;
	strcpy(r->labels[0].value, "three");
}

size_t interop_c_encode(uint8_t *buffer, size_t size)
{
	interop_Record r = interop_Record_init_zero;
	pb_ostream_t stream = pb_ostream_from_buffer(buffer, size);

	fill(&r);
	return pb_encode(&stream, interop_Record_fields, &r) ? stream.bytes_written : 0;
}

bool interop_c_check(const uint8_t *buffer, size_t size)
{
	interop_Record got = interop_Record_init_zero;
	interop_Record want = interop_Record_init_zero;
	uint8_t a[interop_Record_size];
	uint8_t b[interop_Record_size];
	pb_istream_t in = pb_istream_from_buffer(buffer, size);
	pb_ostream_t out_a = pb_ostream_from_buffer(a, sizeof(a));
	pb_ostream_t out_b = pb_ostream_from_buffer(b, sizeof(b));

	if (!pb_decode(&in, interop_Record_fields, &got)) {
		return false;
	}
	fill(&want);
	/* Compare by encoding again: structures may differ in padding. */
	return pb_encode(&out_a, interop_Record_fields, &got) &&
	       pb_encode(&out_b, interop_Record_fields, &want) &&
	       out_a.bytes_written == out_b.bytes_written && memcmp(a, b, out_a.bytes_written) == 0;
}

size_t interop_c_kind_size(void)
{
	return sizeof(interop_Kind);
}

bool interop_c_decode_kind(uint32_t value)
{
	uint8_t buffer[8];
	interop_KindHolder holder = interop_KindHolder_init_zero;
	pb_ostream_t out = pb_ostream_from_buffer(buffer, sizeof(buffer));
	pb_istream_t in;

	/* Field 1 as a varint: the tag, then the value. */
	if (!pb_encode_tag(&out, PB_WT_VARINT, 1) || !pb_encode_varint(&out, value)) {
		return false;
	}
	in = pb_istream_from_buffer(buffer, out.bytes_written);
	return pb_decode(&in, interop_KindHolder_fields, &holder);
}

size_t interop_c_record_max_size(void)
{
	return interop_Record_size;
}
