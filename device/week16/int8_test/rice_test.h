/* Console commands of the RICE-V1 codec and the I1 v2 r1 frames (rice_test.c). */
#ifndef WEEK16_RICE_TEST_H
#define WEEK16_RICE_TEST_H

#include <stdint.h>

#define RICE_RANDOM_MAX 5000u

/* beat_input(i) for i < beats: the float32 beats of the INT8 package, already in the image. */
void rice_verify(const float *(*beat_input)(unsigned), unsigned beats);
void rice_random(uint32_t seed, unsigned count);
void rice_bench(const float *(*beat_input)(unsigned), unsigned beats, unsigned repeats);

#endif
