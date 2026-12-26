/*
 * RICE-V1 (contracts/i1v2_r1_ref/rice_v1.c) and the I1 v2 r1 frames (i1v2_r1.c) on the dongle: the files of
 * the contract are compiled unmodified. Protocol G5 v2 §3.1 lets `rice` in only if the codec on the dongle
 * gives the golden bytes and t_enc, E_enc are measured; the bytes and t_enc come from here, E_enc from PPK2.
 *
 * RICE               every beat of vectors_r1.json: body against the golden bytes, then decoded back;
 *                    the package beats through the firmware path (float32 -> week 5 quantizer -> Rice);
 *                    the frames of vectors_r1.json, built or parsed
 * RICERANDOM <s> <n> n beats of a xorshift32 stream with 8 amplitudes, -128 and raw fallback included
 * RICEBENCH          cycles of rice1_encode() alone (t_enc), IRQs locked, DWT
 * The host recomputes every digest with i1v2_r1.py (week16_rice.py).
 */
#include "rice_test.h"

#include <string.h>

#include <cmsis_core.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#include "i1v2_r1.h"
#include "quantization.h"
#include "rice_v1.h"
#include "sha256.h"
#include "week16_rice_golden.h"

#define BEAT 360u
#define CAPACITY (BEAT - 1u)           /* a body that is not shorter than the raw beat is not sent */
#define BENCH_WARMUP 20u

static uint8_t body[BEAT];
static uint8_t frame[1600];
static int8_t q[3u * BEAT];

static void pace(void)
{
	k_msleep(3);
}

static void hex_digest(const void *data, size_t length, char out[65])
{
	uint8_t digest[32];

	sha256(data, length, digest);
	sha256_hex(digest, out);
}

static bool quantized(const float *x, int8_t *out, uint32_t *scale_bits)
{
	uint8_t scale_le[2];

	if (week5_quantize(x, BEAT, 1, 1, BEAT, out, BEAT, scale_le, sizeof(scale_le)) != WEEK5_OK) {
		return false;
	}
	const float scale = week5_f16_to_f32((uint16_t)(scale_le[0] | (scale_le[1] << 8)));

	memcpy(scale_bits, &scale, sizeof(*scale_bits));
	return true;
}

static unsigned verify_vectors(void)
{
	unsigned equal_count = 0;

	for (unsigned i = 0; i < WEEK16_RICE_BEATS; ++i) {
		const struct week16_rice_beat *v = &week16_rice_beats[i];
		uint8_t k = 0xffu;
		int8_t back[BEAT];
		char hex[65];
		const int length = rice1_encode(v->q, BEAT, body, sizeof(body), &k);
		bool equal, decoded = false;

		if (v->body_length > BEAT) {     /* kept in the vectors as a raw fallback */
			equal = length == RICE1_E_CAPACITY;
			decoded = true;
			hex_digest(body, 0, hex);
		} else {
			equal = length == v->body_length && memcmp(body, v->body, v->body_length) == 0;
			decoded = rice1_decode(v->body, v->body_length, back, BEAT) == v->body_length &&
				  memcmp(back, v->q, BEAT) == 0;
			hex_digest(body, length > 0 ? (size_t)length : 0u, hex);
		}
		equal_count += equal && decoded;
		printk("RV beat=%u length=%d k=%u sha256=%s equal=%u decoded=%u\r\n", i, length, k, hex, equal,
		       decoded);
		pace();
	}
	return equal_count;
}

static void verify_path(const float *(*beat_input)(unsigned), unsigned beats)
{
	for (unsigned i = 0; i < beats; ++i) {
		uint32_t scale_bits = 0;
		uint8_t k = 0xffu;
		char q_hex[65], hex[65];
		const bool ok = quantized(beat_input(i), q, &scale_bits);
		const int length = ok ? rice1_encode(q, BEAT, body, CAPACITY, &k) : -99;

		hex_digest(q, BEAT, q_hex);
		hex_digest(body, length > 0 ? (size_t)length : 0u, hex);
		printk("RQ beat=%u scale=%08x q_sha256=%s length=%d k=%u sha256=%s\r\n", i, scale_bits, q_hex,
		       length, k, hex);
		pace();
	}
}

/* Builds the s0 frame of the first n vector beats the way the lab C firmware will: bodies written at the
 * payload offset, then the header around them. */
static size_t build_s0(const struct week16_rice_frame *f)
{
	uint32_t scales[3];
	const size_t offset = i1r1_payload_offset(f->beats, 1u);
	size_t used = 0;

	for (unsigned b = 0; b < f->beats; ++b) {
		uint8_t k;

		scales[b] = week16_rice_beats[b].scale_bits;
		if (f->encoding == I1R1_ENC_RICE1) {
			const int n = rice1_encode(week16_rice_beats[b].q, BEAT, frame + offset + used,
						   sizeof(frame) - offset - used, &k);
			if (n < 0) {
				return 0;
			}
			used += (size_t)n;
		} else {
			memcpy(frame + offset + used, week16_rice_beats[b].q, BEAT);
			used += BEAT;
		}
	}
	return i1r1_encode_request(frame, sizeof(frame), f->request_id, WEEK16_RICE_MODEL_PROFILE_ID,
				   I1R1_SPLIT_S0, f->encoding, f->beats, 1u, BEAT, scales, frame + offset, used,
				   true);
}

