/*
 * Week 16, CH9: the DPP controller (../ctrl/ctrl.c, the file of the lab firmware) replayed on the dongle. The host sends the
 * recorded inputs of whole simulated runs over USB CDC and gets back every decision, the controller state after each batch
 * and the CPU cycles (device/scripts/week16_ctrl_lab.py). No radio, no Flash writes.
 *
 * Frame, both ways: 0xA5, type, length (u16 LE), payload, CRC-32 (LE) of type to payload.
 *   'Q' empty                 -> 'Q' build id and SHA-256 of the table header, text
 *   'I' configuration (34 B)  -> 'I' empty
 *   'B' 1..64 beats of 58 B   -> 'B' per beat {want, action, sends, e_uJ}, then state and cycles (struct tail)
 * A damaged frame is answered with 'E'. Little endian and packed, as the Cortex-M4 stores it.
 */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include <cmsis_core.h>
#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/crc.h>
#include <zephyr/sys/ring_buffer.h>
#include <zephyr/sys/util.h>

#include "ctrl.h"
#include "ctrl_table.h"
#include "week16_build.h"

#define MAGIC 0xA5u
#define MAX_BEATS 64u

struct __packed wire_cfg {
	float V, D_ms;
	uint32_t p_num, p_den, start_ms, horizon_ms;
	int64_t b0_nJ;
	uint16_t radio_mask;
};

struct __packed wire_obs {
	uint32_t start_ms, age_ms;
	float t_svc_ms;
	uint16_t q;
	uint8_t busy, radio;
};

struct __packed wire_beat {
	uint32_t tau_ms;
	uint8_t relinked;
	struct wire_obs before;		/* what ctrl_epoch() sees */
	int64_t b_before_nJ;
	struct wire_obs after;		/* what ctrl_select() sees, after a radio change */
	int64_t b_after_nJ;
	uint8_t sent;
	float goodput;
};

struct __packed wire_choice {
	uint8_t want, action, sends;
	float e_uJ;
};

struct __packed tail {
	int64_t b_nJ;
	uint32_t n, n_local, tau0_ms, tau_ms;
	float z, qy, eb, r, dbar, e_pick;
	uint8_t last_conn, n_unsent, r_expired;
	/* DWT cycles of the three calls of a beat; `epoch`: beats on which a radio state is picked. */
	uint32_t beat_n, beat_sum, beat_max, epoch_n, epoch_sum, epoch_max;
};

BUILD_ASSERT(sizeof(struct wire_cfg) == 34 && sizeof(struct wire_beat) == 58 && sizeof(struct wire_choice) == 7 &&
	     sizeof(struct tail) == 75);
BUILD_ASSERT(DT_NODE_HAS_COMPAT(DT_CHOSEN(zephyr_console), zephyr_cdc_acm_uart), "USB CDC ACM carries the replay");

static const struct device *const port = DEVICE_DT_GET(DT_CHOSEN(zephyr_console));
static const char id[] = "WEEK16_BUILD_ID=" WEEK16_BUILD_ID " table_sha256=" WEEK16_TABLE_SHA256 " lut=" CTRL_LUT_ID;

RING_BUF_DECLARE(rx_ring, 8192);
static K_SEM_DEFINE(rx_wake, 0, 1);
static uint8_t payload[MAX_BEATS * sizeof(struct wire_beat)];
static struct __packed {
	struct wire_choice choice[MAX_BEATS];
	struct tail tail;
} reply;
static ctrl_t ctrl;

static void on_uart(const struct device *dev, void *user)
{
	ARG_UNUSED(user);
	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		uint8_t *space;
		const uint32_t room = ring_buf_put_claim(&rx_ring, &space, 512);

		if (room == 0u) {
			uart_irq_rx_disable(dev);	/* the host waits for each answer, so this means a broken host */
			break;
		}
		const int n = uart_fifo_read(dev, space, (int)room);

		(void)ring_buf_put_finish(&rx_ring, n > 0 ? (uint32_t)n : 0u);
		k_sem_give(&rx_wake);
	}
}

/* false after 1 s without data: the frame is given up and the next one starts clean. */
static bool take(uint8_t *out, size_t length, bool forever)
{
	while (length > 0u) {
		const uint32_t n = ring_buf_get(&rx_ring, out, length);

		out += n;
		length -= n;
		if (n == 0u && k_sem_take(&rx_wake, forever ? K_FOREVER : K_SECONDS(1)) != 0) {
			return false;
		}
	}
	return true;
}

static void put(const void *data, size_t length)
{
	for (size_t i = 0; i < length; ++i) {
		uart_poll_out(port, ((const uint8_t *)data)[i]);
	}
}

static void answer(uint8_t type, const void *head, size_t head_length, const void *rest, size_t rest_length)
{
	const uint16_t length = (uint16_t)(head_length + rest_length);
	const uint8_t start[4] = {MAGIC, type, (uint8_t)length, (uint8_t)(length >> 8)};
	uint32_t crc = crc32_ieee(&start[1], 3);

	crc = crc32_ieee_update(crc, head, head_length);
	crc = crc32_ieee_update(crc, rest, rest_length);
	put(start, sizeof(start));
	put(head, head_length);
	put(rest, rest_length);
	put(&crc, sizeof(crc));
}

