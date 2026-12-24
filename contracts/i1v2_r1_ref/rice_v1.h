/*
 * RICE-V1: lossless Rice body of one INT8 beat (I1 v2 addendum r1 §3). Portable C, no heap, no Zephyr; the same
 * file is meant for the device (encoder) and the edge (decoder). Python counterpart: i1v2_r1.py; both are
 * compared byte for byte by test_i1v2_r1.py. With count = 46 the body equals step 4 of S0C-V1.
 *
 *   body = q[0] (int8), k (0..7), then for i = 1..count-1 the zigzag value z of q[i] - q[i-1] as
 *   (z >> k) zero bits, one bit 1, the k low bits of z (most significant first); bits are packed most
 *   significant first, the last byte is zero padded. k minimises the bit count, ties take the smaller k.
 */
#ifndef RICE_V1_H
#define RICE_V1_H

#include <stddef.h>
#include <stdint.h>

#define RICE1_K_MAX 7u
#define RICE1_E_ARGUMENT (-1)
#define RICE1_E_VALUE (-2)     /* encoder: q contains -128; decoder: a value outside [-127, 127] */
#define RICE1_E_CAPACITY (-3)  /* encoder: the body does not fit (the caller sends the raw payload) */
#define RICE1_E_BODY (-4)      /* decoder: k > 7, truncated body or nonzero padding */

/* Returns the body length in bytes, or a negative error; nothing is written unless the body fits. */
int rice1_encode(const int8_t *q, size_t count, uint8_t *out, size_t capacity, uint8_t *k);
/* Decodes one body of count values from the start of body; returns the bytes consumed, or a negative error.
 * A frame with n beats holds n bodies back to back; the sum of the returns must equal payload_length. */
int rice1_decode(const uint8_t *body, size_t length, int8_t *q, size_t count);

#endif
