cmake_minimum_required(VERSION 3.16)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)

list(APPEND EXTRA_COMPONENT_DIRS "${CMAKE_CURRENT_LIST_DIR}/../../esp-webrtc-solution/solutions/common")

project(carebuddy)

# esp_asrc 1.0.1 has a uint32_t/%d diagnostic promoted to an error by IDF.
if(TARGET __idf_espressif__esp_asrc)
    target_compile_options(__idf_espressif__esp_asrc
                           PRIVATE -Wno-error=format)
endif()
