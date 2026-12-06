/* SPDX-License-Identifier: AGPL-3.0-or-later */
#include "board_config.h"

#if defined(ESP_PLATFORM) && BOARD_UP_TOUCH_ENABLED
#include "pico_keys.h"
#include "up_touch.h"
#include "driver/touch_sens.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <stdatomic.h>
#include <string.h>

#define TOUCH_STALE_MS 250U

/*
 * Concurrency contract:
 * - up_touch_init()/up_touch_pressed() run only on the single core0 owner task.
 *   Everything below except `published` and the ISR counters is owned by it
 *   and touched by no other context.
 * - ISR callbacks only update the lock-free atomic counters.
 * - `published` is the only state shared with other tasks. It is written by
 *   publish() at the end of every public init/poll call (all return paths) and
 *   read by up_touch_snapshot(), both solely under `published_lock`. The lock
 *   protects a small struct copy only: no sensor driver call, blocking,
 *   allocation or logging happens while it is held.
 */
static touch_sensor_handle_t controller;
static touch_channel_handle_t channel;
static atomic_uint scans, timeouts;
static unsigned seen_scan, seen_timeout;
static uint32_t scan_ms, release_ms;
static bool started, wait_fresh = true, armed, releasing;
static up_touch_status_t status; /* owner-task working state */
static up_touch_status_t published; /* guarded by published_lock */
static portMUX_TYPE published_lock = portMUX_INITIALIZER_UNLOCKED;

_Static_assert(ATOMIC_INT_LOCK_FREE == 2, "Touch ISR counters must be lock-free");

static void publish(void) {
    taskENTER_CRITICAL(&published_lock);
    published = status;
    taskEXIT_CRITICAL(&published_lock);
}

static bool scan_done(touch_sensor_handle_t sensor,
                      const touch_scan_done_event_data_t *event, void *ctx) {
    (void)sensor; (void)event; (void)ctx;
    atomic_fetch_add_explicit(&scans, 1, memory_order_relaxed);
    return false;
}

static bool scan_timeout(touch_sensor_handle_t sensor,
                         const touch_timeout_event_data_t *event, void *ctx) {
    (void)sensor; (void)event; (void)ctx;
    atomic_fetch_add_explicit(&timeouts, 1, memory_order_relaxed);
    return false;
}

static bool invalid_sample(int error) {
    status.ready = status.active = false;
    status.error = error;
    armed = releasing = false;
    wait_fresh = true;
    seen_scan = atomic_load_explicit(&scans, memory_order_relaxed);
    return false;
}

static bool init_sensor(void) {
    bool enabled = false;
    int error = ESP_ERR_INVALID_ARG;
    int led_gpio = phy_data.led_gpio_present ? phy_data.led_gpio : BOARD_LED_GPIO;
    memset(&status, 0, sizeof(status));
    if (BOARD_UP_TOUCH_GPIO < 1 || BOARD_UP_TOUCH_GPIO > 14 ||
        !board_gpio_is_safe(BOARD_UP_TOUCH_GPIO) || BOARD_UP_TOUCH_GPIO == led_gpio) {
        return invalid_sample(error);
    }
    touch_sensor_sample_config_t sample = TOUCH_SENSOR_V2_DEFAULT_SAMPLE_CONFIG(
        500, TOUCH_VOLT_LIM_L_0V5, TOUCH_VOLT_LIM_H_2V2);
    touch_sensor_config_t config = TOUCH_SENSOR_DEFAULT_BASIC_CONFIG(1, &sample);
    config.meas_interval_us = 10000;
    config.max_meas_time_us = 100000;
    touch_channel_config_t chan = {
        .active_thresh = {2000},
        .charge_speed = TOUCH_CHARGE_SPEED_7,
        .init_charge_volt = TOUCH_INIT_CHARGE_VOLT_DEFAULT,
    };
    touch_sensor_filter_config_t filter = TOUCH_SENSOR_DEFAULT_FILTER_CONFIG();
    /* A slower baseline filter keeps normal idle drift from becoming a touch. */
    filter.benchmark.filter_mode = TOUCH_BM_IIR_FILTER_16;
    touch_event_callbacks_t callbacks = {
        .on_scan_done = scan_done,
        .on_timeout = scan_timeout,
    };
#define TOUCH_TRY(call) do { error = (call); if (error != ESP_OK) goto failed; } while (0)
    TOUCH_TRY(touch_sensor_new_controller(&config, &controller));
    TOUCH_TRY(touch_sensor_new_channel(controller, BOARD_UP_TOUCH_GPIO, &chan, &channel));
    TOUCH_TRY(touch_sensor_config_filter(controller, &filter));
    TOUCH_TRY(touch_sensor_enable(controller));
    enabled = true;
    /* Initialize the hardware benchmark before exposing any USB command. */
    for (unsigned i = 0; i < 3; i++) {
        TOUCH_TRY(touch_sensor_trigger_oneshot_scanning(controller, 200));
    }
    TOUCH_TRY(touch_sensor_disable(controller));
    enabled = false;
    TOUCH_TRY(touch_channel_read_data(channel, TOUCH_CHAN_DATA_TYPE_BENCHMARK, &status.baseline));
    if (status.baseline == 0 || status.baseline == UINT32_MAX) {
        error = ESP_ERR_INVALID_STATE;
        goto failed;
    }
    status.threshold = (uint32_t)(((uint64_t)status.baseline * BOARD_UP_TOUCH_PERMILLE) / 1000);
    if (status.threshold == 0) status.threshold = 1;
    chan.active_thresh[0] = status.threshold;
    TOUCH_TRY(touch_sensor_reconfig_channel(channel, &chan));
    TOUCH_TRY(touch_sensor_register_callbacks(controller, &callbacks, NULL));
    TOUCH_TRY(touch_sensor_enable(controller));
    enabled = true;
    TOUCH_TRY(touch_sensor_start_continuous_scanning(controller));
    started = true;
    status.error = ESP_OK;
    return true;
failed:
    if (enabled) (void)touch_sensor_disable(controller);
    if (channel) (void)touch_sensor_del_channel(channel);
    if (controller) (void)touch_sensor_del_controller(controller);
    channel = NULL;
    controller = NULL;
    return invalid_sample(error);
#undef TOUCH_TRY
}

