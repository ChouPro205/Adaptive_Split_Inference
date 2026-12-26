/*
 * See head_int8.h. Conv1d as H = 1, kernel 5, padding 2; max pool 2/2; fully connected per channel, as
 * in SV3's check C8 of the integer reference. C8 went through the CMSIS-NN wrappers; on a core without
 * MVE they end in the two functions called here (arm_convolve_s8, arm_fully_connected_per_channel_s8),
 * so calling these directly gives the same code without linking the unused 1x1 and per-tensor kernels.
 * Parameters are in Flash and the activations in two static buffers used in turn: no allocation. With
 * HEAD_INT8_PARAMS_RAM, a convolution runs from a RAM copy of its parameters made just before it; the fully
 * connected layers read each weight once, so a copy would gain nothing.
 */
#include "head_int8.h"

#include <math.h>
#include <string.h>

#include "arm_nnfunctions.h"

#include "head_int8_parameters.h"

#if defined(CMSIS_NN_USE_SINGLE_ROUNDING)
#error "The reference uses TFLite double rounding: CMSIS_NN_USE_SINGLE_ROUNDING must not be defined"
#endif

#define KERNEL_SIZE 5
#define MAX_ACTIVATION 5760u           /* conv1, conv2: 360 x 16; conv3, conv4: 180 x 32 */
#define MAX_CHANNELS_IN 64             /* conv8 */
/* arm_convolve_s8 without MVE: two im2col columns of kernel x C_in int16 values. */
#define SCRATCH_BYTES (2u * KERNEL_SIZE * MAX_CHANNELS_IN * sizeof(int16_t))

const char *const head_int8_layer_names[HEAD_INT8_LAYERS] = {
	"q_in", "conv1", "conv2", "pool1", "conv3", "conv4", "pool2", "conv5", "conv6", "pool3",
	"conv7", "conv8", "pool4", "fc1", "fc2",
};

struct weights {
	const int8_t *w;
	const int32_t *bias;
	const int32_t *multiplier;
	const int32_t *shift;
	int16_t c_in;
	int16_t c_out;
	int16_t length;                /* output length; 1 for fc */
	int16_t input_offset;
	int16_t output_offset;
	int16_t act_min;
	int16_t act_max;
};

#define CONV(NAME, name) {                                                                         \
	sv3_s10i8_##name##_weights, sv3_s10i8_##name##_bias, sv3_s10i8_##name##_multiplier,        \
	sv3_s10i8_##name##_shift, SV3_S10I8_##NAME##_C_IN, SV3_S10I8_##NAME##_C_OUT,               \
	SV3_S10I8_##NAME##_LENGTH, SV3_S10I8_##NAME##_INPUT_OFFSET, SV3_S10I8_##NAME##_OUTPUT_OFFSET, \
	SV3_S10I8_##NAME##_ACT_MIN, SV3_S10I8_##NAME##_ACT_MAX }

static const struct weights convs[8] = {
	CONV(CONV1, conv1), CONV(CONV2, conv2), CONV(CONV3, conv3), CONV(CONV4, conv4),
	CONV(CONV5, conv5), CONV(CONV6, conv6), CONV(CONV7, conv7), CONV(CONV8, conv8),
};

static int8_t buffers[2][MAX_ACTIVATION] __attribute__((aligned(4)));
static int8_t scratch[SCRATCH_BYTES] __attribute__((aligned(4)));

#if defined(HEAD_INT8_PARAMS_RAM_BUFFER)
#define MAX_CHANNELS_OUT 64            /* conv5..conv8 */
static struct {
	int32_t bias[MAX_CHANNELS_OUT];
	int32_t multiplier[MAX_CHANNELS_OUT];
	int32_t shift[MAX_CHANNELS_OUT];
	int8_t w[MAX_CHANNELS_OUT * KERNEL_SIZE * MAX_CHANNELS_IN] __attribute__((aligned(4)));
} params_ram;
static enum head_int8_params params_mode = HEAD_INT8_PARAMS_FLASH;

int head_int8_set_params(enum head_int8_params mode)
{
	params_mode = mode;
	return 0;
}

