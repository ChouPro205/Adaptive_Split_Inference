/*
 * Week 16, CH8: lab C firmware (labc_cycle.h, plans in experiments/labc).
 *
 * usb   USB CDC console: STATUS, VERIFY (every beat through every action, digests for the host), OP <op> <state> <arg>
 *       <beat> <value>, SESSION [first] [count] (dry run of the plan, every entry printed), MARKERS, STACK, REBOOT.
 *       Laptop power: correctness and CPU time only, never energy numbers.
 * auto  no USB, console, log or LED. At power-on: plan self-check -> self-test D0..D4 -> idle, radio off -> every plan
 *       entry -> stay off.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include <cmsis_core.h>
#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#include "head_int8.h"
#include "labc_cycle.h"
#include "marker_ctrl.h"
#include "markers.h"
#include "sha256.h"
#include "week16_build.h"

#if defined(CONFIG_BT)
#include "ble_link.h"
#endif

#if defined(CONFIG_LABC_USB)
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/reboot.h>
BUILD_ASSERT(DT_NODE_HAS_COMPAT(DT_CHOSEN(zephyr_console), zephyr_cdc_acm_uart), "USB CDC ACM is the control console");
static const struct device *const console_device = DEVICE_DT_GET(DT_CHOSEN(zephyr_console));
#else
BUILD_ASSERT(!IS_ENABLED(CONFIG_PRINTK) && !IS_ENABLED(CONFIG_USB_DEVICE_STACK_NEXT) && !IS_ENABLED(CONFIG_SERIAL),
	     "PPK2 image: no USB, console or printk");
#endif

#define CPU_MHZ 64u
#define VERIFY_REQUEST_ID 0x01020304u

/* Kept in every image, also without a console. */
static const char build_id[] = "WEEK16_BUILD_ID=" WEEK16_BUILD_ID;

#define LED_SPEC(n) GPIO_DT_SPEC_GET(DT_ALIAS(led##n), gpios)
static const struct gpio_dt_spec leds[] = {LED_SPEC(0), LED_SPEC(1), LED_SPEC(2), LED_SPEC(3)};

static void hardware_init(void)
{
	CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
	DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
	for (size_t i = 0; i < ARRAY_SIZE(leds); ++i) {
		if (gpio_is_ready_dt(&leds[i])) {
			(void)gpio_pin_configure_dt(&leds[i], GPIO_OUTPUT_INACTIVE);
		}
	}
}

/* Week 7: D0 HEAD, D1, D2 TX, D3 WAIT, D4 CTRL, one after another. */
static void markers_selftest(void)
{
	for (unsigned m = 0; m < 5u; ++m) {
		if (m < 4u) {
			marker_on((enum marker_id)m);
		} else {
			marker_ctrl_on();
		}
		k_msleep(CONFIG_LABC_SELFTEST_MS);
		if (m < 4u) {
			marker_off((enum marker_id)m);
		} else {
			marker_ctrl_off();
		}
	}
}

static bool plan_ok(void)
{
	char hex[65];

	labc_plan_digest(hex);
	return strcmp(hex, labc_plan_sha256()) == 0;
}

#if defined(CONFIG_LABC_AUTO)
static void session(void)
{
	k_msleep(100);
	if (!plan_ok()) {
		/* Ten 5 ms CTRL pulses mark a plan that differs from its digest: no session. */
		for (unsigned i = 0; i < 10u; ++i) {
			marker_ctrl_on();
			k_msleep(5);
			marker_ctrl_off();
			k_msleep(45);
		}
		return;
	}
	markers_selftest();
	k_sleep(K_SECONDS(CONFIG_LABC_BOOT_IDLE_S));
	for (unsigned i = 0; i < labc_entries(); ++i) {
		struct labc_result r;

		labc_run_entry(i, &r);
	}
#if defined(CONFIG_BT)
	(void)link_disconnect();	/* off the air until the next power-up */
#endif
}
#else

/* ------------------------------------------------------------------ console */

#define MAX_ARGS 6
static char line[96];
static unsigned line_length;
static bool line_discard;

static void pace(void)
{
	k_msleep(3);   /* keep the CDC TX FIFO from overflowing on long dumps (week 3/5 lesson) */
}

/* The CDC ACM driver sends no zero-length packet after a printk() output of n x 64 bytes: the host would hold it back.
 * One more line in a packet of its own ends the transfer. */
static void flush_line(void)
{
	pace();
	printk("\r\n");
}

static bool console_line(void)
{
	unsigned char byte;

	while (uart_poll_in(console_device, &byte) == 0) {
		if (byte == '\n') {
			const bool ok = !line_discard;

			line[line_length] = '\0';
			line_length = 0;
			line_discard = false;
			if (ok) {
				return true;
			}
			printk("ERROR line too long\r\n");
		} else if (byte != '\r' && !line_discard) {
			if (byte == '\0' || line_length + 1u >= sizeof(line)) {
				line_discard = true;
			} else {
				line[line_length++] = (char)byte;
			}
		}
	}
	return false;
}

