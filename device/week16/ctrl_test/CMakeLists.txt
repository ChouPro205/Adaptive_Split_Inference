cmake_minimum_required(VERSION 3.20.0)
# Week 16, CH9: the controller replayed on the dongle (main.c). Build with device/scripts/build_week16_ctrl.ps1, which writes
# WEEK16_GENERATED_DIR: week16_build.h and ctrl_table.h (week16_ctrl_table.py from the I3 LUT).
set(WEEK7_APP "${CMAKE_CURRENT_SOURCE_DIR}/../../week7")
set(CONF_FILE "${WEEK7_APP}/prj.conf;${CMAKE_CURRENT_SOURCE_DIR}/ctrl_test.conf")
set(DTC_OVERLAY_FILE "${WEEK7_APP}/app.overlay")
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(adaptive_split_week16_ctrl)
foreach(name week16_build.h ctrl_table.h)
  if(NOT DEFINED WEEK16_GENERATED_DIR OR NOT EXISTS "${WEEK16_GENERATED_DIR}/${name}")
    message(FATAL_ERROR "Use device/scripts/build_week16_ctrl.ps1 (missing ${name})")
  endif()
endforeach()
target_sources(app PRIVATE main.c ../ctrl/ctrl.c)
target_include_directories(app PRIVATE "${WEEK16_GENERATED_DIR}" ../ctrl)
# As in the lab image: -O2 for code that runs on every beat, no FMA contraction (the PC reference has none).
set_source_files_properties(../ctrl/ctrl.c PROPERTIES COMPILE_OPTIONS "-O2")
target_compile_options(app PRIVATE -ffp-contract=off -fno-fast-math)
