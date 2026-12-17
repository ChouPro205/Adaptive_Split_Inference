cmake_minimum_required(VERSION 3.20.0)
# Week 13 (CH3): the week 10 ble-usb / ble application (radio on, every s) with the head weights of package A.
# Every source is the one week 10 compiles, through its path, unmodified; Kconfig is week 10's (rsource),
# prj.conf, overlay-radio.conf and app.overlay are week 7's as in week 10. The ONLY change is the include
# path: head_parameters.h comes from WEEK13_GENERATED_DIR (the authenticated copy of package A's
# firmware/head_parameters.h written by build_week13_ble.ps1, listed first), and the R3 firmware directory
# of weeks 4-12 is not on the include path. check_week13_build.py proves from the compiler's dependency
# file which head_parameters.h was compiled.
set(DEVICE "${CMAKE_CURRENT_SOURCE_DIR}/../..")
set(CONTRACTS "${DEVICE}/../contracts")
set(CONF_FILE "${DEVICE}/week7/prj.conf")
set(DTC_OVERLAY_FILE "${DEVICE}/week7/app.overlay")
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(adaptive_split_week13_ble)
foreach(name week10_build.h week8_inputs.h week10_ble_plan.h head_parameters.h)
  if(NOT DEFINED WEEK13_GENERATED_DIR OR NOT EXISTS "${WEEK13_GENERATED_DIR}/${name}")
    message(FATAL_ERROR "Use device/scripts/build_week13_ble.ps1: it authenticates package A's "
                        "head_parameters.h, the W8-D3 sample set and the W10-D4 plan (missing ${name})")
  endif()
endforeach()
target_sources(app PRIVATE
  "${DEVICE}/week10/main.c" "${DEVICE}/week10/ble_cycle.c" "${DEVICE}/week8/ble_link.c"
  "${DEVICE}/week7/marker_ctrl.c" "${DEVICE}/week7/head_fast.c"
  "${DEVICE}/src/markers.c" "${DEVICE}/week6/sha256.c" "${DEVICE}/week6/frag.c" "${DEVICE}/week6/packets.c"
  "${DEVICE}/week5/quantization.c"
  "${CONTRACTS}/i1v2_ref/i1v2_codec.c" "${CONTRACTS}/i2_ref/i2_reference.c")
target_include_directories(app PRIVATE "${WEEK13_GENERATED_DIR}" "${DEVICE}/week10" "${DEVICE}/week8"
  "${DEVICE}/week7" "${DEVICE}/src" "${DEVICE}/generated" "${DEVICE}/week6" "${DEVICE}/week5"
  "${CONTRACTS}/i1v2_ref" "${CONTRACTS}/i2_ref")
# Same numerics flags as weeks 4-10 (no FMA contraction).
target_compile_options(app PRIVATE -ffp-contract=off -fno-fast-math)
