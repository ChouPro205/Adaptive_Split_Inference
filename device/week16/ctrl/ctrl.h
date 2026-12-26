/*
 * DPP controller of the G5 protocol on the nRF52840 (CH9): experiments/g5_sim/controller_spec.md section 7, protocol v2.6.
 * Per beat it picks the split (send at s0..s9 or run s10 locally); every CTRL_W beats it picks the radio state.
 * No radio, timer or Flash access and no allocation: the firmware measures, calls these four functions and acts.
 *
 *   want = ctrl_epoch(c, &o);      every beat; want != CTRL_KEEP: ask the radio for that state, ctrl_charge() what the
 *                                  change cost, then observe again
 *   act  = ctrl_select(c, &o);     in the CTRL phase
 *   ctrl_commit(c, &r);            after the beat
 */
#ifndef CTRL_H
#define CTRL_H

#include <stdbool.h>
#include <stdint.h>

#define CTRL_W 50U			/* beats per radio epoch */
#define CTRL_K 100U			/* beats per energy budget; a multiple of CTRL_W */
#define CTRL_OFF 0xFEU			/* radio states next to the table index: off, reconnecting */
#define CTRL_LINKING 0xFDU
#define CTRL_KEEP 0xFFU			/* ctrl_epoch: no change wanted */

/* One action in one radio state. T and E without the queue, the idle baseline and the part that follows the frame
 * length: t_ms + t_curve(B / r), e_uJ + e_curve(B / r).
 */
typedef struct {
	float frame_B, t_ms, e_uJ, t_win_ms;	/* t_win: CTRL + head + codec, i.e. outside the idle baseline */
	uint8_t action;				/* index in ctrl_action_names[] */
	uint8_t sends;
} ctrl_row_t;

typedef struct {
	float p_mW, e_sw_uJ, t_sw_ms;		/* baseline power; entering this state from another connected state */
	float t_out;				/* ms/B beyond the longest measured frame (protocol v2.6, U1) */
	uint8_t first, n;			/* rows, in tie-break order */
} ctrl_radio_t;

typedef struct {
	const ctrl_radio_t *radio;		/* n_radio connected states sorted by name, then `off` */
	const ctrl_row_t *row;
	const uint16_t *frame_B;		/* n_frame knots shared by all curves */
	const float *t_curve, *e_curve;		/* [n_radio][n_frame]: ms, uJ */
	float t_switch_ms, dw_mW, t_svc_ms, e_link_uJ, t_link_ms, e_sw_off_uJ;
	uint8_t n_radio, n_frame, base;		/* base: the state a reconnection comes back in */
} ctrl_lut_t;

typedef struct {
	float V, D_ms;
	uint32_t p_num, p_den;			/* at least p_num / p_den of the beats stay local */
	uint32_t start_ms, horizon_ms;		/* run start and length H on the clock of tau_ms */
	int64_t b0_nJ;				/* battery at the start; 0 = no energy constraint */
	uint16_t radio_mask;			/* allowed connected states, bit = table index */
} ctrl_cfg_t;

typedef struct {
	uint32_t tau_ms, start_ms;		/* beat arrival; when its processing can start */
	uint32_t age_ms;			/* since the last edge status was received */
	float t_svc_ms;				/* 0 = no status yet */
	uint16_t q;				/* jobs waiting at the edge */
	uint8_t busy;
	uint8_t radio;				/* state in use: table index, CTRL_OFF or CTRL_LINKING */
	uint8_t relinked;			/* a reconnection completed since the last call */
} ctrl_obs_t;

typedef struct {
	bool sent;
	float goodput;				/* of this transmission against nominal, 0.01..1 */
} ctrl_result_t;

typedef struct {
	uint8_t action;
	bool sends;
	float e_uJ;				/* predicted energy of the beat, idle baseline included */
} ctrl_action_t;

typedef struct {
	const ctrl_lut_t *lut;
	ctrl_cfg_t cfg;
	int64_t b_nJ;				/* virtual battery (protocol 7.1) */
	uint32_t n, n_local, tau0_ms, tau_ms;
	float z, qy, eb, r, dbar;
	float e_pick;
	uint8_t last_conn, n_unsent;
	bool r_expired;
} ctrl_t;

void ctrl_init(ctrl_t *c, const ctrl_lut_t *lut, const ctrl_cfg_t *cfg);
uint8_t ctrl_epoch(ctrl_t *c, const ctrl_obs_t *o);
ctrl_action_t ctrl_select(ctrl_t *c, const ctrl_obs_t *o);
void ctrl_commit(ctrl_t *c, const ctrl_result_t *r);
void ctrl_charge(ctrl_t *c, float uJ);	/* energy outside the beats, at once: radio change, reconnection */

#endif
