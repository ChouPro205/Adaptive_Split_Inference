/*
 * DPP controller, see ctrl.h. Rule numbers refer to controller_spec.md section 3.1; the arithmetic follows
 * g5sim/policies.py (class DPP, float32) term by term. Build with -ffp-contract=off and without -ffast-math.
 */
#include "ctrl.h"

#include <math.h>
#include <stddef.h>

#define EMA 0.3f
#define DBAR0_MS 800.0f
#define N_PRIOR 100U			/* weight in beats of DBAR0_MS in the long-run beat interval (v2.5) */
#define R_FLOOR 0.01f
#define MISS_CAP 0.05f
#define MAX_ROWS 13U			/* s0 in three encodings, s1..s9, s10 */

typedef struct {
	float t, e;			/* predicted latency and energy */
	float vt;			/* V.T/D */
	float sends;
	bool late;
	uint8_t action;
} opt_t;

typedef struct {
	opt_t o[MAX_ROWS];
	uint8_t n;
	bool empty;			/* no action meets the deadline: only the fastest one is left */
} opts_t;

void ctrl_init(ctrl_t *c, const ctrl_lut_t *lut, const ctrl_cfg_t *cfg)
{
	*c = (ctrl_t){.lut = lut, .cfg = *cfg, .b_nJ = cfg->b0_nJ, .eb = INFINITY, .r = 1.0f, .dbar = DBAR0_MS,
		      .last_conn = lut->base};
}

static float curve(const ctrl_lut_t *lut, const float *y, float x, float out)
{
	const uint16_t *k = lut->frame_B;
	uint8_t i = 1;

	if (x > k[lut->n_frame - 1U] && out > 0.0f) {
		return y[lut->n_frame - 1U] + out * (x - k[lut->n_frame - 1U]);
	}
	while (i < lut->n_frame - 1U && k[i] < x) {
		i++;			/* outside the knots: extend the first or the last segment */
	}
	return y[i - 1U] + (y[i] - y[i - 1U]) * (x - k[i - 1U]) / (float)(k[i] - k[i - 1U]);
}

/* T and E of one row (section 3.3). tq: predicted time in the edge queue. */
static void predict(const ctrl_t *c, uint8_t radio, const ctrl_row_t *w, float tq, float t_wait, float *t, float *e)
{
	const ctrl_lut_t *lut = c->lut;
	const ctrl_radio_t *rad = &lut->radio[radio];
	float idle = c->dbar - w->t_win_ms;

	*t = w->t_ms;
	*e = w->e_uJ;
	if (w->sends) {
		float b = w->frame_B / (floorf(c->r * 1000.0f + 0.5f) / 1000.0f);

		*t += curve(lut, &lut->t_curve[radio * lut->n_frame], b, rad->t_out) + tq;
		*e += curve(lut, &lut->e_curve[radio * lut->n_frame], b, 0.0f) + lut->dw_mW * tq;
	}
	*t += t_wait;
	*e += rad->p_mW * (idle > 0.0f ? idle : 0.0f);
}

/* Steps 4 to 6 without Z and Q_Y: what does not change while q, r and dbar stay the same. */
static void options(const ctrl_t *c, uint8_t radio, bool local_only, float tq, float t_wait, opts_t *out)
{
	const ctrl_radio_t *rad = &c->lut->radio[radio];
	opt_t fastest = {.t = INFINITY};

	out->n = 0;
	for (uint8_t i = 0; i < rad->n; i++) {
		const ctrl_row_t *w = &c->lut->row[rad->first + i];
		opt_t x = {.sends = w->sends ? 1.0f : 0.0f, .action = w->action};

		if (local_only && w->sends) {
			continue;
		}
		predict(c, radio, w, tq, t_wait, &x.t, &x.e);
		x.late = x.t > c->cfg.D_ms;
		x.vt = c->cfg.V * x.t / c->cfg.D_ms;
		if (x.t < fastest.t) {
			fastest = x;
		}
		if (!x.late) {
			out->o[out->n++] = x;
		}
	}
	out->empty = out->n == 0U;
	if (out->empty) {
		out->o[out->n++] = fastest;
	}
}

static const opt_t *argmin(const opts_t *s, float z, float qy, float inv_eb)
{
	const opt_t *best = &s->o[0];
	float best_obj = INFINITY;

	for (uint8_t i = 0; i < s->n && s->n > 1U; i++) {
		float obj = s->o[i].vt + z * s->o[i].e * inv_eb + qy * s->o[i].sends;

		if (obj < best_obj) {
			best_obj = obj;
			best = &s->o[i];
		}
	}
	return best;
}