static void print_stack(const struct k_thread *thread, void *user_data)
{
	size_t unused = 0;
	const char *name = k_thread_name_get((k_tid_t)thread);

	ARG_UNUSED(user_data);
	if (k_thread_stack_space_get(thread, &unused) == 0) {
		printk("STACK %s used=%u size=%u\r\n", name != NULL && name[0] != '\0' ? name : "?",
		       (unsigned)(thread->stack_info.size - unused), (unsigned)thread->stack_info.size);
	}
}

static void print_banner(void)
{
	char hex[65];

	labc_plan_digest(hex);
	printk("READY LABC build=%s variant=%s session=%s entries=%u beats=%u radio=%u secure=%u want_state=%u "
	       "int8_params=%s head_int8_ram=%u beats_sha256=%s plan_sha256=%s plan_device_sha256=%s plan_ok=%u\r\n",
	       WEEK16_BUILD_ID, WEEK16_VARIANT, labc_session(), labc_entries(), labc_beats(), IS_ENABLED(CONFIG_BT),
	       IS_ENABLED(CONFIG_BT_SMP), IS_ENABLED(CONFIG_LABC_WANT_STATE),
	       IS_ENABLED(CONFIG_LABC_INT8_PARAMS_RAM) ? "RAM" : "FLASH", (unsigned)head_int8_ram_bytes(),
	       labc_beats_sha256(), labc_plan_sha256(), hex, plan_ok());
	printk("COMMANDS STATUS | VERIFY | MARKERS | STACK | REBOOT | SESSION [first] [count] | "
	       "OP <op 0..6> <state> <arg> <beat> <value>\r\n");
}

static void print_result(const struct labc_result *r)
{
	printk("OP i=%u op=%s state=%u arg=%u beat=%u value=%u res=%s label=%u late=%u ctrl_us=%u head_us=%u enc_us=%u "
	       "tx_us=%u wait_us=%u link_ms=%u rid=%u len=%u body=%u frags=%u enomem=%u invalid=%u logits=%08x "
	       "status=%u interval_1250us=%u latency=%u tx_len=%u phy_tx=%u phy_rx=%u enc=%u\r\n",
	       r->index, r->op < LABC_OPS ? labc_op_names[r->op] : "?", r->state, r->arg, r->sample, r->value,
	       labc_error_names[r->error], r->label, r->slot_late, r->ctrl_cycles / CPU_MHZ, r->head_cycles / CPU_MHZ,
	       r->enc_cycles / CPU_MHZ, r->tx_cycles / CPU_MHZ, r->wait_cycles / CPU_MHZ, r->link_ms, r->request_id,
	       r->frame_length, r->body_length, r->fragments, r->enomem_retries, r->invalid, r->logits_sha32,
	       r->status_frames, r->interval_1250us, r->latency, r->tx_data_len, r->tx_phy, r->rx_phy, r->encrypted);
}

/* Every beat through every action: SHA-256 of the whole request frame (request_id 0x01020304, state asked), or of the
 * five logit words of s10. The host computes the same with the same C files and the Python references. */
static void cmd_verify(void)
{
	static uint8_t frame[LABC_FRAME_MAX];
	unsigned failed = 0;

	for (unsigned action = 0; action < LABC_ACTIONS; ++action) {
		for (unsigned beat = 0; beat < labc_beats(); ++beat) {
			struct labc_out out;
			uint8_t digest[32];
			char hex[65];
			size_t length = 0;
			const uint32_t t0 = labc_cycles_now();
			int status = labc_head(action, labc_input(beat), &out);
			const uint32_t t1 = labc_cycles_now();
			int body = 0;

			if (status == 0 && labc_sends(action)) {
				if (action == LABC_S0_RICE) {
					body = labc_encode(&out, frame, sizeof(frame));
					status = body == labc_rice_body_of(beat) ? 0 : -10;
				}
				length = labc_frame(&out, body, VERIFY_REQUEST_ID, true, frame, sizeof(frame));
				status = status == 0 && length == 0u ? -11 : status;
				sha256(frame, length, digest);
			} else {
				sha256((const uint8_t *)out.logit_bits, sizeof(out.logit_bits), digest);
			}
			sha256_hex(digest, hex);
			failed += status != 0;
			printk("VO action=%s beat=%u status=%d label=%u body=%d len=%u head_us=%u sha256=%s\r\n",
			       labc_action_names[action], beat, status, out.label, body, (unsigned)length,
			       (t1 - t0) / CPU_MHZ, hex);
			pace();
		}
	}
	printk("VERIFY END actions=%u beats=%u failed=%u\r\n", LABC_ACTIONS, labc_beats(), failed);
}

