/* See labc_cycle.h. BEAT is week10/ble_cycle.c exchange() with an I1 v2 r1 frame; STATE is week11/link_cycle.c
 * apply() with the PHY asked first and the previous state restored after a refusal. */
#include "labc_cycle.h"

#include <errno.h>
#include <string.h>

#include <cmsis_core.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/util.h>

#include "marker_ctrl.h"
#include "markers.h"
#include "sha256.h"
/* The only translation unit that includes the beats and the plan. */
#include "labc_plan_bytes.h"
#include "week16_labc_inputs.h"

#define CPU_HZ 64000000u
#define REFUSED_PULSES 5u
#define CENTRAL_SETTLE_MS 500	/* from a new connection to the first request of the dongle */
#define MARKER_LINK MARKER_PROTECTION	/* D1: link procedure, Rice encoder or received status, told apart by the plan */

BUILD_ASSERT(LABC_PLAN_RADIO == IS_ENABLED(CONFIG_BT), "this session needs the other variant (radio or not)");

/* Kept in every image, also without a console (check_week16_labc_build.py). */
static const char beats_tag[] = "LABC_BEATS_SHA256=" LABC_BEATS_SHA256;
static const char plan_tag[] = "LABC_PLAN_SHA256=" LABC_PLAN_SHA256;

const char *const labc_op_names[LABC_OPS] = {"STATE", "IDLE", "BEAT", "HEAD", "ENC", "RADIO", "SECURE"};
const char *const labc_error_names[LABC_ERRORS] = {"OK", "ARGUMENT", "HEAD", "ENCODE", "NOT_READY", "TX", "TIMEOUT",
						   "DISCONNECT", "EDGE", "REFUSED", "SKIPPED", "HCI"};

static uint8_t frame_buf[LABC_FRAME_MAX];
static int64_t next_slot;		/* ticks; 0 = the next slot starts now */

const char *labc_session(void)
{
	return LABC_SESSION;
}

unsigned labc_entries(void)
{
	return LABC_PLAN_ENTRIES;
}

const char *labc_plan_sha256(void)
{
	return LABC_PLAN_SHA256;
}

void labc_plan_digest(char out[65])
{
	labc_plan_digest_hex(out);
}

const char *labc_beats_sha256(void)
{
	return LABC_BEATS_SHA256;
}

unsigned labc_beats(void)
{
	return LABC_BEATS;
}

uint16_t labc_rice_body_of(unsigned beat)
{
	return labc_rice_body[beat];
}

const float *labc_input(unsigned beat)
{
	return labc_beat_values[beat];
}

uint32_t labc_cycles_now(void)
{
	__asm__ volatile("" ::: "memory");
	const uint32_t cycles = DWT->CYCCNT;
	__asm__ volatile("" ::: "memory");
	return cycles;
}

static uint32_t ctrl_begin(void)
{
	marker_ctrl_on();
	return labc_cycles_now();
}

/* D4: one pulse of at least CONFIG_LABC_CTRL_MIN_US, so that 100 kS/s sampling sees it. Returns the falling edge. */
static uint32_t ctrl_end(uint32_t t0, struct labc_result *r)
{
	while (labc_cycles_now() - t0 < (uint32_t)CONFIG_LABC_CTRL_MIN_US * (CPU_HZ / 1000000u)) {
	}
	const uint32_t t1 = labc_cycles_now();

	marker_ctrl_off();
	r->ctrl_cycles = t1 - t0;
	return t1;
}

/* ------------------------------------------------------------------ radio */

#if defined(CONFIG_BT)
#include <zephyr/bluetooth/conn.h>
#include <zephyr/random/random.h>

#include "ble_link.h"
#include "frag.h"
#include "i1v2_r1.h"

static uint32_t last_request_id;
static bool link_started;
static int current_state = -1;		/* state in force, -1 = not connected or unknown */
static uint32_t state_connection;	/* link_disconnections() when it was set */
static bool secure_wanted;		/* SECURE of the plan, until the next RADIO */
static bool link_encrypted(void);

static uint32_t next_request_id(void)
{
	while (last_request_id == 0u || last_request_id == UINT32_MAX) {
		(void)sys_csrand_get(&last_request_id, sizeof(last_request_id));
	}
	return ++last_request_id == UINT32_MAX ? (last_request_id = 1u) : last_request_id;
}