static uint32_t cycles(void)
{
	__asm__ volatile("" ::: "memory");
	const uint32_t now = DWT->CYCCNT;
	__asm__ volatile("" ::: "memory");
	return now;
}

static ctrl_obs_t obs_of(const struct wire_beat *b, const struct wire_obs *o, bool relinked)
{
	return (ctrl_obs_t){.tau_ms = b->tau_ms, .start_ms = o->start_ms, .age_ms = o->age_ms, .t_svc_ms = o->t_svc_ms,
			    .q = o->q, .busy = o->busy, .radio = o->radio, .relinked = relinked};
}

static void run_batch(unsigned beats)
{
	struct tail *t = &reply.tail;

	*t = (struct tail){0};
	for (unsigned i = 0; i < beats; ++i) {
		struct wire_beat b;

		memcpy(&b, &payload[i * sizeof(b)], sizeof(b));
		const ctrl_obs_t before = obs_of(&b, &b.before, b.relinked != 0u), after = obs_of(&b, &b.after, false);
		const ctrl_result_t result = {.sent = b.sent != 0u, .goodput = b.goodput};
		const bool epoch = ctrl.n % CTRL_W == 0u;

		ctrl.b_nJ = b.b_before_nJ;
		const uint32_t t0 = cycles();
		const uint8_t want = ctrl_epoch(&ctrl, &before);
		const uint32_t t1 = cycles();

		ctrl.b_nJ = b.b_after_nJ;
		const uint32_t t2 = cycles();
		const ctrl_action_t act = ctrl_select(&ctrl, &after);

		ctrl_commit(&ctrl, &result);
		const uint32_t spent = cycles() - t2 + (t1 - t0);

		if (epoch) {
			t->epoch_n++;
			t->epoch_sum += spent;
			t->epoch_max = MAX(t->epoch_max, spent);
		} else {
			t->beat_n++;
			t->beat_sum += spent;
			t->beat_max = MAX(t->beat_max, spent);
		}
		reply.choice[i] = (struct wire_choice){.want = want, .action = act.action, .sends = act.sends, .e_uJ = act.e_uJ};
	}
	t->b_nJ = ctrl.b_nJ;
	t->n = ctrl.n;
	t->n_local = ctrl.n_local;
	t->tau0_ms = ctrl.tau0_ms;
	t->tau_ms = ctrl.tau_ms;
	t->z = ctrl.z;
	t->qy = ctrl.qy;
	t->eb = ctrl.eb;
	t->r = ctrl.r;
	t->dbar = ctrl.dbar;
	t->e_pick = ctrl.e_pick;
	t->last_conn = ctrl.last_conn;
	t->n_unsent = ctrl.n_unsent;
	t->r_expired = ctrl.r_expired;
	answer('B', reply.choice, beats * sizeof(struct wire_choice), t, sizeof(*t));
}

static void start(void)
{
	struct wire_cfg w;

	memcpy(&w, payload, sizeof(w));
	const ctrl_cfg_t cfg = {.V = w.V, .D_ms = w.D_ms, .p_num = w.p_num, .p_den = w.p_den, .start_ms = w.start_ms,
				.horizon_ms = w.horizon_ms, .b0_nJ = w.b0_nJ, .radio_mask = w.radio_mask};

	ctrl_init(&ctrl, &ctrl_lut, &cfg);
	answer('I', NULL, 0, NULL, 0);
}

int main(void)
{
	CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
	DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
	if (!device_is_ready(port) || uart_irq_callback_user_data_set(port, on_uart, NULL) != 0) {
		return -1;
	}
	uart_irq_rx_enable(port);
	for (;;) {
		uint8_t magic, head[3];
		uint32_t crc;

		(void)take(&magic, 1, true);
		if (magic != MAGIC) {
			continue;
		}
		const bool got = take(head, sizeof(head), false);
		const size_t length = got ? head[1] | (size_t)head[2] << 8 : 0u;

		if (!got || length > sizeof(payload) || !take(payload, length, false) || !take((uint8_t *)&crc, sizeof(crc), false) ||
		    crc != crc32_ieee_update(crc32_ieee(head, sizeof(head)), payload, length)) {
			answer('E', NULL, 0, NULL, 0);
		} else if (head[0] == 'Q' && length == 0u) {
			answer('Q', id, sizeof(id) - 1u, NULL, 0);
		} else if (head[0] == 'I' && length == sizeof(struct wire_cfg)) {
			start();
		} else if (head[0] == 'B' && length > 0u && length % sizeof(struct wire_beat) == 0u && ctrl.lut != NULL) {
			run_batch(length / sizeof(struct wire_beat));
		} else {
			answer('E', NULL, 0, NULL, 0);
		}
	}
	return 0;
}