static void cmd_session(unsigned first, unsigned count)
{
	unsigned ok = 0;

	printk("SESSION BEGIN first=%u count=%u plan_sha256=%s\r\n", first, count, labc_plan_sha256());
	for (unsigned i = first; i < first + count; ++i) {
		struct labc_result r;

		labc_run_entry(i, &r);
		ok += r.error == LABC_OK;
		print_result(&r);
	}
	k_thread_foreach_unlocked(print_stack, NULL);
	printk("SESSION END first=%u count=%u ok=%u failed=%u\r\n", first, count, ok, count - ok);
}

static void dispatch(void)
{
	char *save = NULL;
	const char *cmd = strtok_r(line, " ", &save);
	uint32_t a[MAX_ARGS] = {0};
	unsigned n = 0;

	if (cmd == NULL) {
		return;
	}
	for (char *tok = strtok_r(NULL, " ", &save); tok != NULL; tok = strtok_r(NULL, " ", &save)) {
		char *end = NULL;

		if (n == MAX_ARGS) {
			n = MAX_ARGS + 1u;
			break;
		}
		a[n++] = (uint32_t)strtoul(tok, &end, 0);
		if (*end != '\0') {
			n = MAX_ARGS + 1u;
			break;
		}
	}
	if (strcmp(cmd, "STATUS") == 0 && n == 0u) {
		print_banner();
	} else if (strcmp(cmd, "VERIFY") == 0 && n == 0u) {
		cmd_verify();
	} else if (strcmp(cmd, "MARKERS") == 0 && n == 0u) {
		markers_selftest();
		printk("MARKERS END order=D0,D1,D2,D3,D4 width_ms=%u\r\n", CONFIG_LABC_SELFTEST_MS);
	} else if (strcmp(cmd, "STACK") == 0 && n == 0u) {
		k_thread_foreach_unlocked(print_stack, NULL);
		printk("STACK END\r\n");
	} else if (strcmp(cmd, "REBOOT") == 0 && n == 0u) {
		printk("REBOOT\r\n");
		k_msleep(100);
		sys_reboot(SYS_REBOOT_COLD);
	} else if (strcmp(cmd, "OP") == 0 && n == 5u && a[0] < LABC_OPS && a[1] <= 255u && a[2] <= 255u && a[3] < labc_beats() &&
		   a[4] <= 65535u) {
		struct labc_result r;

		labc_run_op((uint8_t)a[0], (uint8_t)a[1], (uint8_t)a[2], (uint8_t)a[3], (uint16_t)a[4], &r);
		print_result(&r);
	} else if (strcmp(cmd, "SESSION") == 0 && n <= 2u && plan_ok()) {
		const uint32_t count = n == 2u ? a[1] : labc_entries() - MIN(a[0], labc_entries());

		if (a[0] < labc_entries() && count >= 1u && count <= labc_entries() - a[0]) {
			cmd_session(a[0], count);
		} else {
			printk("ERROR usage SESSION [first] [count]\r\n");
		}
	} else {
		printk("ERROR unknown command or arguments (STATUS)\r\n");
	}
}

static void console_loop(void)
{
	const struct uart_config config = {
		.baudrate = 115200, .parity = UART_CFG_PARITY_NONE, .stop_bits = UART_CFG_STOP_BITS_1,
		.data_bits = UART_CFG_DATA_BITS_8, .flow_ctrl = UART_CFG_FLOW_CTRL_RTS_CTS,
	};
	bool connected_before = false;

	if (!device_is_ready(console_device) || uart_configure(console_device, &config) != 0) {
		return;
	}
	uart_irq_rx_enable(console_device);   /* week 3 lesson: arm USB OUT */
	for (;;) {
		uint32_t dtr = 0;
		const bool connected = uart_line_ctrl_get(console_device, UART_LINE_CTRL_DTR, &dtr) == 0 && dtr != 0u;

		if (connected && !connected_before) {
			k_msleep(100);
			print_banner();
			flush_line();
			line_length = 0;
			line_discard = false;
		}
		if (connected && console_line()) {
			dispatch();
			flush_line();
		}
		connected_before = connected;
		k_msleep(10);
	}
}
#endif /* CONFIG_LABC_AUTO */

int main(void)
{
	if (markers_init() != 0 || marker_ctrl_init() != 0) {
		return -1;
	}
	hardware_init();
	labc_cycle_init();
	__asm__ volatile("" : : "r"(build_id) : "memory");
#if defined(CONFIG_LABC_INT8_PARAMS_RAM)
	(void)head_int8_set_params(HEAD_INT8_PARAMS_RAM);
#endif
#if defined(CONFIG_LABC_AUTO)
	session();
#else
	console_loop();
#endif
	k_sleep(K_FOREVER);
	return 0;
}
