/* See rice_v1.h. */
#include "rice_v1.h"

static unsigned zigzag(int8_t previous, int8_t current)
{
	const int d = (int)current - (int)previous;
	return d >= 0 ? (unsigned)(2 * d) : (unsigned)(-2 * d - 1);
}

int rice1_encode(const int8_t *q, size_t count, uint8_t *out, size_t capacity, uint8_t *k)
{
	uint32_t quotient[RICE1_K_MAX + 1u] = {0};

	if (q == NULL || out == NULL || k == NULL || count == 0u || count > 5760u) {
		return RICE1_E_ARGUMENT;
	}
	for (size_t i = 0; i < count; ++i) {
		if (q[i] == INT8_MIN) {
			return RICE1_E_VALUE;
		}
		if (i > 0u) {
			const unsigned z = zigzag(q[i - 1u], q[i]);
			for (unsigned p = 0; p <= RICE1_K_MAX; ++p) {
				quotient[p] += z >> p;
			}
		}
	}
	unsigned best = 0;
	uint32_t best_bits = 0;
	for (unsigned p = 0; p <= RICE1_K_MAX; ++p) {
		const uint32_t bits = quotient[p] + (uint32_t)(count - 1u) * (p + 1u);
		if (p == 0u || bits < best_bits) {   /* strict: ties keep the smaller k */
			best = p;
			best_bits = bits;
		}
	}
	const size_t length = 2u + (best_bits + 7u) / 8u;
	if (length > capacity) {
		return RICE1_E_CAPACITY;
	}
	out[0] = (uint8_t)q[0];
	out[1] = (uint8_t)best;
	size_t position = 2;
	uint32_t pending = 0;   /* the low `held` bits are not written yet; held < 8 between words */
	unsigned held = 0;
	for (size_t i = 1; i < count; ++i) {
		const unsigned z = zigzag(q[i - 1u], q[i]);
		unsigned zeros = z >> best;
		while (zeros > 0u) {
			const unsigned step = zeros < 8u ? zeros : 8u;
			pending <<= step;
			held += step;
			zeros -= step;
			if (held >= 8u) {
				held -= 8u;
				out[position++] = (uint8_t)(pending >> held);
			}
		}
		pending = (pending << (best + 1u)) | (1u << best) | (z & ((1u << best) - 1u));
		held += best + 1u;
		while (held >= 8u) {
			held -= 8u;
			out[position++] = (uint8_t)(pending >> held);
		}
	}
	if (held > 0u) {
		out[position++] = (uint8_t)(pending << (8u - held));
	}
	*k = (uint8_t)best;
	return (int)length;
}

int rice1_decode(const uint8_t *body, size_t length, int8_t *q, size_t count)
{
	if (body == NULL || q == NULL || count == 0u || count > 5760u) {
		return RICE1_E_ARGUMENT;
	}
	if (length < 2u || body[1] > RICE1_K_MAX) {
		return RICE1_E_BODY;
	}
	int value = body[0] < 128u ? (int)body[0] : (int)body[0] - 256;
	if (value < -127) {
		return RICE1_E_VALUE;
	}
	const unsigned k = body[1];
	const size_t end = 8u * length;
	size_t bit = 16;
	q[0] = (int8_t)value;
	for (size_t i = 1; i < count; ++i) {
		unsigned quotient = 0;
		while (bit < end && ((body[bit >> 3] >> (7u - (bit & 7u))) & 1u) == 0u) {
			++bit;
			++quotient;
		}
		if (end - bit < (size_t)k + 1u) {
			return RICE1_E_BODY;
		}
		++bit;
		unsigned z = quotient;
		for (unsigned n = 0; n < k; ++n, ++bit) {
			z = (z << 1) | ((body[bit >> 3] >> (7u - (bit & 7u))) & 1u);
		}
		if (z > 508u) {
			return RICE1_E_VALUE;
		}
		value += (z & 1u) != 0u ? -(int)(z >> 1) - 1 : (int)(z >> 1);
		if (value < -127 || value > 127) {
			return RICE1_E_VALUE;
		}
		q[i] = (int8_t)value;
	}
	if ((bit & 7u) != 0u) {
		if ((body[bit >> 3] & (0xffu >> (bit & 7u))) != 0u) {
			return RICE1_E_BODY;
		}
		bit = (bit | 7u) + 1u;
	}
	return (int)(bit >> 3);
}
