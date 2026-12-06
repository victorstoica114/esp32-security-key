set(PICO_KEYS_SDK_DIR ${CMAKE_CURRENT_LIST_DIR}/../../../..)
set(LF_TOUCH_REQUIRES)
if(IDF_TARGET STREQUAL "esp32s3")
    # IDF expands component requirements before loading sdkconfig options.
    list(APPEND LF_TOUCH_REQUIRES esp_driver_touch_sens)
endif()
idf_component_register(
    SRCS ${PICO_KEYS_SOURCES}
    INCLUDE_DIRS ${PICO_KEYS_SDK_DIR}/src ${PICO_KEYS_SDK_DIR}/src/sec ${PICO_KEYS_SDK_DIR}/src/fs ${PICO_KEYS_SDK_DIR}/src/rng ${PICO_KEYS_SDK_DIR}/src/usb ${PICO_KEYS_SDK_DIR}/src/led ${PICO_KEYS_SDK_DIR}/tinycbor/src ${PICO_KEYS_SDK_DIR}/mlkem/mlkem ${PICO_KEYS_SDK_DIR}/config/mlkem
    REQUIRES app_update bootloader_support esp_partition esp_tinyusb efuse mbedtls esp_hw_support esp_driver_gpio mlkem512 mlkem768 mlkem1024 tinycbor ${LF_TOUCH_REQUIRES}
)
idf_component_set_property(${COMPONENT_NAME} WHOLE_ARCHIVE ON)
