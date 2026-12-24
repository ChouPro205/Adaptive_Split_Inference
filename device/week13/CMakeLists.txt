cmake_minimum_required(VERSION 3.20.0)
# Week 13 D1/D4 (W13-D2): the week 9 dev-usb / dev application with the head weights of package A.
# Every source is the week 9 one, compiled unmodified through its path (week 9 files are hash-locked);
# Kconfig is week 9's (rsource), prj.conf and app.overlay are week 7's as in week 9. The ONLY change
# is the include path: head_parameters.h comes from WEEK13_GENERATED_DIR (the authenticated copy of
# package A's firmware/head_parameters.h written by build_week13.ps1, listed first), and the R3
# firmware directory of weeks 4-12 is not on the include path. check_week13_build.py proves from the
# compiler's dependency file which head_parameters.h was compiled.
set(WEEK7_APP "${CMAKE_CURRENT_SOURCE_DIR}/../week7")
set(WEEK9_APP "${CMAKE_CURRENT_SOURCE_DIR}/../week9")
set(CONF_FILE "${WEEK7_APP}/prj.conf")
set(DTC_OVERLAY_FILE "${WEEK7_APP}/app.overlay")
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(adaptive_split_week13)
foreach(name week9_build.h week8_inputs.h week9_plan.h head_parameters.h)
  if(NOT DEFINED WEEK13_GENERATED_DIR OR NOT EXISTS "${WEEK13_GENERATED_DIR}/${name}")
    message(FATAL_ERROR "Use device/scripts/build_week13.ps1: it authenticates package A's "
                        "head_parameters.h, the W8-D3 sample set and the W9-D4 plan (missing ${name})")
  endif()
endforeach()
# head_fast.c includes ../src/week4_head.c itself (shared static weights); week4_head.c includes
# "head_parameters.h", found first in WEEK13_GENERATED_DIR (device/src has no such file).
target_sources(app PRIVATE
  "${WEEK9_APP}/main.c" "${WEEK9_APP}/dev_cycle.c"
  ../week7/marker_ctrl.c ../week7/head_fast.c
  ../src/markers.c ../week6/sha256.c ../week5/quantization.c)
target_include_directories(app PRIVATE "${WEEK13_GENERATED_DIR}" "${WEEK9_APP}" ../week7 ../src
  ../generated ../week6 ../week5)
# Same numerics flags as weeks 4-9 (no FMA contraction).
target_compile_options(app PRIVATE -ffp-contract=off -fno-fast-math)
