/*
 * Lab C (week 16, CH8): the operations of the plans in experiments/labc and their markers.
 *
 *   STATE   D4 pulse, D1 while the central grants PHY, data length and connection parameters, in that order (R18: the
 *           PHY request is the one that can fail; then nothing else has changed). Refused: the previous state is asked
 *           for again, 5 D4 pulses, and the BEATs of that visit are skipped
 *   IDLE    connected or off, nothing to send. D1 pulse of 100 us for every EDGE_STATUS received (C2b)
 *   BEAT    D4 CTRL, D0 HEAD, D1 ENC (s0-rice only), D2 TX, D3 WAIT; s10: D4, D0
 *   HEAD    D4, D0 only, also for the actions that are sent (C1)
 *   ENC     D4, then D1 around `value` Rice encodings of the beat
 *   RADIO   D4 pulse, D1 from the request to the base state ready (on) or to the disconnection (off)
 *   SECURE  D4 pulse, D1 until the link is encrypted (LE Secure Connections, no bond)
 *
 * BEAT, HEAD and ENC own a slot of LABC_SLOT_MS; the cycle starts `value` x 0.1 ms after the start of its slot (BEAT).
 * D4 is padded to CONFIG_LABC_CTRL_MIN_US, as in weeks 7 to 13. No retry anywhere.
 */
#ifndef LABC_CYCLE_H
#define LABC_CYCLE_H

#include <stdbool.h>
#include <stdint.h>

#include "labc_ops.h"

enum labc_op { LABC_STATE, LABC_IDLE, LABC_BEAT, LABC_HEAD, LABC_ENC, LABC_RADIO, LABC_SECURE, LABC_OPS };

enum labc_error {
	LABC_OK,
	LABC_E_ARGUMENT,
	LABC_E_HEAD,
	LABC_E_ENCODE,
	LABC_E_NOT_READY,
	LABC_E_TX,
	LABC_E_TIMEOUT,
	LABC_E_DISCONNECT,
	LABC_E_EDGE,			/* the edge answered with an error frame */
	LABC_E_REFUSED,			/* STATE, RADIO, SECURE: not granted in time */
	LABC_E_SKIPPED,			/* BEAT in a state that was refused */
	LABC_E_HCI,
	LABC_ERRORS
};

extern const char *const labc_op_names[LABC_OPS];
extern const char *const labc_error_names[LABC_ERRORS];

struct labc_result {
	unsigned index;
	uint8_t op, state, arg, sample;
	uint16_t value;
	enum labc_error error;
	uint8_t label;			/* s10 */
	uint16_t slot_late;		/* slots lost because the previous cycle ran past its own */
	uint32_t request_id;
	uint16_t body_length;		/* Rice body, 0 = raw */
	uint16_t frame_length, fragments;
	uint32_t enomem_retries, invalid;
	uint32_t logits_sha32;		/* first 4 bytes (BE) of SHA-256 of the 20 logit bytes: raw and Rice must agree */
	uint32_t ctrl_cycles, head_cycles, enc_cycles, tx_cycles, wait_cycles;
	uint32_t link_ms;		/* D1 of STATE, RADIO, SECURE */
	uint32_t status_frames;		/* EDGE_STATUS received during this op */
	uint16_t interval_1250us, latency, tx_data_len;	/* read back after STATE, RADIO */
	uint8_t tx_phy, rx_phy;
	bool encrypted;
};

const char *labc_session(void);
unsigned labc_entries(void);
const char *labc_plan_sha256(void);
void labc_plan_digest(char out[65]);
const char *labc_beats_sha256(void);
unsigned labc_beats(void);
const float *labc_input(unsigned beat);
uint16_t labc_rice_body_of(unsigned beat);	/* length listed in beats.csv */

uint32_t labc_cycles_now(void);
void labc_cycle_init(void);
void labc_run_entry(unsigned index, struct labc_result *r);
void labc_run_op(uint8_t op, uint8_t state, uint8_t arg, uint8_t sample, uint16_t value, struct labc_result *r);

#endif