/* Everything the edge sent outside an exchange: count EDGE_STATUS (a D1 pulse each), drop the rest. */
static void take_status(struct labc_result *r, bool pulse)
{
	const uint8_t *frame;
	uint16_t length;
	uint8_t stream;

	while (link_rx_take(&frame, &length, &stream)) {
		struct i1r1_rx rx;

		if (stream == FRAG_STREAM_I1 && i1r1_parse(frame, length, 0u, 1u, &rx) == I1R1_STATUS) {
			r->status_frames++;
			if (pulse) {
				marker_on(MARKER_LINK);
				k_busy_wait(100);
				marker_off(MARKER_LINK);
			}
		}
		link_rx_release();
	}
}

static bool params_ok(const struct link_info *li, const struct labc_state *s)
{
	return li->interval_1250us == s->interval_1250us && li->latency == s->latency && li->timeout_10ms == s->timeout_10ms;
}

static bool phy_ok(const struct link_info *li, const struct labc_state *s)
{
	return li->tx_phy == link_gap_phy(s->phy) && li->rx_phy == link_gap_phy(s->phy);
}

static bool len_ok(const struct link_info *li, const struct labc_state *s)
{
	return li->tx_data_len == s->tx_octets;
}

static bool wait_for(bool (*done)(const struct link_info *, const struct labc_state *), const struct labc_state *s,
		     uint32_t deadline, uint32_t disconnections)
{
	for (;;) {
		struct link_info li;

		link_get_info(&li);
		if (done(&li, s)) {
			return true;
		}
		if (link_disconnections() != disconnections || (int32_t)(k_uptime_get_32() - deadline) >= 0) {
			return false;
		}
		(void)k_sem_take(&link_wake, K_MSEC(50));
	}
}

static enum labc_error apply(const struct labc_state *s)
{
	const uint32_t disconnections = link_disconnections();
	const uint32_t deadline = k_uptime_get_32() + CONFIG_LABC_STATE_TIMEOUT_MS;
	struct link_info li;
	int8_t selected = 0;

	link_get_info(&li);
	if (!li.connected) {
		return LABC_E_NOT_READY;
	}
	if (!phy_ok(&li, s)) {
		if (link_request_phy(s->phy) != 0) {
			return LABC_E_HCI;
		}
		if (!wait_for(phy_ok, s, deadline, disconnections)) {
			goto refused;
		}
	}
	link_get_info(&li);
	if (!len_ok(&li, s)) {
		if (link_request_data_len(s->tx_octets) != 0) {
			return LABC_E_HCI;
		}
		if (!wait_for(len_ok, s, deadline, disconnections)) {
			goto refused;
		}
	}
	link_get_info(&li);
	if (!params_ok(&li, s)) {
		if (link_request_conn_params(s->interval_1250us, s->interval_1250us, s->latency, s->timeout_10ms) != 0) {
			return LABC_E_HCI;
		}
		if (!wait_for(params_ok, s, deadline, disconnections)) {
			goto refused;
		}
	}
	if (link_set_tx_power(s->tx_power_dbm, &selected) != 0 || selected != s->tx_power_dbm ||
	    link_set_latency_mode(LINK_LATENCY_ENABLE) != 0) {
		return LABC_E_HCI;
	}
	return LABC_OK;
refused:
	return link_disconnections() != disconnections ? LABC_E_DISCONNECT : LABC_E_REFUSED;
}

static void set_state(int state)
{
	current_state = state;
	state_connection = link_disconnections();
}

/* A new connection starts from the central's defaults. */
static int state_in_force(void)
{
	return link_ready() && link_disconnections() == state_connection ? current_state : -1;
}

/* Connected, subscribed, ATT MTU of the build. timeout_ms = 0: wait for the operator to start the edge. */
static bool wait_ready(uint32_t timeout_ms)
{
	const uint32_t t0 = k_uptime_get_32();

	while (!(link_ready() && link_mtu() >= CONFIG_BT_L2CAP_TX_MTU)) {
		if (timeout_ms != 0u && k_uptime_get_32() - t0 >= timeout_ms) {
			return false;
		}
		(void)k_sem_take(&link_wake, K_MSEC(50));
	}
	return true;
}

