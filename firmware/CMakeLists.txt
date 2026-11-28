cmake_minimum_required(VERSION 3.16)

set(MOSAICO_UTILS_ROOT "${CMAKE_CURRENT_LIST_DIR}/../../esp-mosaico-vibe/submodule/esp-mosaico-utils")
set(MOSAICO_BSP_ROOT "${MOSAICO_UTILS_ROOT}/../esp-mosaico-bsp")
if(NOT SDKCONFIG_DEFAULTS)
    set(SDKCONFIG_DEFAULTS "sdkconfig.mosaico.defaults;sdkconfig.mosaico.app.defaults;sdkconfig.mosaico.uart.defaults;sdkconfig.defaults")
    if(EXISTS "${CMAKE_CURRENT_LIST_DIR}/sdkconfig.local")
        list(APPEND SDKCONFIG_DEFAULTS "sdkconfig.local")
    endif()
endif()
include("${MOSAICO_UTILS_ROOT}/mosaico-tools/cmake/mosaico_idf_project.cmake")

list(APPEND EXTRA_COMPONENT_DIRS
    "${CMAKE_CURRENT_LIST_DIR}/../../esp-webrtc-solution/solutions/common"
    "${MOSAICO_UTILS_ROOT}/mosaico-tools/components/esp_mosaico_app_recovery")

project(carebuddy VERSION 1.0.1)
include("${MOSAICO_UTILS_ROOT}/mosaico-tools/cmake/system_update.cmake")

# esp_asrc 1.0.1 has a uint32_t/%d diagnostic promoted to an error by IDF.
if(TARGET __idf_espressif__esp_asrc)
    target_compile_options(__idf_espressif__esp_asrc
                           PRIVATE -Wno-error=format)
endif()