/* p itself, or its copy in RAM (valid until the next convolution). */
static const struct weights *params_of(const struct weights *p, struct weights *copy)
{
	const size_t n = (size_t)p->c_out, size = n * KERNEL_SIZE * (size_t)p->c_in;

	if (params_mode == HEAD_INT8_PARAMS_FLASH || n > MAX_CHANNELS_OUT || size > sizeof(params_ram.w)) {
		return p;
	}
	memcpy(params_ram.w, p->w, size);
	memcpy(params_ram.bias, p->bias, n * sizeof(int32_t));
	memcpy(params_ram.multiplier, p->multiplier, n * sizeof(int32_t));
	memcpy(params_ram.shift, p->shift, n * sizeof(int32_t));
	*copy = *p;
	copy->w = params_ram.w;
	copy->bias = params_ram.bias;
	copy->multiplier = params_ram.multiplier;
	copy->shift = params_ram.shift;
	return copy;
}
#define PARAMS_RAM_BYTES sizeof(params_ram)
#else
int head_int8_set_params(enum head_int8_params mode)
{
	return mode == HEAD_INT8_PARAMS_FLASH ? 0 : -1;
}

static const struct weights *params_of(const struct weights *p, struct weights *copy)
{
	(void)copy;
	return p;
}
#define PARAMS_RAM_BYTES 0u
#endif

size_t head_int8_ram_bytes(void)
{
	return sizeof(buffers) + sizeof(scratch) + PARAMS_RAM_BYTES;
}

/* q = clamp(roundf(x * inv_scale) + zero_point, -128, 127): one float32 multiply, half away from
 * zero, the function SV3 tested in check C8 (the clamp before the cast keeps the cast defined). */
static void quantize_input(const float *x, int8_t *q)
{
	const uint32_t bits = SV3_S10I8_INPUT_INV_SCALE_BITS;
	float inv_scale;

	memcpy(&inv_scale, &bits, sizeof(inv_scale));
	for (unsigned i = 0; i < HEAD_INT8_INPUT_LENGTH; ++i) {
		float r = roundf(x[i] * inv_scale);

		if (r > 1000.0f) {
			r = 1000.0f;
		}
		if (r < -1000.0f) {
			r = -1000.0f;
		}
		const int32_t v = (int32_t)r + SV3_S10I8_INPUT_ZERO_POINT;

		q[i] = (int8_t)(v < -128 ? -128 : (v > 127 ? 127 : v));
	}
}

static int conv(const struct weights *flash, const int8_t *in, int8_t *out)
{
	struct weights copy;
	const struct weights *p = params_of(flash, &copy);
	const cmsis_nn_conv_params params = {
		.input_offset = p->input_offset, .output_offset = p->output_offset, .stride = {1, 1},
		.padding = {KERNEL_SIZE / 2, 0}, .dilation = {1, 1}, .activation = {p->act_min, p->act_max},
	};
	/* CMSIS-NN takes non-const pointers here but only reads them. */
	const cmsis_nn_per_channel_quant_params quant = {(int32_t *)p->multiplier, (int32_t *)p->shift};
	const cmsis_nn_dims in_dims = {1, 1, p->length, p->c_in}, filter = {p->c_out, 1, KERNEL_SIZE, p->c_in};
	const cmsis_nn_dims bias = {1, 1, 1, p->c_out}, out_dims = {1, 1, p->length, p->c_out};
	const cmsis_nn_context ctx = {scratch, sizeof(scratch)};

	if (arm_convolve_s8_get_buffer_size(&in_dims, &filter) > (int32_t)sizeof(scratch)) {
		return -1;
	}
	return arm_convolve_s8(&ctx, &params, &quant, &in_dims, in, &filter, p->w, &bias, p->bias, NULL,
			       &out_dims, out) == ARM_CMSIS_NN_SUCCESS ? 0 : -1;
}

static int pool(int length, int channels, const int8_t *in, int8_t *out)
{
	const cmsis_nn_pool_params params = {.stride = {2, 1}, .padding = {0, 0}, .activation = {-128, 127}};
	const cmsis_nn_dims in_dims = {1, 1, length, channels}, filter = {1, 1, 2, 1};
	const cmsis_nn_dims out_dims = {1, 1, length / 2, channels};
	const cmsis_nn_context ctx = {NULL, 0};

	return arm_max_pool_s8(&ctx, &params, &in_dims, in, &filter, &out_dims, out) ==
	       ARM_CMSIS_NN_SUCCESS ? 0 : -1;
}

