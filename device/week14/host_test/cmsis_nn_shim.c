/*
 * Host shim for the CMSIS-NN calls the s10 INT8 head will make (CH7): Conv1d as H = 1, kernel 5, padding 2;
 * fully connected per channel or per tensor; max pool 2/2. Compiled by device/scripts/test_week14_cmsis_nn_host.py
 * together with the CMSIS-NN sources of the nRF Connect SDK (plain C path, not the Cortex-M4 DSP path).
 */
#include <stdlib.h>

#include "arm_nnfunctions.h"

int shim_conv(const int8_t *x, int length, int c_in, const int8_t *w, int c_out, const int32_t *bias,
	      int32_t *multiplier, int32_t *shift, int zp_in, int zp_out, int act_min, int8_t *y)
{
	const cmsis_nn_conv_params conv = {.input_offset = -zp_in, .output_offset = zp_out, .stride = {1, 1},
					   .padding = {2, 0}, .dilation = {1, 1}, .activation = {act_min, 127}};
	const cmsis_nn_per_channel_quant_params quant = {multiplier, shift};
	const cmsis_nn_dims in = {1, 1, length, c_in}, filter = {c_out, 1, 5, c_in};
	const cmsis_nn_dims b = {1, 1, 1, c_out}, out = {1, 1, length, c_out};
	const int32_t size = arm_convolve_wrapper_s8_get_buffer_size(&conv, &in, &filter, &out);
	cmsis_nn_context ctx = {malloc((size_t)size + 1u), size};
	const arm_cmsis_nn_status status = ctx.buf == NULL ? ARM_CMSIS_NN_FAILURE
		: arm_convolve_wrapper_s8(&ctx, &conv, &quant, &in, x, &filter, w, &b, bias, &out, y);
	free(ctx.buf);
	return status;
}

int shim_fc(const int8_t *x, int c_in, const int8_t *w, int c_out, const int32_t *bias, int32_t *multiplier,
	    int32_t *shift, int per_channel, int zp_in, int zp_out, int act_min, int8_t *y)
{
	const cmsis_nn_fc_params fc = {.input_offset = -zp_in, .filter_offset = 0, .output_offset = zp_out,
				       .activation = {act_min, 127}};
	const cmsis_nn_quant_params quant = {multiplier, shift, per_channel};
	const cmsis_nn_dims in = {1, 1, 1, c_in}, filter = {c_in, 1, 1, c_out};
	const cmsis_nn_dims b = {1, 1, 1, c_out}, out = {1, 1, 1, c_out};
	const cmsis_nn_context ctx = {NULL, 0};   /* only the MVE path needs the kernel sums */
	return arm_fully_connected_wrapper_s8(&ctx, &fc, &quant, &in, x, &filter, w, &b, bias, &out, y);
}

int shim_pool(const int8_t *x, int length, int channels, int8_t *y)
{
	const cmsis_nn_pool_params pool = {.stride = {2, 1}, .padding = {0, 0}, .activation = {-128, 127}};
	const cmsis_nn_dims in = {1, 1, length, channels}, filter = {1, 1, 2, 1}, out = {1, 1, length / 2, channels};
	const cmsis_nn_context ctx = {NULL, 0};
	return arm_max_pool_s8(&ctx, &pool, &in, x, &filter, &out, y);
}
