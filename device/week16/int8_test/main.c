/*
 * Week 16, CH7: test image of the s10 INT8 head (head_int8.c) and of the RICE-V1 codec (rice_test.c) on the
 * dongle. USB CDC, no radio, no NVS, no markers: it answers two questions before both go into the lab C
 * firmware: do they give the reference bytes on the Cortex-M4, and how many cycles do they take?
 *
 * PARAMS FLASH|RAM where the convolutions read their parameters (head_int8.h); FLASH after boot. VERIFY,
 *                  RANDOM, BENCH and LAYERS run in the current mode
 * VERIFY           20 golden beats of the package + 5 edge beats: SHA-256 of all 15 layers of each
 *                  beat, compared here with the embedded digests and again by the host with the package
 * RANDOM <s> <n>   n beats of a xorshift32 stream: one digest per beat over its 15 layers; the host
 *                  computes the same digests with s10_int8_ref.py
 * BENCH            week 7 method: 20 warm-up runs, then 5 runs of each golden beat, IRQs locked, DWT
 * LAYERS           cycles of each layer, mean over the 20 golden beats
 * RICE, RICERANDOM, RICEBENCH: see rice_test.c
 * Laptop power: correctness and CPU-time evidence, never energy numbers.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include <cmsis_core.h>
#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/reboot.h>
#include <zephyr/sys/util.h>

#include "head_int8.h"
#include "rice_test.h"
#include "sha256.h"
#include "week16_build.h"
#include "week16_int8_golden.h"

BUILD_ASSERT(!IS_ENABLED(CONFIG_BT) && !IS_ENABLED(CONFIG_NVS), "int8 test image: no radio, no NVS");
BUILD_ASSERT(DT_NODE_HAS_COMPAT(DT_CHOSEN(zephyr_console), zephyr_cdc_acm_uart),
	     "USB CDC ACM is the control console");
BUILD_ASSERT(WEEK16_INT8_LAYERS == HEAD_INT8_LAYERS && WEEK16_INT8_GOLDEN <= WEEK16_INT8_BEATS);

#define BENCH_WARMUP 20u
#define BENCH_REPEATS 5u
#define RANDOM_MAX 5000u

static const struct device *const console_device = DEVICE_DT_GET(DT_CHOSEN(zephyr_console));

static inline uint32_t cycles_now(void)
{
	return DWT->CYCCNT;
}

static void dwt_init(void)
{
	CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
	DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
}

static void pace(void)
{
	k_msleep(3);   /* keep the CDC TX FIFO from overflowing on long dumps (week 3/5 lesson) */
}

/* The package stores the beats as float32 bit patterns, so no decimal conversion is involved. */
static const float *beat_input(unsigned beat)
{
	static float x[HEAD_INT8_INPUT_LENGTH];

	memcpy(x, week16_int8_input_bits[beat], sizeof(x));
	return x;
}

/* ------------------------------------------------------------------ VERIFY / RANDOM */

struct verify {
	unsigned beat;
	unsigned layers_equal;
};

static void verify_hook(enum head_int8_layer layer, const int8_t *data, size_t size, void *user)
{
	struct verify *v = user;
	uint8_t digest[32];
	char hex[65];

	sha256((const uint8_t *)data, size, digest);
	sha256_hex(digest, hex);
	const bool equal = memcmp(digest, week16_int8_layer_sha256[v->beat][layer], sizeof(digest)) == 0;

	v->layers_equal += equal;
	printk("VL beat=%u layer=%s bytes=%u sha256=%s equal=%u\r\n", v->beat, head_int8_layer_names[layer],
	       (unsigned)size, hex, equal);
	pace();
}

static void cmd_verify(void)
{
	unsigned beats_equal = 0, layers_equal = 0;

	for (unsigned beat = 0; beat < WEEK16_INT8_BEATS; ++beat) {
		struct verify v = {.beat = beat};
		struct head_int8_result r = {0};
		const int status = head_int8_run(beat_input(beat), &r, verify_hook, &v);
		const bool equal = status == 0 && v.layers_equal == HEAD_INT8_LAYERS &&
				   r.label == week16_int8_labels[beat];

		beats_equal += equal;
		layers_equal += v.layers_equal;
		printk("VB beat=%u kind=%s status=%d logits=%d,%d,%d,%d,%d label=%u expected_label=%u "
		       "layers_equal=%u equal=%u\r\n", beat, beat < WEEK16_INT8_GOLDEN ? "golden" : "edge",
		       status, r.logits[0], r.logits[1], r.logits[2], r.logits[3], r.logits[4], r.label,
		       week16_int8_labels[beat], v.layers_equal, equal);
		pace();
	}
	printk("VERIFY END beats=%u beats_equal=%u layers=%u layers_equal=%u\r\n", WEEK16_INT8_BEATS,
	       beats_equal, WEEK16_INT8_BEATS * HEAD_INT8_LAYERS, layers_equal);
}

static void digest_hook(enum head_int8_layer layer, const int8_t *data, size_t size, void *user)
{
	ARG_UNUSED(layer);
	sha256_update(user, (const uint8_t *)data, size);
}