/* The count guard of Y (M1): after n beats, sending one more would leave fewer than floor(p (n + 1)) local ones. */
static bool must_stay_local(const ctrl_cfg_t *cfg, uint32_t n, uint32_t n_local)
{
	return n_local < (uint32_t)((uint64_t)(n + 1U) * cfg->p_num / cfg->p_den);
}

static bool has_budget(const ctrl_t *c)
{
	return isfinite(c->eb) && c->eb > 0.0f;
}

/* Step 8 for the two virtual queues. */
static void queues(const ctrl_t *c, float *z, float *qy, float e, float sent)
{
	if (has_budget(c)) {
		*z = fmaxf(*z + e / c->eb - 1.0f, 0.0f);
	}
	*qy = fmaxf(*qy + sent - (1.0f - (float)c->cfg.p_num / (float)c->cfg.p_den), 0.0f);
}

/* Step 2: E_b from the battery, read in steps of 1 % of b(0), and the beats left (v2.5). */
static void refresh_budget(ctrl_t *c)
{
	int64_t step = c->cfg.b0_nJ / 100, b;
	float left, seen = (float)(c->tau_ms - c->tau0_ms);

	if (step == 0) {
		return;
	}
	b = c->b_nJ > 0 ? c->b_nJ / step * step : 0;
	b = b > 0 ? b : step / 2;	/* gauge reads 0: half a step (v2.1) */
	left = (float)(int32_t)(c->cfg.start_ms + c->cfg.horizon_ms - c->tau_ms);
	left = left * (float)(N_PRIOR + c->n) / ((float)N_PRIOR * DBAR0_MS + seen);
	c->eb = (float)b / 1000.0f / fmaxf(left, 1.0f);
}

static float queue_time(const ctrl_t *c, const ctrl_obs_t *o)
{
	return ((float)o->q + (o->busy ? 0.5f : 0.0f)) * (o->t_svc_ms > 0.0f ? o->t_svc_ms : c->lut->t_svc_ms);
}

/* Section 3.2: dry run of the next W beats in one state; mean energy per beat, late fraction, all beats local. */
static float forecast(const ctrl_t *c, uint8_t radio, float tq, float *miss, bool *all_local)
{
	opts_t free, local;
	float z = c->z, qy = c->qy, sum = 0.0f, inv_eb = has_budget(c) ? 1.0f / c->eb : 0.0f;
	uint32_t n = c->n, n_local = c->n_local, late = 0;

	options(c, radio, false, tq, 0.0f, &free);
	options(c, radio, true, tq, 0.0f, &local);
	*all_local = true;
	for (uint32_t i = 0; i < CTRL_W; i++) {
		const opts_t *s = must_stay_local(&c->cfg, n, n_local) ? &local : &free;
		const opt_t *x = argmin(s, z, qy, inv_eb);

		sum += x->e;
		late += s->empty || x->late;
		n++;
		if (x->sends > 0.0f) {
			*all_local = false;
		} else {
			n_local++;
		}
		queues(c, &z, &qy, x->e, x->sends);
	}
	*miss = (float)late / (float)CTRL_W;
	return sum / (float)CTRL_W;
}

static float switch_cost(const ctrl_t *c, uint8_t from, uint8_t to)
{
	const ctrl_lut_t *lut = c->lut;

	if (from == to) {
		return 0.0f;
	}
	if (from == CTRL_OFF) {
		return lut->e_link_uJ + (to == lut->base ? 0.0f : lut->radio[to].e_sw_uJ);
	}
	return lut->radio[to].e_sw_uJ;
}

/* Cost of going off and coming back to state r, with the beats forced local while reconnecting (v2.1). */
static float off_cost(const ctrl_t *c, uint8_t r)
{
	const ctrl_lut_t *lut = c->lut;
	const ctrl_radio_t *rad = &lut->radio[r];
	float e_local = INFINITY, e_best = INFINITY, t_link = lut->t_link_ms + (r == lut->base ? 0.0f : rad->t_sw_ms);

	for (uint8_t i = 0; i < rad->n; i++) {
		const ctrl_row_t *w = &lut->row[rad->first + i];
		float t, e;

		predict(c, r, w, 0.0f, 0.0f, &t, &e);
		if (!w->sends) {
			e_local = e;
		}
		if (t <= c->cfg.D_ms && e < e_best) {
			e_best = e;
		}
	}
	e_best = isfinite(e_best) ? e_best : e_local;
	return lut->e_sw_off_uJ + switch_cost(c, CTRL_OFF, r) + ceilf(t_link / c->dbar) * fmaxf(e_local - e_best, 0.0f);
}

