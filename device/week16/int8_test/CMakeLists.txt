cmake_minimum_required(VERSION 3.20.0)
# Week 16, CH7: test image of the s10 INT8 head and of the RICE-V1 codec. Build with
# device/scripts/build_week16_int8.ps1, which authenticates SV3's package ml/results/s10-int8-v1 and writes
# WEEK16_GENERATED_DIR: week16_build.h, week16_int8_golden.h, week16_rice_golden.h (generated) and
# head_int8_parameters.h (authenticated copy of the package file).
set(WEEK7_APP "${CMAKE_CURRENT_SOURCE_DIR}/../../week7")
set(CONF_FILE "${WEEK7_APP}/prj.conf;${CMAKE_CURRENT_SOURCE_DIR}/int8_usb.conf")
set(DTC_OVERLAY_FILE "${WEEK7_APP}/app.overlay")
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(adaptive_split_week16_int8)
foreach(name week16_build.h week16_int8_golden.h week16_rice_golden.h head_int8_parameters.h)
  if(NOT DEFINED WEEK16_GENERATED_DIR OR NOT EXISTS "${WEEK16_GENERATED_DIR}/${name}")
    message(FATAL_ERROR "Use device/scripts/build_week16_int8.ps1 (missing ${name})")
  endif()
endforeach()
set(CONTRACTS "${CMAKE_CURRENT_SOURCE_DIR}/../../../contracts")
target_sources(app PRIVATE main.c rice_test.c ../head_int8.c ../../week6/sha256.c ../../week5/quantization.c
  "${CONTRACTS}/i1v2_r1_ref/rice_v1.c" "${CONTRACTS}/i1v2_r1_ref/i1v2_r1.c" "${CONTRACTS}/i1v2_ref/i1v2_codec.c")
target_include_directories(app PRIVATE "${WEEK16_GENERATED_DIR}" . .. ../../week6 ../../week5
  "${CONTRACTS}/i1v2_r1_ref" "${CONTRACTS}/i1v2_ref")
# Both parameter modes of the INT8 head in one image; the lab C image is built with the chosen one.
target_compile_definitions(app PRIVATE HEAD_INT8_PARAMS_RAM_BUFFER)
# The encoder runs on every beat that is sent: -O2, like the week 7 FP32 kernels (the rest of the image is -Os).
set_source_files_properties("${CONTRACTS}/i1v2_r1_ref/rice_v1.c" PROPERTIES COMPILE_OPTIONS "-O2")
# Same numerics flags as weeks 4-13; the only float step here is the input quantization.
target_compile_options(app PRIVATE -ffp-contract=off -fno-fast-math)