static void read_back(struct labc_result *r)
{
	struct link_info li;

	link_get_info(&li);
	r->interval_1250us = li.interval_1250us;
	r->latency = li.latency;
	r->tx_data_len = li.tx_data_len;
	r->tx_phy = li.tx_phy;
	r->rx_phy = li.rx_phy;
}

static void refused_signature(void)
{
	for (unsigned i = 0; i < REFUSED_PULSES; ++i) {
		k_busy_wait(1000);
		marker_ctrl_on();
		k_busy_wait(1000);
		marker_ctrl_off();
	}
}

static void run_state(uint8_t state, struct labc_result *r)
{
	(void)wait_ready(CONFIG_LABC_RECONNECT_TIMEOUT_MS);	/* only after an unwanted disconnection */
	const int before = state_in_force();

	(void)ctrl_end(ctrl_begin(), r);
	marker_on(MARKER_LINK);
	const uint32_t m0 = k_uptime_get_32();

	r->error = apply(&labc_states[state]);
	r->link_ms = k_uptime_get_32() - m0;
	marker_off(MARKER_LINK);
	set_state(r->error == LABC_OK ? state : -1);
	if (r->error != LABC_OK) {
		refused_signature();
		/* R18: keep the old state. Usually nothing to do, because the PHY was asked first. */
		if (before >= 0 && apply(&labc_states[before]) == LABC_OK) {
			set_state(before);
		}
	}
	read_back(r);
	k_msleep(CONFIG_LABC_STATE_SETTLE_MS);
}

static bool radio_needed_later(unsigned index)
{
	for (unsigned i = index + 1u; i < LABC_PLAN_ENTRIES; ++i) {
		if (labc_plan[i].op == LABC_RADIO && labc_plan[i].arg != 0u) {
			return true;
		}
	}
	return false;
}

static void run_radio(bool on, struct labc_result *r)
{
	(void)ctrl_end(ctrl_begin(), r);
	marker_on(MARKER_LINK);
	const uint32_t m0 = k_uptime_get_32();

	secure_wanted = false;
	if (on) {
		const bool first = !link_started;

		if (first) {
			if (link_init() != 0) {
				r->error = LABC_E_HCI;
				goto out;
			}
			link_rx_configure(1u << FRAG_STREAM_I1);
			link_started = true;
		}
		if (!wait_ready(first ? 0u : CONFIG_LABC_RECONNECT_TIMEOUT_MS)) {
			r->error = LABC_E_REFUSED;
			goto out;
		}
		/* The central may still be changing the parameters of the new connection. A PHY request at that
		 * moment ended the link with 0x23 (laptop, 26/12: 3 of 3 such cases). */
		k_msleep(CENTRAL_SETTLE_MS);
		r->error = apply(&labc_states[0]);
		set_state(r->error == LABC_OK ? 0 : -1);
	} else {
		const uint32_t disconnections = link_disconnections();
		/* The last "off" of a plan closes advertising too; before a later "on" it stays open. */
		const int err = radio_needed_later(r->index) ? link_drop() : link_disconnect();

		set_state(-1);
		r->error = err == 0 ? LABC_OK : LABC_E_HCI;
		while (err == 0 && link_disconnections() == disconnections) {
			if (k_uptime_get_32() - m0 >= CONFIG_LABC_RECONNECT_TIMEOUT_MS) {
				r->error = LABC_E_TIMEOUT;
				break;
			}
			(void)k_sem_take(&link_wake, K_MSEC(50));
		}
	}
out:
	r->link_ms = k_uptime_get_32() - m0;
	marker_off(MARKER_LINK);
	read_back(r);
	if (r->error != LABC_OK) {
		refused_signature();
	}
	if (on) {
		k_msleep(CONFIG_LABC_STATE_SETTLE_MS);
	}
}

#if defined(CONFIG_BT_SMP)
static atomic_t security_level;
static struct bt_conn *secure_conn;

static void on_connected(struct bt_conn *conn, uint8_t err)
{
	atomic_set(&security_level, 0);
	if (err == 0u && secure_conn == NULL) {
		secure_conn = bt_conn_ref(conn);
	}
}