/* x = (top 16 bits - 32768) / 2048: exact float32 in [-16, 16), wider than the calibrated range. */
static void cmd_random(uint32_t seed, unsigned count)
{
	static float x[HEAD_INT8_INPUT_LENGTH];
	uint32_t state = seed;
	unsigned failed = 0;

	for (unsigned beat = 0; beat < count; ++beat) {
		struct head_int8_result r = {0};
		struct sha256 s;
		uint8_t digest[32];
		char hex[65];

		for (unsigned i = 0; i < HEAD_INT8_INPUT_LENGTH; ++i) {
			state ^= state << 13;
			state ^= state >> 17;
			state ^= state << 5;
			x[i] = (float)((int32_t)(state >> 16) - 32768) * (1.0f / 2048.0f);
		}
		sha256_init(&s);
		const int status = head_int8_run(x, &r, digest_hook, &s);

		sha256_final(&s, digest);
		sha256_hex(digest, hex);
		failed += status != 0;
		printk("RB beat=%u status=%d label=%u sha256=%s\r\n", beat, status, r.label, hex);
		pace();
	}
	printk("RANDOM END seed=%u count=%u failed=%u\r\n", seed, count, failed);
}

/* ------------------------------------------------------------------ BENCH / LAYERS */

static void cmd_bench(void)
{
	const unsigned runs = WEEK16_INT8_GOLDEN * BENCH_REPEATS;
	uint64_t sum = 0;
	uint32_t lo = UINT32_MAX, hi = 0;

	for (unsigned i = 0; i < BENCH_WARMUP + runs; ++i) {
		const unsigned beat = i < BENCH_WARMUP ? 0u : (i - BENCH_WARMUP) % WEEK16_INT8_GOLDEN;
		const float *x = beat_input(beat);
		struct head_int8_result r;
		const unsigned key = irq_lock();
		const uint32_t start = cycles_now();
		const int status = head_int8_run(x, &r, NULL, NULL);
		const uint32_t cycles = cycles_now() - start;

		irq_unlock(key);
		if (status != 0 || r.label != week16_int8_labels[beat]) {
			printk("BENCH ERROR beat=%u status=%d label=%u\r\n", beat, status, r.label);
			return;
		}
		if (i >= BENCH_WARMUP) {
			printk("BR run=%u beat=%u cyc=%u\r\n", i - BENCH_WARMUP, beat, cycles);
			sum += cycles;
			lo = MIN(lo, cycles);
			hi = MAX(hi, cycles);
		}
		pace();
	}
	printk("BENCH END runs=%u warmup=%u irq=locked cpu_hz=%u macs=%u cyc_min=%u cyc_max=%u "
	       "cyc_mean_x100=%llu cyc_per_mac_x1000=%llu mean_us=%llu\r\n", runs, BENCH_WARMUP,
	       SystemCoreClock, HEAD_INT8_MACS, lo, hi, (unsigned long long)(sum * 100u / runs),
	       (unsigned long long)(sum * 1000u / runs / HEAD_INT8_MACS),
	       (unsigned long long)(sum / runs / (SystemCoreClock / 1000000u)));
}

struct layer_timer {
	uint32_t last;
	uint64_t cycles[HEAD_INT8_LAYERS];
};

static void timer_hook(enum head_int8_layer layer, const int8_t *data, size_t size, void *user)
{
	struct layer_timer *t = user;
	const uint32_t now = cycles_now();

	ARG_UNUSED(data);
	ARG_UNUSED(size);
	t->cycles[layer] += now - t->last;
	t->last = cycles_now();
}

static void cmd_layers(void)
{
	static struct layer_timer t;
	uint64_t total = 0;

	memset(&t, 0, sizeof(t));
	for (unsigned beat = 0; beat < WEEK16_INT8_GOLDEN; ++beat) {
		const float *x = beat_input(beat);
		struct head_int8_result r;
		const unsigned key = irq_lock();

		t.last = cycles_now();
		(void)head_int8_run(x, &r, timer_hook, &t);
		irq_unlock(key);
		k_msleep(1);
	}
	for (unsigned layer = 0; layer < HEAD_INT8_LAYERS; ++layer) {
		total += t.cycles[layer];
		printk("LC layer=%s cyc_mean=%llu\r\n", head_int8_layer_names[layer],
		       (unsigned long long)(t.cycles[layer] / WEEK16_INT8_GOLDEN));
	}
	printk("LAYERS END beats=%u cyc_mean_total=%llu\r\n", WEEK16_INT8_GOLDEN,
	       (unsigned long long)(total / WEEK16_INT8_GOLDEN));
}

/* ------------------------------------------------------------------ console */

static char line[64];
static unsigned line_length;
static bool line_discard;

