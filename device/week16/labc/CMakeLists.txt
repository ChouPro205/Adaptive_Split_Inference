cmake_minimum_required(VERSION 3.20.0)
# Week 16, CH8: lab C firmware. One image per session of experiments/labc; build with device/scripts/build_week16_labc.ps1,
# which authenticates the inputs and writes WEEK16_GENERATED_DIR: week16_build.h, week16_labc_plan.h,
# week16_labc_inputs.h (generated), head_parameters.h (package A) and head_int8_parameters.h (ml/results/s10-int8-v1).
# The link layer is week 11's, the FP32 head week 7's, both unmodified. The build script passes EXTRA_CONF_FILE.
set(DEVICE "${CMAKE_CURRENT_SOURCE_DIR}/../..")
set(CONTRACTS "${DEVICE}/../contracts")
set(CONF_FILE "${DEVICE}/week7/prj.conf;${CMAKE_CURRENT_SOURCE_DIR}/labc.conf")
set(DTC_OVERLAY_FILE "${DEVICE}/week7/app.overlay")
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(adaptive_split_week16_labc)
foreach(name week16_build.h week16_labc_plan.h week16_labc_inputs.h head_parameters.h head_int8_parameters.h)
  if(NOT DEFINED WEEK16_GENERATED_DIR OR NOT EXISTS "${WEEK16_GENERATED_DIR}/${name}")
    message(FATAL_ERROR "Use device/scripts/build_week16_labc.ps1 (missing ${name})")
  endif()
endforeach()
target_sources(app PRIVATE main.c labc_cycle.c labc_ops.c ../head_int8.c
  "${DEVICE}/week7/head_fast.c" "${DEVICE}/week7/marker_ctrl.c" "${DEVICE}/src/markers.c" "${DEVICE}/week6/sha256.c"
  "${DEVICE}/week5/quantization.c" "${CONTRACTS}/i1v2_r1_ref/rice_v1.c" "${CONTRACTS}/i1v2_r1_ref/i1v2_r1.c"
  "${CONTRACTS}/i1v2_ref/i1v2_codec.c")
if(CONFIG_BT)
  target_sources(app PRIVATE "${DEVICE}/week11/ble_link.c" "${DEVICE}/week6/frag.c")
endif()
target_include_directories(app PRIVATE "${WEEK16_GENERATED_DIR}" . .. "${DEVICE}/week11" "${DEVICE}/week7" "${DEVICE}/src"
  "${DEVICE}/generated" "${DEVICE}/week6" "${DEVICE}/week5" "${CONTRACTS}/i1v2_r1_ref" "${CONTRACTS}/i1v2_ref" "${CONTRACTS}/i2_ref")
if(CONFIG_LABC_INT8_PARAMS_RAM)
  target_compile_definitions(app PRIVATE HEAD_INT8_PARAMS_RAM_BUFFER)
endif()
# As in the int8_test image: the encoder is -O2, like the FP32 kernels; the rest is -Os.
set_source_files_properties("${CONTRACTS}/i1v2_r1_ref/rice_v1.c" PROPERTIES COMPILE_OPTIONS "-O2")
# Same numerics flags as weeks 4 to 13 (no FMA contraction).
target_compile_options(app PRIVATE -ffp-contract=off -fno-fast-math)
