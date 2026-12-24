/* See i1v2_r1.h. */
#include "i1v2_r1.h"

#include <string.h>

#include "i1v2_codec.h"

#define PREFIX 32u
#define RESPONSE_META 8u

static uint16_t get16(const uint8_t *p)
{
	return (uint16_t)(p[0] | ((uint16_t)p[1] << 8));
}

static uint32_t get32(const uint8_t *p)
{
	return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void put16(uint8_t *p, uint16_t v)
{
	p[0] = (uint8_t)v;
	p[1] = (uint8_t)(v >> 8);
}

static void put32(uint8_t *p, uint32_t v)
{
	put16(p, (uint16_t)v);
	put16(p + 2, (uint16_t)(v >> 16));
}

size_t i1r1_payload_offset(uint16_t beats, uint16_t channels)
{
	return I1V2_FIXED_HEADER + PREFIX + 8u * (size_t)beats * channels;
}

size_t i1r1_encode_request(uint8_t *out, size_t capacity, uint32_t request_id, uint32_t model_profile_id,
			   uint16_t split_id, uint8_t encoding, uint16_t beats, uint16_t channels,
			   uint32_t length, const uint32_t *scale_bits, const uint8_t *payload,
			   size_t payload_length, bool want_state)
{
	if (out == NULL || scale_bits == NULL || payload == NULL || request_id == 0u || beats == 0u ||
	    beats > I1R1_MAX_BEATS || (beats > 1u && split_id != I1R1_SPLIT_S0) || channels == 0u ||
	    channels > 64u || length == 0u || length > 5760u || payload_length == 0u ||
	    payload_length > 5760u || encoding > I1R1_ENC_RICE1 ||
	    (split_id == I1R1_SPLIT_S0C && encoding != I1R1_ENC_RICE1) ||
	    (encoding == I1R1_ENC_RICE1 && split_id != I1R1_SPLIT_S0 && split_id != I1R1_SPLIT_S0C)) {
		return 0;
	}
	const uint32_t elements = (uint32_t)beats * channels * length;
	const uint32_t scales = (uint32_t)beats * channels;
	const size_t offset = i1r1_payload_offset(beats, channels);
	const size_t total = offset + payload_length + I1V2_CRC_BYTES;
	if (total > capacity || (encoding == I1R1_ENC_RAW && payload_length != elements)) {
		return 0;
	}
	memmove(out + offset, payload, payload_length);
	memcpy(out, "I1PK", 4);
	out[4] = 2u;
	out[5] = 0x01u;
	put16(out + 6, want_state ? I1R1_FLAG_EDGE_STATE : 0u);
	put16(out + 8, (uint16_t)offset);
	put16(out + 10, 0u);
	put32(out + 12, (uint32_t)total);
	put32(out + 16, request_id);
	put32(out + 20, (uint32_t)offset - I1V2_FIXED_HEADER);
	put32(out + 24, (uint32_t)payload_length);
	put32(out + 28, 0u);
	uint8_t *m = out + I1V2_FIXED_HEADER;
	put32(m, model_profile_id);
	put16(m + 4, split_id);
	m[6] = 0x02u;
	m[7] = 0x01u;
	m[8] = 3u;
	m[9] = 0x02u;
	m[10] = beats > 1u ? 0u : 1u;
	m[11] = encoding;
	put32(m + 12, elements);
	put32(m + 16, beats);
	put32(m + 20, channels);
	put32(m + 24, length);
	put32(m + 28, scales);
	for (uint32_t i = 0; i < scales; ++i) {
		put32(m + PREFIX + 4u * i, scale_bits[i]);
		put32(m + PREFIX + 4u * scales + 4u * i, 0u);
	}
	put32(out + total - I1V2_CRC_BYTES, i1v2_crc32(out, total - I1V2_CRC_BYTES));
	return total;
}

static bool read_state(const uint8_t *p, struct i1r1_state *s)
{
	if (p[0] != 1u || (p[1] & ~(I1R1_STATE_ACTIVE_JOB | I1R1_STATE_SVC_VALID)) != 0u) {
		return false;
	}
	s->flags = p[1];
	s->queue_jobs = get16(p + 2);
	s->t_svc_us = get32(p + 4);
	s->state_seq = get32(p + 8);
	s->edge_time_ms = get32(p + 12);
	return ((s->flags & I1R1_STATE_SVC_VALID) != 0u) == (s->t_svc_us != 0u);
}

enum i1r1_kind i1r1_parse(const uint8_t *p, size_t length, uint32_t expected_request_id,
			  uint16_t expected_beats, struct i1r1_rx *out)
{
	if (p == NULL || out == NULL || length < I1V2_FIXED_HEADER + I1V2_CRC_BYTES || length > 6380u ||
	    memcmp(p, "I1PK", 4) != 0 || get32(p + 12) != length) {
		return I1R1_DROP;
	}
	const uint8_t type = p[5];
	const uint16_t flags = get16(p + 6), header_length = get16(p + 8);
	const uint32_t id = get32(p + 16), meta = get32(p + 20), payload = get32(p + 24);
	if (p[4] != 2u || get16(p + 10) != 0u || get32(p + 28) != 0u || meta > 24u ||
	    header_length != I1V2_FIXED_HEADER + meta || payload > 5760u ||
	    length != (size_t)header_length + payload + I1V2_CRC_BYTES ||
	    get32(p + length - I1V2_CRC_BYTES) != i1v2_crc32(p, length - I1V2_CRC_BYTES)) {
		return I1R1_DROP;
	}
	const uint8_t *m = p + I1V2_FIXED_HEADER;
	memset(out, 0, sizeof(*out));
	if (type == I1R1_MSG_EDGE_STATUS) {
		if (flags != 0u || id != 0u || meta != I1R1_STATE_BYTES || payload != 0u ||
		    !read_state(m, &out->state)) {
			return I1R1_DROP;
		}
		out->has_state = true;
		return I1R1_STATUS;
	}
	if ((type != 0x02u && type != 0x03u) || expected_request_id == 0u || id != expected_request_id ||
	    (flags != 0u && flags != I1R1_FLAG_EDGE_STATE)) {
		return I1R1_DROP;
	}
	out->has_state = flags == I1R1_FLAG_EDGE_STATE;
	if (meta != RESPONSE_META + (out->has_state ? I1R1_STATE_BYTES : 0u) ||
	    (out->has_state && !read_state(m + RESPONSE_META, &out->state))) {
		return I1R1_DROP;
	}
	out->status = get16(m);
	const uint32_t count = get32(m + 4);
	if (type == 0x03u) {
		return out->status == 0u || out->status > I1R1_INVALID_PAYLOAD_ENCODING || m[2] != 0u ||
				       m[3] != 0u || count != 0u || payload != 0u
			       ? I1R1_DROP
			       : I1R1_ERROR;
	}
	if (out->status != 0u || m[2] != 0x02u || m[3] != 0x02u || expected_beats == 0u ||
	    expected_beats > I1R1_MAX_BEATS || count != 5u * (uint32_t)expected_beats ||
	    payload != 4u * count) {
		return I1R1_DROP;
	}
	out->beats = expected_beats;
	out->logits = p + header_length;
	for (uint32_t i = 0; i < count; ++i) {
		if (((get32(out->logits + 4u * i) >> 23) & 0xffu) == 0xffu) {
			return I1R1_DROP;
		}
	}
	return I1R1_RESPONSE;
}

bool i1r1_state_newer(uint32_t now, uint32_t kept)
{
	const uint32_t d = now - kept;
	return d != 0u && d < 0x80000000u;
}
