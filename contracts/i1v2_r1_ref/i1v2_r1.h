/*
 * I1 v2 addendum r1, device side in C: request encoder (encoded payload, batch, edge-state flag) and parser of
 * what the edge may send (response, error, EDGE_STATUS). Uses i1v2_crc32() of ../i1v2_ref/i1v2_codec.c.
 * No heap. Compared with i1v2_r1.py by test_i1v2_r1.py.
 */
#ifndef I1V2_R1_H
#define I1V2_R1_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define I1R1_FLAG_EDGE_STATE 0x0004u
#define I1R1_MSG_EDGE_STATUS 0x04u
#define I1R1_SPLIT_S0 256u
#define I1R1_SPLIT_S0C 272u
#define I1R1_ENC_RAW 0u
#define I1R1_ENC_RICE1 1u
#define I1R1_MAX_BEATS 16u
#define I1R1_STATE_BYTES 16u
#define I1R1_STATUS_FRAME 52u
#define I1R1_INVALID_PAYLOAD_ENCODING 0x0015u
#define I1R1_STATE_ACTIVE_JOB 0x01u
#define I1R1_STATE_SVC_VALID 0x02u

struct i1r1_state {
	uint8_t flags;
	uint16_t queue_jobs;
	uint32_t t_svc_us;
	uint32_t state_seq;
	uint32_t edge_time_ms;
};

enum i1r1_kind { I1R1_DROP = -1, I1R1_RESPONSE = 0, I1R1_ERROR = 1, I1R1_STATUS = 2 };

struct i1r1_rx {
	uint16_t status;      /* RESPONSE: 0; ERROR: the code */
	uint16_t beats;       /* RESPONSE: n */
	const uint8_t *logits; /* RESPONSE: n x 5 float32 LE inside the frame, N S V F Q */
	bool has_state;
	struct i1r1_state state;
};

/* Plain (never I2) request: n beats of C x L; quant_count = beats * channels scales as FP32 bits. Returns the
 * frame length, 0 when an argument or the capacity is wrong. payload may already sit at its place in out. */
size_t i1r1_encode_request(uint8_t *out, size_t capacity, uint32_t request_id, uint32_t model_profile_id,
			   uint16_t split_id, uint8_t encoding, uint16_t beats, uint16_t channels,
			   uint32_t length, const uint32_t *scale_bits, const uint8_t *payload,
			   size_t payload_length, bool want_state);
/* Offset of the payload in such a frame (to Rice-encode in place). */
size_t i1r1_payload_offset(uint16_t beats, uint16_t channels);
/* expected_request_id = 0 when no request is waiting: then only EDGE_STATUS is accepted. */
enum i1r1_kind i1r1_parse(const uint8_t *frame, size_t length, uint32_t expected_request_id,
			  uint16_t expected_beats, struct i1r1_rx *out);
/* true when a snapshot with state_seq = now is newer than the one kept (serial number arithmetic). */
bool i1r1_state_newer(uint32_t now, uint32_t kept);

#endif