static unsigned verify_frames(void)
{
	unsigned equal_count = 0;

	for (unsigned i = 0; i < WEEK16_RICE_FRAMES; ++i) {
		const struct week16_rice_frame *f = &week16_rice_frames[i];
		struct i1r1_rx rx;
		size_t length = f->length;
		int kind = -2;
		bool equal;
		char hex[65];

		memset(frame, 0, sizeof(frame));
		if (f->kind == WEEK16_FRAME_BUILD) {
			length = build_s0(f);
			equal = length == f->length && memcmp(frame, f->bytes, length) == 0;
			hex_digest(frame, length, hex);
		} else {
			memcpy(frame, f->bytes, length);
			kind = i1r1_parse(frame, length, f->request_id, f->beats, &rx);
			equal = kind == f->parsed_as && rx.has_state && rx.state.queue_jobs == WEEK16_RICE_QUEUE_JOBS &&
				rx.state.flags == (I1R1_STATE_ACTIVE_JOB | I1R1_STATE_SVC_VALID) &&
				rx.state.t_svc_us == WEEK16_RICE_T_SVC_US &&
				rx.state.state_seq == WEEK16_RICE_STATE_SEQ &&
				rx.state.edge_time_ms == WEEK16_RICE_EDGE_TIME_MS;
			hex_digest(frame, length, hex);
			frame[length / 2u] ^= 0x10u;                 /* one flipped bit must be dropped */
			equal = equal && i1r1_parse(frame, length, f->request_id, f->beats, &rx) == I1R1_DROP;
		}
		equal_count += equal;
		printk("RF name=%s length=%u parsed_as=%d sha256=%s equal=%u\r\n", f->name, (unsigned)length, kind,
		       hex, equal);
		pace();
	}
	return equal_count;
}

void rice_verify(const float *(*beat_input)(unsigned), unsigned beats)
{
	const unsigned vectors = verify_vectors();

	verify_path(beat_input, beats);
	const unsigned frames = verify_frames();

	printk("RICE END vectors=%u vectors_equal=%u path_beats=%u frames=%u frames_equal=%u\r\n",
	       WEEK16_RICE_BEATS, vectors, beats, WEEK16_RICE_FRAMES, frames);
}

void rice_random(uint32_t seed, unsigned count)
{
	uint32_t state = seed;

	for (unsigned beat = 0; beat < count; ++beat) {
		uint8_t k = 0xffu;
		char hex[65];

		for (unsigned i = 0; i < BEAT; ++i) {
			state ^= state << 13;
			state ^= state >> 17;
			state ^= state << 5;
			const int v = (int)(state >> 24) - 128;

			q[i] = (int8_t)(v / (1 << (beat % 8u)));     /* amplitudes 128, 64, ... 1 */
		}
		const int length = rice1_encode(q, BEAT, body, CAPACITY, &k);
		int8_t back[BEAT];
		const bool decoded = length < 0 || (rice1_decode(body, (size_t)length, back, BEAT) == length &&
						    memcmp(back, q, BEAT) == 0);

		hex_digest(body, length > 0 ? (size_t)length : 0u, hex);
		printk("RR beat=%u length=%d sha256=%s decoded=%u\r\n", beat, length, hex, decoded);
		pace();
	}
	printk("RICERANDOM END seed=%u count=%u\r\n", seed, count);
}

void rice_bench(const float *(*beat_input)(unsigned), unsigned beats, unsigned repeats)
{
	const unsigned runs = beats * repeats;
	uint64_t sum = 0, sum_length = 0;

	for (unsigned i = 0; i < BENCH_WARMUP + runs; ++i) {
		const unsigned beat = i < BENCH_WARMUP ? 0u : (i - BENCH_WARMUP) % beats;
		uint32_t scale_bits;
		uint8_t k = 0xffu;

		(void)quantized(beat_input(beat), q, &scale_bits);
		const unsigned key = irq_lock();
		const uint32_t start = DWT->CYCCNT;
		const int length = rice1_encode(q, BEAT, body, CAPACITY, &k);
		const uint32_t cycles = DWT->CYCCNT - start;

		irq_unlock(key);
		if (length <= 0) {
			printk("RICEBENCH ERROR beat=%u length=%d\r\n", beat, length);
			return;
		}
		if (i >= BENCH_WARMUP) {
			printk("RB2 run=%u beat=%u length=%d k=%u cyc=%u\r\n", i - BENCH_WARMUP, beat, length, k,
			       cycles);
			sum += cycles;
			sum_length += (unsigned)length;
			pace();
		}
	}
	printk("RICEBENCH END runs=%u irq=locked cpu_hz=%u cyc_mean=%llu length_mean_x100=%llu\r\n", runs,
	       SystemCoreClock, (unsigned long long)(sum / runs), (unsigned long long)(sum_length * 100u / runs));
}