static void on_disconnected(struct bt_conn *conn, uint8_t reason)
{
	ARG_UNUSED(reason);
	atomic_set(&security_level, 0);
	if (secure_conn == conn) {
		bt_conn_unref(secure_conn);
		secure_conn = NULL;
	}
}

static void on_security(struct bt_conn *conn, bt_security_t level, enum bt_security_err err)
{
	ARG_UNUSED(conn);
	atomic_set(&security_level, err == BT_SECURITY_ERR_SUCCESS ? (int)level : -1);
	k_sem_give(&link_wake);
}

BT_CONN_CB_DEFINE(labc_security_callbacks) = {
	.connected = on_connected,
	.disconnected = on_disconnected,
	.security_changed = on_security,
};

static bool link_encrypted(void)
{
	return atomic_get(&security_level) >= BT_SECURITY_L2;
}

/* Just Works with LE Secure Connections: encryption without authentication (protocol 18 says what it protects). */
static void run_secure(struct labc_result *r)
{
	(void)ctrl_end(ctrl_begin(), r);
	marker_on(MARKER_LINK);
	const uint32_t m0 = k_uptime_get_32();
	const int err = secure_conn == NULL ? -ENOTCONN : bt_conn_set_security(secure_conn, BT_SECURITY_L2);

	secure_wanted = true;

	r->error = err == 0 ? LABC_OK : LABC_E_HCI;
	while (err == 0 && !link_encrypted()) {
		if (atomic_get(&security_level) < 0 || secure_conn == NULL ||
		    k_uptime_get_32() - m0 >= CONFIG_LABC_RECONNECT_TIMEOUT_MS) {
			r->error = LABC_E_REFUSED;
			break;
		}
		(void)k_sem_take(&link_wake, K_MSEC(50));
	}
	r->link_ms = k_uptime_get_32() - m0;
	marker_off(MARKER_LINK);
	if (r->error != LABC_OK) {
		refused_signature();
	}
	k_msleep(CONFIG_LABC_STATE_SETTLE_MS);
}
#else
static bool link_encrypted(void)
{
	return false;
}

static void run_secure(struct labc_result *r)
{
	(void)ctrl_end(ctrl_begin(), r);
	r->error = LABC_E_ARGUMENT;
}
#endif

/* D2 and D3 of one request; body = Rice body length, 0 for raw values. */
static enum labc_error exchange(const struct labc_out *t, int body, struct labc_result *r)
{
	enum labc_error error = LABC_OK;
	struct link_tx_result tx;

	/* D2 TX: header, CRC and fragments; the sender thread clears D2 after the last completion. */
	marker_on(MARKER_TX);
	const uint32_t t4 = labc_cycles_now();

	r->request_id = next_request_id();
	r->frame_length = (uint16_t)labc_frame(t, body, r->request_id, IS_ENABLED(CONFIG_LABC_WANT_STATE), frame_buf,
					       sizeof(frame_buf));
	if (r->frame_length == 0u || !link_ready()) {
		marker_off(MARKER_TX);
		return r->frame_length == 0u ? LABC_E_ENCODE : LABC_E_NOT_READY;
	}
	const uint32_t disconnections = link_disconnections();

	if (link_send(frame_buf, r->frame_length, FRAG_STREAM_I1) != 0) {
		marker_off(MARKER_TX);
		return LABC_E_TX;
	}
	while (!link_tx_take_result(&tx)) {
		(void)k_sem_take(&link_wake, K_MSEC(50));
	}
	marker_off(MARKER_TX);

	/* D3 WAIT: until the answer to this request_id is parsed. */
	marker_on(MARKER_WAIT);
	const uint32_t t5 = labc_cycles_now();

