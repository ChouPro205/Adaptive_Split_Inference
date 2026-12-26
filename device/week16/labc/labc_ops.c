/* See labc_ops.h. The FP32 path is week10/ble_cycle.c ble_head() (hash-locked) with the split of the action. */
#include "labc_ops.h"

#include <string.h>

#include "head_fast.h"
#include "head_int8.h"
#include "i1v2_r1.h"
#include "packets.h"
#include "quantization.h"
#include "rice_v1.h"

const char *const labc_action_names[LABC_ACTIONS] = {"s0-raw", "s0-rice", "s2-int8", "s10-fp32", "s10-int8"};

static const uint8_t split_of[LABC_ACTIONS] = {0u, 0u, 2u, 10u, 10u};

static int8_t q_buf[LABC_MAX_VALUES];
static uint8_t scale_le_buf[2u * LABC_MAX_CHANNELS];
static uint32_t scale_bits_buf[LABC_MAX_CHANNELS];

static int head_int8(const float *x, struct labc_out *out)
{
	struct head_int8_result r;

	if (head_int8_run(x, &r, NULL, NULL) != 0) {
		return -1;
	}
	for (unsigned c = 0; c < LABC_CLASSES; ++c) {
		out->logit_bits[c] = (uint32_t)(int32_t)r.logits[c];
	}
	out->label = r.label;
	return 0;
}

int labc_head(unsigned action, const float x[LABC_INPUT_LENGTH], struct labc_out *out)
{
	struct week4_result r;

	if (action >= LABC_ACTIONS) {
		return -3;
	}
	*out = (struct labc_out){.action = (uint8_t)action, .label = LABC_NO_LABEL};
	if (action == LABC_S10_INT8) {
		return head_int8(x, out);
	}
	if (head_fast_run(split_of[action], x, &r) != 0) {
		return -1;
	}
	if (action == LABC_S10_FP32) {
		if (r.shape.count != LABC_CLASSES) {
			return -1;
		}
		out->label = 0;
		for (unsigned c = 0; c < LABC_CLASSES; ++c) {
			memcpy(&out->logit_bits[c], &r.values[c], sizeof(uint32_t));
			if (r.values[c] > r.values[out->label]) {
				out->label = (uint8_t)c;
			}
		}
		/* No return here: weeks 9 to 13 quantize the 5 logits inside D0 as well, and E_dev must stay comparable. */
	}
	const unsigned channels = r.shape.dims[1];
	const unsigned length = r.shape.rank == 3U ? r.shape.dims[2] : 1U;

	if (channels > LABC_MAX_CHANNELS || r.shape.count > LABC_MAX_VALUES || channels * length != r.shape.count) {
		return -1;
	}
	if (week5_quantize(r.values, r.shape.count, 1, channels, length, q_buf, sizeof(q_buf), scale_le_buf,
			   sizeof(scale_le_buf)) != WEEK5_OK) {
		return -2;
	}
	for (unsigned c = 0; c < channels; ++c) {
		const uint16_t half = (uint16_t)(scale_le_buf[2u * c] | (scale_le_buf[2u * c + 1u] << 8));
		const float value = week5_f16_to_f32(half);

		memcpy(&scale_bits_buf[c], &value, sizeof(value));
	}
	out->channels = (uint16_t)channels;
	out->length = length;
	out->q = q_buf;
	out->scale_bits = scale_bits_buf;
	return 0;
}

int labc_encode(const struct labc_out *t, uint8_t *frame, size_t capacity)
{
	const size_t offset = i1r1_payload_offset(1u, t->channels);
	uint8_t k;

	if (t->action != LABC_S0_RICE || t->length != LABC_INPUT_LENGTH || capacity < offset + LABC_INPUT_LENGTH) {
		return -1;
	}
	/* One byte less than the raw payload: a body of 360 B or more is not sent (addendum r1 2.2). */
	const int n = rice1_encode(t->q, t->length, frame + offset, LABC_INPUT_LENGTH - 1u, &k);

	return n == RICE1_E_CAPACITY ? 0 : n;
}

size_t labc_frame(const struct labc_out *t, int body_length, uint32_t request_id, bool want_state, uint8_t *frame,
		  size_t capacity)
{
	const bool rice = body_length > 0;
	const size_t values = (size_t)t->channels * t->length;

	if (!labc_sends(t->action) || body_length < 0) {
		return 0;
	}
	return i1r1_encode_request(frame, capacity, request_id, PKT_MODEL_PROFILE_ID, (uint16_t)(256u + split_of[t->action]),
				   rice ? I1R1_ENC_RICE1 : I1R1_ENC_RAW, 1u, t->channels, t->length, t->scale_bits,
				   rice ? frame + i1r1_payload_offset(1u, t->channels) : (const uint8_t *)t->q,
				   rice ? (size_t)body_length : values, want_state);
}
