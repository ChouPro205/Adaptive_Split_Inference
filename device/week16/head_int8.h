/*
 * s10 INT8 head (CH7): the whole network of checkpoint A in integers, through CMSIS-NN.
 *
 * Parameters: SV3's package ml/results/s10-int8-v1 (head_int8_parameters.h, generated, not edited).
 * Standard for the numerics: s10_int8_ref.py of the same package; every layer must give the same
 * bytes. No Zephyr, marker or timer dependency: the same file is compiled into the dongle images,
 * into the host test (plain C path of CMSIS-NN) and into the emulated Cortex-M4 test (DSP path).
 *
 * Input is the float32 normalized beat that the FP32 head reads; the input quantization is part of
 * the run, so its time and energy count in t_dev and E_dev of s10 (plan of KA4).
 */
#ifndef WEEK16_HEAD_INT8_H
#define WEEK16_HEAD_INT8_H

#include <stddef.h>
#include <stdint.h>

#define HEAD_INT8_INPUT_LENGTH 360u
#define HEAD_INT8_CLASSES 5u
#define HEAD_INT8_MACS 5258016u        /* same network, same MAC count as the FP32 s10 head */

enum head_int8_layer {
	HEAD_INT8_Q_IN,
	HEAD_INT8_CONV1, HEAD_INT8_CONV2, HEAD_INT8_POOL1,
	HEAD_INT8_CONV3, HEAD_INT8_CONV4, HEAD_INT8_POOL2,
	HEAD_INT8_CONV5, HEAD_INT8_CONV6, HEAD_INT8_POOL3,
	HEAD_INT8_CONV7, HEAD_INT8_CONV8, HEAD_INT8_POOL4,
	HEAD_INT8_FC1, HEAD_INT8_FC2,
	HEAD_INT8_LAYERS
};

extern const char *const head_int8_layer_names[HEAD_INT8_LAYERS];

struct head_int8_result {
	int8_t logits[HEAD_INT8_CLASSES];
	uint8_t label;                 /* first index of the largest logit, as in the reference */
};

/* Called after every layer with its output bytes ([length][channels], C order); NULL = not called.
 * The buffer is overwritten two layers later. */
typedef void (*head_int8_hook)(enum head_int8_layer layer, const int8_t *data, size_t size, void *user);

/* 0, or a negative number: -(1 + layer) of the layer whose CMSIS-NN call failed. Not reentrant
 * (static activation buffers). */
int head_int8_run(const float x[HEAD_INT8_INPUT_LENGTH], struct head_int8_result *out,
		  head_int8_hook hook, void *user);

/* Static RAM of the module: two activation buffers and the CMSIS-NN scratch buffer. */
size_t head_int8_ram_bytes(void);

#endif