	r->tx_cycles = t5 - t4;
	r->fragments = tx.fragments;
	r->enomem_retries = tx.enomem_retries;
	if (tx.status != LINK_TX_DONE) {
		error = tx.status == LINK_TX_NOTCONN ? LABC_E_DISCONNECT : LABC_E_TX;
	} else {
		const uint32_t deadline = k_uptime_get_32() + CONFIG_LABC_RESPONSE_TIMEOUT_MS;

		for (;;) {
			const uint8_t *frame;
			uint16_t length;
			uint8_t stream;

			if (link_rx_take(&frame, &length, &stream)) {
				struct i1r1_rx rx;
				const enum i1r1_kind kind = stream == FRAG_STREAM_I1 ?
					i1r1_parse(frame, length, r->request_id, 1u, &rx) : I1R1_DROP;
				uint8_t logits[4u * LABC_CLASSES];

				if (kind == I1R1_RESPONSE) {
					memcpy(logits, rx.logits, sizeof(logits));
				}
				link_rx_release();
				if (kind == I1R1_RESPONSE) {
					marker_off(MARKER_WAIT);
					r->wait_cycles = labc_cycles_now() - t5;
					/* Outside every phase. */
					uint8_t digest[32];

					sha256(logits, sizeof(logits), digest);
					r->logits_sha32 = (uint32_t)digest[0] << 24 | (uint32_t)digest[1] << 16 |
							  (uint32_t)digest[2] << 8 | digest[3];
					return LABC_OK;
				}
				if (kind == I1R1_ERROR) {
					error = LABC_E_EDGE;
					break;
				}
				r->status_frames += kind == I1R1_STATUS;
				r->invalid += kind == I1R1_DROP;
				continue;
			}
			if (link_disconnections() != disconnections) {
				error = LABC_E_DISCONNECT;
				break;
			}
			const uint32_t now = k_uptime_get_32();

			if ((int32_t)(now - deadline) >= 0) {
				error = LABC_E_TIMEOUT;
				break;
			}
			link_rx_tick(now);
			(void)k_sem_take(&link_wake, K_MSEC(MIN(deadline - now, 50u)));
		}
	}
	marker_off(MARKER_WAIT);
	r->wait_cycles = labc_cycles_now() - t5;
	return error;
}

/* The state of a visit: the connection may have dropped, or the central may have refused the change. Without the
 * encryption that the plan asked for (refused, or lost with the connection) the beats are skipped too: a PPK2 trace
 * could not tell them from encrypted ones. */
static enum labc_error state_error(uint8_t state)
{
	if (!link_started || !link_ready()) {
		return LABC_E_NOT_READY;
	}
	return state_in_force() == state && (!secure_wanted || link_encrypted()) ? LABC_OK : LABC_E_SKIPPED;
}

static void run_idle(uint16_t ms, struct labc_result *r)
{
	(void)ctrl_end(ctrl_begin(), r);
	const uint32_t t0 = k_uptime_get_32();

	if (!link_started || !link_ready()) {
		k_msleep(ms);
		return;
	}
	for (uint32_t spent = 0; spent < ms; spent = k_uptime_get_32() - t0) {
		take_status(r, true);
		(void)k_sem_take(&link_wake, K_MSEC(ms - spent));
	}
}
#else  /* the bench image: no radio at all */
static bool link_encrypted(void)
{
	return false;
}

static void run_idle(uint16_t ms, struct labc_result *r)
{
	(void)ctrl_end(ctrl_begin(), r);
	k_msleep(ms);
}
#endif

/* ------------------------------------------------------------------ slots, compute ops */

/* Sleeps to the start of the next slot plus delay (0.1 ms). A cycle that ran past its slot moves the next one to
 * the following slot boundary, so the phase against the beat clock is kept. */
static void wait_slot(uint16_t delay_100us, struct labc_result *r)
{
	const int64_t slot = k_ms_to_ticks_ceil64(LABC_SLOT_MS);
	const int64_t now = k_uptime_ticks();

	if (next_slot == 0) {
		next_slot = now;
	}
	while (next_slot < now) {
		next_slot += slot;
		r->slot_late++;
	}
	(void)k_sleep(K_TIMEOUT_ABS_TICKS(next_slot + k_us_to_ticks_near64(100u * (uint64_t)delay_100us)));
	next_slot += slot;
}