static bool console_line(void)
{
	unsigned char byte;

	while (uart_poll_in(console_device, &byte) == 0) {
		if (byte == '\n') {
			line[line_length] = '\0';
			const bool ok = !line_discard;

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

static bool parse_u32(const char *text, uint32_t *out)
{
	char *end = NULL;

	if (text == NULL || text[0] == '\0') {
		return false;
	}
	*out = (uint32_t)strtoul(text, &end, 0);
	return *end == '\0';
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
	printk("READY WEEK16 build=%s variant=%s package_manifest_sha256=%s params_header_sha256=%s "
	       "golden_header_sha256=%s rice_header_sha256=%s golden=%u beats=%u layers=%u macs=%u "
	       "head_ram=%u\r\n",
	       WEEK16_BUILD_ID, WEEK16_VARIANT, WEEK16_PACKAGE_MANIFEST_SHA256,
	       WEEK16_PARAMS_HEADER_SHA256, WEEK16_GOLDEN_HEADER_SHA256, WEEK16_RICE_HEADER_SHA256,
	       WEEK16_INT8_GOLDEN,
	       WEEK16_INT8_BEATS, HEAD_INT8_LAYERS, HEAD_INT8_MACS, (unsigned)head_int8_ram_bytes());
	printk("COMMANDS STATUS | STACK | REBOOT | PARAMS FLASH|RAM | VERIFY | RANDOM <seed> <count> | BENCH | "
	       "LAYERS\r\n");
	printk("COMMANDS RICE | RICERANDOM <seed> <count> | RICEBENCH\r\n");
}

static void dispatch(void)
{
	char *save = NULL;
	const char *cmd = strtok_r(line, " ", &save);
	uint32_t seed = 0, count = 0;

	if (cmd == NULL) {
		return;
	}
	if (strcmp(cmd, "STATUS") == 0 || strcmp(cmd, "HELP") == 0) {
		print_banner();
	} else if (strcmp(cmd, "STACK") == 0) {
		k_thread_foreach_unlocked(print_stack, NULL);
		printk("STACK END\r\n");
	} else if (strcmp(cmd, "REBOOT") == 0) {
		printk("REBOOT\r\n");
		k_msleep(100);
		sys_reboot(SYS_REBOOT_COLD);
	} else if (strcmp(cmd, "PARAMS") == 0) {
		const char *mode = strtok_r(NULL, " ", &save);
		const bool ram = mode != NULL && strcmp(mode, "RAM") == 0;

		if (mode == NULL || (!ram && strcmp(mode, "FLASH") != 0) ||
		    head_int8_set_params(ram ? HEAD_INT8_PARAMS_RAM : HEAD_INT8_PARAMS_FLASH) != 0) {
			printk("ERROR usage PARAMS FLASH|RAM\r\n");
		} else {
			printk("PARAMS mode=%s\r\n", mode);
		}
	} else if (strcmp(cmd, "RICE") == 0) {
		rice_verify(beat_input, WEEK16_INT8_BEATS);
	} else if (strcmp(cmd, "RICEBENCH") == 0) {
		rice_bench(beat_input, WEEK16_INT8_GOLDEN, BENCH_REPEATS);
	} else if (strcmp(cmd, "RICERANDOM") == 0) {
		if (parse_u32(strtok_r(NULL, " ", &save), &seed) && seed != 0u &&
		    parse_u32(strtok_r(NULL, " ", &save), &count) && count >= 1u && count <= RICE_RANDOM_MAX) {
			rice_random(seed, count);
		} else {
			printk("ERROR usage RICERANDOM <seed, not 0> <count 1..%u>\r\n", RICE_RANDOM_MAX);
		}
	} else if (strcmp(cmd, "VERIFY") == 0) {
		cmd_verify();
	} else if (strcmp(cmd, "RANDOM") == 0) {
		if (parse_u32(strtok_r(NULL, " ", &save), &seed) && seed != 0u &&
		    parse_u32(strtok_r(NULL, " ", &save), &count) && count >= 1u && count <= RANDOM_MAX) {
			cmd_random(seed, count);
		} else {
			printk("ERROR usage RANDOM <seed, not 0> <count 1..%u>\r\n", RANDOM_MAX);
		}
	} else if (strcmp(cmd, "BENCH") == 0) {
		cmd_bench();
	} else if (strcmp(cmd, "LAYERS") == 0) {
		cmd_layers();
	} else {
		printk("ERROR unknown command (HELP)\r\n");
	}
}

int main(void)
{
	const struct uart_config config = {
		.baudrate = 115200, .parity = UART_CFG_PARITY_NONE, .stop_bits = UART_CFG_STOP_BITS_1,
		.data_bits = UART_CFG_DATA_BITS_8, .flow_ctrl = UART_CFG_FLOW_CTRL_RTS_CTS,
	};
	bool connected_before = false;

	dwt_init();
	if (!device_is_ready(console_device) || uart_configure(console_device, &config) != 0) {
		return -1;
	}
	uart_irq_rx_enable(console_device);   /* week 3 lesson: arm USB OUT */
	for (;;) {
		uint32_t dtr = 0;
		const bool connected =
			uart_line_ctrl_get(console_device, UART_LINE_CTRL_DTR, &dtr) == 0 && dtr != 0u;

		if (connected && !connected_before) {
			k_msleep(100);
			print_banner();
			line_length = 0;
			line_discard = false;
		}
		if (connected && console_line()) {
			dispatch();
		}
		connected_before = connected;
		k_msleep(10);
	}
	return 0;
}
