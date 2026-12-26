/* SHA-256 of the compiled state table and plan, as week16_labc_plan.py digest(): 10 B per state, 6 B per entry. */
#ifndef LABC_PLAN_BYTES_H
#define LABC_PLAN_BYTES_H

#include <stdint.h>

#include "sha256.h"
#include "week16_labc_plan.h"

static inline void labc_plan_digest_hex(char out[65])
{
	struct sha256 ctx;
	uint8_t digest[32];

	sha256_init(&ctx);
	for (unsigned i = 0; i < LABC_STATES; ++i) {
		const struct labc_state *s = &labc_states[i];
		const uint8_t b[10] = {s->index, s->phy, (uint8_t)s->interval_1250us, (uint8_t)(s->interval_1250us >> 8),
				       (uint8_t)s->latency, (uint8_t)(s->latency >> 8), (uint8_t)s->timeout_10ms,
				       (uint8_t)(s->timeout_10ms >> 8), s->tx_octets, (uint8_t)s->tx_power_dbm};

		sha256_update(&ctx, b, sizeof(b));
	}
	for (unsigned i = 0; i < LABC_PLAN_ENTRIES; ++i) {
		const struct labc_entry *e = &labc_plan[i];
		const uint8_t b[6] = {e->op, e->state, e->arg, e->sample, (uint8_t)e->value, (uint8_t)(e->value >> 8)};

		sha256_update(&ctx, b, sizeof(b));
	}
	sha256_final(&ctx, digest);
	sha256_hex(digest, out);
}

#endif