static void run_beat(uint8_t state, uint8_t action, uint8_t sample, bool send, struct labc_result *r)
{
	struct labc_out out;
	int body = 0;
	const uint32_t t0 = ctrl_begin();
	enum labc_error error = action < LABC_ACTIONS && sample < LABC_BEATS ? LABC_OK : LABC_E_ARGUMENT;

#if defined(CONFIG_BT)
	if (link_started) {
		take_status(r, false);		/* nothing stale may meet the exchange */
	}
	if (error == LABC_OK && send) {
		error = state_error(state);
	}
#else
	ARG_UNUSED(state);
#endif
	const uint32_t t1 = ctrl_end(t0, r);

	if (error != LABC_OK) {
		r->error = error;
		return;
	}
	marker_on(MARKER_HEAD);
	const int status = labc_head(action, labc_input(sample), &out);
	const uint32_t t2 = labc_cycles_now();

	marker_off(MARKER_HEAD);
	r->head_cycles = t2 - t1;
	r->label = out.label;
	if (status != 0) {
		r->error = LABC_E_HEAD;
		return;
	}
	if (!send || !labc_sends(action)) {
		return;
	}
	if (action == LABC_S0_RICE) {
		marker_on(MARKER_LINK);
		const uint32_t e0 = labc_cycles_now();

		body = labc_encode(&out, frame_buf, sizeof(frame_buf));
		r->enc_cycles = labc_cycles_now() - e0;
		marker_off(MARKER_LINK);
		r->body_length = body > 0 ? (uint16_t)body : 0u;
	}
	if (body < 0) {
		r->error = LABC_E_ENCODE;
		return;
	}
#if defined(CONFIG_BT)
	r->error = exchange(&out, body, r);
#else
	r->error = LABC_E_NOT_READY;
#endif
}

static void run_enc(uint8_t sample, uint16_t repeats, struct labc_result *r)
{
	struct labc_out out;
	int body = -1;
	const uint32_t t0 = ctrl_begin();
	const bool ok = sample < LABC_BEATS && repeats >= 1u && labc_head(LABC_S0_RICE, labc_input(sample), &out) == 0;

	(void)ctrl_end(t0, r);
	if (!ok) {
		r->error = LABC_E_ARGUMENT;
		return;
	}
	marker_on(MARKER_LINK);
	const uint32_t e0 = labc_cycles_now();

	for (unsigned i = 0; i < repeats; ++i) {
		body = labc_encode(&out, frame_buf, sizeof(frame_buf));
	}
	r->enc_cycles = labc_cycles_now() - e0;
	marker_off(MARKER_LINK);
	r->body_length = body > 0 ? (uint16_t)body : 0u;
	r->error = body >= 0 ? LABC_OK : LABC_E_ENCODE;
}

/* ------------------------------------------------------------------ dispatch */

void labc_cycle_init(void)
{
	__asm__ volatile("" : : "r"(beats_tag), "r"(plan_tag) : "memory");
}

static void run(struct labc_result *r)
{
	const bool slotted = r->op == LABC_BEAT || r->op == LABC_HEAD || r->op == LABC_ENC;

	r->label = LABC_NO_LABEL;
	if (slotted) {
		wait_slot(r->op == LABC_BEAT ? r->value : 0u, r);
	} else {
		next_slot = 0;
		/* D4 must be seen low (10 us samples) after an entry that was only a CTRL pulse, a skipped beat. */
		k_busy_wait(100);
	}
	switch (r->op) {
	case LABC_IDLE:
		run_idle(r->value, r);
		break;
	case LABC_BEAT:
	case LABC_HEAD:
		run_beat(r->state, r->arg, r->sample, r->op == LABC_BEAT, r);
		break;
	case LABC_ENC:
		run_enc(r->sample, r->value, r);
		break;
#if defined(CONFIG_BT)
	case LABC_STATE:
		if (r->state < LABC_STATES && link_started) {
			run_state(r->state, r);
		} else {
			r->error = LABC_E_ARGUMENT;
		}
		break;
	case LABC_RADIO:
		run_radio(r->arg != 0u, r);
		break;
	case LABC_SECURE:
		run_secure(r);
		break;
#endif
	default:
		r->error = LABC_E_ARGUMENT;
		break;
	}
	r->encrypted = link_encrypted();
}

void labc_run_op(uint8_t op, uint8_t state, uint8_t arg, uint8_t sample, uint16_t value, struct labc_result *r)
{
	*r = (struct labc_result){.op = op, .state = state, .arg = arg, .sample = sample, .value = value};
	run(r);
}

void labc_run_entry(unsigned index, struct labc_result *r)
{
	const struct labc_entry *e = &labc_plan[index];

	*r = (struct labc_result){.index = index, .op = e->op, .state = e->state, .arg = e->arg, .sample = e->sample, .value = e->value};
	run(r);
}
