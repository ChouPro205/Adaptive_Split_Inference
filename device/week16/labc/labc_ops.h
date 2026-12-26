/*
 * Lab C (week 16, CH8): what one beat computes on the device, without Zephyr, radio or markers, so the host test
 * compiles the same file. Actions of experiments/labc: s0 raw, s0 Rice, s2, s10 FP32, s10 INT8.
 */
#ifndef LABC_OPS_H
#define LABC_OPS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define LABC_INPUT_LENGTH 360u
#define LABC_CLASSES 5u
#define LABC_MAX_CHANNELS 64u
#define LABC_MAX_VALUES 5760u
#define LABC_FRAME_MAX 6380u		/* binding v1 */
#define LABC_NO_LABEL 0xFFu

enum labc_action { LABC_S0_RAW, LABC_S0_RICE, LABC_S2, LABC_S10_FP32, LABC_S10_INT8, LABC_ACTIONS };

extern const char *const labc_action_names[LABC_ACTIONS];

struct labc_out {
	uint8_t action;
	uint8_t label;				/* s10: first index of the largest logit; else LABC_NO_LABEL */
	uint16_t channels;			/* sent actions: C x L INT8 values, one scale per channel */
	uint32_t length;
	const int8_t *q;
	const uint32_t *scale_bits;		/* FP16 scales widened to FP32 bits, as I1 v2 carries them */
	uint32_t logit_bits[LABC_CLASSES];	/* s10-fp32: float32 bits; s10-int8: the INT8 logits */
};

static inline bool labc_sends(unsigned action)
{
	return action <= LABC_S2;
}

/* Phase D0: head and quantization. 0, or a negative number. The result lives until the next call. */
int labc_head(unsigned action, const float x[LABC_INPUT_LENGTH], struct labc_out *out);
/* Phase D1 of s0-rice: the RICE-V1 body, at its place in frame. Body length; 0 = send the raw values (it would
 * not be shorter); negative = error. */
int labc_encode(const struct labc_out *t, uint8_t *frame, size_t capacity);
/* Phase D2: the I1 v2 r1 request; body_length = what labc_encode() returned, 0 for a raw payload. 0 on error. */
size_t labc_frame(const struct labc_out *t, int body_length, uint32_t request_id, bool want_state, uint8_t *frame,
		  size_t capacity);

#endif