static int fully_connected(const struct weights *p, const int8_t *in, int8_t *out)
{
	const cmsis_nn_fc_params params = {
		.input_offset = p->input_offset, .filter_offset = 0, .output_offset = p->output_offset,
		.activation = {p->act_min, p->act_max},
	};
	const cmsis_nn_per_channel_quant_params quant = {(int32_t *)p->multiplier, (int32_t *)p->shift};
	const cmsis_nn_dims in_dims = {1, 1, 1, p->c_in}, filter = {p->c_in, 1, 1, p->c_out};
	const cmsis_nn_dims bias = {1, 1, 1, p->c_out}, out_dims = {1, 1, 1, p->c_out};
	const cmsis_nn_context ctx = {NULL, 0};         /* only MVE needs the kernel sums */

	return arm_fully_connected_per_channel_s8(&ctx, &params, &quant, &in_dims, in, &filter, p->w, &bias,
						  p->bias, &out_dims, out) == ARM_CMSIS_NN_SUCCESS ? 0 : -1;
}

int head_int8_run(const float x[HEAD_INT8_INPUT_LENGTH], struct head_int8_result *out,
		  head_int8_hook hook, void *user)
{
	static const struct weights fcs[2] = {
		{sv3_s10i8_fc1_weights, sv3_s10i8_fc1_bias, sv3_s10i8_fc1_multiplier, sv3_s10i8_fc1_shift,
		 SV3_S10I8_FC1_C_IN, SV3_S10I8_FC1_C_OUT, 1, SV3_S10I8_FC1_INPUT_OFFSET,
		 SV3_S10I8_FC1_OUTPUT_OFFSET, SV3_S10I8_FC1_ACT_MIN, SV3_S10I8_FC1_ACT_MAX},
		{sv3_s10i8_fc2_weights, sv3_s10i8_fc2_bias, sv3_s10i8_fc2_multiplier, sv3_s10i8_fc2_shift,
		 SV3_S10I8_FC2_C_IN, SV3_S10I8_FC2_C_OUT, 1, SV3_S10I8_FC2_INPUT_OFFSET,
		 SV3_S10I8_FC2_OUTPUT_OFFSET, SV3_S10I8_FC2_ACT_MIN, SV3_S10I8_FC2_ACT_MAX},
	};
	int8_t *in = buffers[0], *next = buffers[1];
	unsigned layer = HEAD_INT8_Q_IN;

	quantize_input(x, in);
	if (hook != NULL) {
		hook(HEAD_INT8_Q_IN, in, HEAD_INT8_INPUT_LENGTH, user);
	}
	for (unsigned i = 0; i < 10u; ++i) {
		/* i = 0..7: conv1..conv8, a pool after every second one; i = 8, 9: fc1, fc2. */
		const struct weights *p = i < 8u ? &convs[i] : &fcs[i - 8u];
		int status = i < 8u ? conv(p, in, next) : fully_connected(p, in, next);
		int8_t *swap = in;

		++layer;
		if (status != 0) {
			return -(int)(1u + layer);
		}
		in = next;
		next = swap;
		if (hook != NULL) {
			hook((enum head_int8_layer)layer, in, (size_t)p->length * (size_t)p->c_out, user);
		}
		if (i < 8u && i % 2u == 1u) {
			++layer;
			if (pool(p->length, p->c_out, in, next) != 0) {
				return -(int)(1u + layer);
			}
			swap = in;
			in = next;
			next = swap;
			if (hook != NULL) {
				hook((enum head_int8_layer)layer, in,
				     (size_t)(p->length / 2) * (size_t)p->c_out, user);
			}
		}
	}
	memcpy(out->logits, in, HEAD_INT8_CLASSES);
	out->label = 0;
	for (uint8_t c = 1; c < HEAD_INT8_CLASSES; ++c) {
		if (in[c] > in[out->label]) {
			out->label = c;
		}
	}
	return 0;
}