static uint8_t pick_radio(ctrl_t *c, const ctrl_obs_t *o)
{
	const ctrl_lut_t *lut = c->lut;
	float tq = queue_time(c, o), best_score = INFINITY;
	bool best_late = true, best_local = false;
	uint8_t best = CTRL_KEEP;

	for (uint8_t r = 0; r < lut->n_radio; r++) {
		float miss, e, score;
		bool local, late;

		if ((c->cfg.radio_mask >> r & 1U) == 0U) {
			continue;
		}
		e = forecast(c, r, tq, &miss, &local);
		late = miss > MISS_CAP;
		score = late ? miss : e + switch_cost(c, o->radio, r) / (float)CTRL_W;
		if (best == CTRL_KEEP || late < best_late || (late == best_late && score < best_score)) {
			best = r;
			best_late = late;
			best_score = score;
			best_local = local;
		}
	}
	if (best == CTRL_KEEP) {
		return best;
	}
	if (best_local && (o->radio == CTRL_OFF ||
			   (float)CTRL_W * c->dbar * (lut->radio[best].p_mW - lut->radio[lut->n_radio].p_mW) >
				   off_cost(c, best))) {
		return CTRL_OFF;
	}
	c->last_conn = best;
	return best;
}

uint8_t ctrl_epoch(ctrl_t *c, const ctrl_obs_t *o)
{
	uint8_t want = CTRL_KEEP;

	if (c->n == 0U) {
		c->tau0_ms = o->tau_ms;
	} else {						/* 1 */
		c->dbar = (1.0f - EMA) * c->dbar + EMA * (float)(o->tau_ms - c->tau_ms);
	}
	c->tau_ms = o->tau_ms;
	if (o->relinked) {
		c->r = 1.0f;
		c->r_expired = true;
	}
	if (c->n % CTRL_K == 0U) {				/* 2 */
		refresh_budget(c);
	}
	if (c->n % CTRL_W == 0U) {				/* 3 */
		want = o->radio == CTRL_LINKING ? CTRL_KEEP : pick_radio(c, o);
	} else if (o->radio == CTRL_OFF && c->qy == 0.0f && (float)o->age_ms > (float)CTRL_W * c->dbar) {
		want = c->last_conn;
	}
	return want == o->radio ? CTRL_KEEP : want;
}

ctrl_action_t ctrl_select(ctrl_t *c, const ctrl_obs_t *o)
{
	bool up = o->radio != CTRL_OFF && o->radio != CTRL_LINKING;
	const opt_t *x;
	opts_t s;

	if (c->n % CTRL_K == 0U) {
		refresh_budget(c);	/* again: a radio change since ctrl_epoch() has drawn on the battery */
	}
	options(c, up ? o->radio : c->lut->n_radio, must_stay_local(&c->cfg, c->n, c->n_local), queue_time(c, o),
		(float)(o->start_ms - o->tau_ms), &s);
	x = argmin(&s, c->z, c->qy, has_budget(c) ? 1.0f / c->eb : 0.0f);
	c->e_pick = x->e;
	return (ctrl_action_t){.action = x->action, .sends = x->sends > 0.0f, .e_uJ = x->e};
}

void ctrl_charge(ctrl_t *c, float uJ)
{
	c->b_nJ -= (int64_t)(uJ * 1000.0f);
}

void ctrl_commit(ctrl_t *c, const ctrl_result_t *r)
{
	queues(c, &c->z, &c->qy, c->e_pick, r->sent ? 1.0f : 0.0f);
	c->n++;
	ctrl_charge(c, c->e_pick);
	if (r->sent) {
		c->r = fmaxf(c->r_expired ? r->goodput : (1.0f - EMA) * c->r + EMA * r->goodput, R_FLOOR);
		c->r_expired = false;
		c->n_unsent = 0;
	} else {
		c->n_local++;
		if (++c->n_unsent >= CTRL_W) {
			c->r = 1.0f;
			c->r_expired = true;
			c->n_unsent = 0;
		}
	}
}