static bool poll_sensor(void) {
    if (!started) return false;
    unsigned seq = atomic_load_explicit(&scans, memory_order_relaxed);
    unsigned faults = atomic_load_explicit(&timeouts, memory_order_relaxed);
    uint32_t now = board_millis();
    status.scans = seq;
    if (faults != seen_timeout) {
        seen_timeout = faults;
        return invalid_sample(ESP_ERR_TIMEOUT);
    }
    if (wait_fresh && seq == seen_scan) return false;
    if (seq != seen_scan) {
        seen_scan = seq;
        scan_ms = now;
        wait_fresh = false;
    }
    if (now - scan_ms > TOUCH_STALE_MS) return invalid_sample(ESP_ERR_TIMEOUT);
    uint32_t baseline = status.baseline, smooth = status.smooth;
    int error = touch_channel_read_data(channel, TOUCH_CHAN_DATA_TYPE_BENCHMARK, &baseline);
    if (error == ESP_OK) error = touch_channel_read_data(channel, TOUCH_CHAN_DATA_TYPE_SMOOTH, &smooth);
    status.baseline = baseline;
    status.smooth = smooth;
    faults = atomic_load_explicit(&timeouts, memory_order_relaxed);
    if (faults != seen_timeout) {
        seen_timeout = faults;
        return invalid_sample(ESP_ERR_TIMEOUT);
    }
    if (error != ESP_OK || status.baseline == 0 || status.smooth == 0 ||
        status.baseline == UINT32_MAX || status.smooth == UINT32_MAX) {
        return invalid_sample(error == ESP_OK ? ESP_ERR_INVALID_STATE : error);
    }
    uint32_t delta = status.smooth > status.baseline ? status.smooth - status.baseline : 0;
    bool was_active = status.active;
    if (delta >= status.threshold) status.active = true;
    else if (delta <= status.threshold / 2) status.active = false;
    status.error = ESP_OK;
    if (!armed) {
        if (status.active) releasing = false;
        else if (!releasing) {
            releasing = true;
            release_ms = now;
        }
        else if (now - release_ms >= BOARD_UP_DEBOUNCE_MS) armed = true;
    }
    status.ready = armed;
    if (armed && status.active && !was_active) status.touches++;
    return armed && status.active;
}

/* Wrappers publish exactly once after every completed call, whichever
 * internal path (success, early return or fault) produced the result. */
bool up_touch_init(void) {
    bool ok = init_sensor();
    publish();
    return ok;
}

bool up_touch_pressed(void) {
    bool pressed = poll_sensor();
    publish();
    return pressed;
}

void up_touch_snapshot(up_touch_status_t *out) {
    up_touch_status_t copy;
    taskENTER_CRITICAL(&published_lock);
    copy = published;
    taskEXIT_CRITICAL(&published_lock);
    *out = copy;
}
#endif
