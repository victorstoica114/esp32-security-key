"""Exercise the real touch adapter and UP state machine on host sensor stubs."""
import os
from pathlib import Path
import shutil
import subprocess

import kconfiglib
import pytest

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / 'pico-keys-sdk/src'


def test_touch_overlay(tmp_path):
    wrapper = tmp_path / 'Kconfig'
    wrapper.write_text('config IDF_TARGET_ESP32S3\n    bool\n    default y\n'
                       f'source "{REPO / "src/fido2/Kconfig.projbuild"}"\n')
    cfg = kconfiglib.Kconfig(str(wrapper), warn=False)
    for path in ['sdkconfig.defaults', 'sdkconfig.4mb', 'config/esp32/sdkconfig.touch-gpio12.defaults']:
        cfg.load_config(str(REPO / path), replace=False)
    assert cfg.syms['LIBREFIDO_UP_TOUCH_ENABLE'].str_value == 'y'
    assert cfg.syms['LIBREFIDO_UP_TOUCH_GPIO'].str_value == '12'
    assert cfg.syms['LIBREFIDO_UP_BUTTON_GPIO'].str_value == '0'
    assert cfg.syms['LIBREFIDO_UP_TOUCH_THRESHOLD_PERMILLE'].str_value == '50'
    assert cfg.syms['LIBREFIDO_UP_TOUCH_BUTTON_FALLBACK'].str_value == 'y'


@pytest.fixture(scope='module', params=[True, False], ids=['with-boot', 'touch-only'])
def touch_binary(tmp_path_factory, request):
    cc = os.environ.get('CC') or shutil.which('cc')
    if not cc:
        pytest.skip('no host C compiler')
    root = tmp_path_factory.mktemp('touch-up')
    (root / 'driver').mkdir()
    (root / 'freertos').mkdir()
    # Host equivalent of an ESP-IDF portMUX critical section. The thread-local
    # depth lets sensor stubs prove no driver call happens while it is held.
    (root / 'freertos/FreeRTOS.h').write_text('''
#pragma once
#include <assert.h>
#include <pthread.h>
typedef pthread_mutex_t portMUX_TYPE;
#define portMUX_INITIALIZER_UNLOCKED PTHREAD_MUTEX_INITIALIZER
extern _Thread_local int stub_critical_depth;
static inline void stub_enter_critical(portMUX_TYPE *mux) {
    assert(stub_critical_depth == 0); /* the adapter never nests sections */
    int r = pthread_mutex_lock(mux); assert(r == 0); (void)r;
    stub_critical_depth++;
}
static inline void stub_exit_critical(portMUX_TYPE *mux) {
    assert(stub_critical_depth == 1);
    stub_critical_depth--;
    int r = pthread_mutex_unlock(mux); assert(r == 0); (void)r;
}
#define taskENTER_CRITICAL(mux) stub_enter_critical(mux)
#define taskEXIT_CRITICAL(mux) stub_exit_critical(mux)
''')
    (root / 'freertos/task.h').write_text('#pragma once\n#include "freertos/FreeRTOS.h"\n')
    settings = '''
#define CONFIG_LIBREFIDO_UP_TOUCH_ENABLE 1
#define CONFIG_LIBREFIDO_UP_TOUCH_GPIO 12
#define CONFIG_LIBREFIDO_UP_TOUCH_THRESHOLD_PERMILLE 50
'''
    if request.param:
        settings += '#define CONFIG_LIBREFIDO_UP_TOUCH_BUTTON_FALLBACK 1\n'
    (root / 'sdkconfig.h').write_text(settings)
    (root / 'pico_keys.h').write_text('''
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include "led/led.h"
extern struct phy_stub { bool up_btn_present; uint8_t up_btn;
    bool led_gpio_present; uint8_t led_gpio; } phy_data;
uint32_t board_millis(void);
''')
    (root / 'usb.h').write_text('#include <stdbool.h>\nbool is_busy(void);\n')
    (root / 'driver/gpio.h').write_text('''
#include <stdint.h>
typedef struct { uint64_t pin_bit_mask; int mode, pull_up_en, pull_down_en, intr_type; } gpio_config_t;
enum { GPIO_MODE_INPUT=1, GPIO_PULLUP_DISABLE=0, GPIO_PULLUP_ENABLE=1,
    GPIO_PULLDOWN_DISABLE=0, GPIO_PULLDOWN_ENABLE=1, GPIO_INTR_DISABLE=0 };
int gpio_config(const gpio_config_t *cfg);
int gpio_get_level(int pin);
''')
    (root / 'driver/touch_sens.h').write_text('''
#pragma once
#include <stdbool.h>
#include <stdint.h>
#define ESP_OK 0
#define ESP_ERR_INVALID_ARG 1
#define ESP_ERR_INVALID_STATE 2
#define ESP_ERR_TIMEOUT 3
typedef void *touch_sensor_handle_t;
typedef void *touch_channel_handle_t;
typedef int touch_scan_done_event_data_t;
typedef int touch_timeout_event_data_t;
typedef struct { int dummy; } touch_sensor_sample_config_t;
typedef struct { float meas_interval_us; unsigned max_meas_time_us;
    unsigned sample_cfg_num; touch_sensor_sample_config_t *sample_cfg; } touch_sensor_config_t;
typedef struct { unsigned active_thresh[1]; int charge_speed, init_charge_volt; } touch_channel_config_t;
typedef struct { struct { int filter_mode; } benchmark; } touch_sensor_filter_config_t;
typedef struct {
    bool (*on_scan_done)(touch_sensor_handle_t, const touch_scan_done_event_data_t *, void *);
    bool (*on_timeout)(touch_sensor_handle_t, const touch_timeout_event_data_t *, void *);
} touch_event_callbacks_t;
enum { TOUCH_CHAN_DATA_TYPE_BENCHMARK, TOUCH_CHAN_DATA_TYPE_SMOOTH,
    TOUCH_CHARGE_SPEED_7, TOUCH_INIT_CHARGE_VOLT_DEFAULT, TOUCH_BM_IIR_FILTER_16 };
#define TOUCH_SENSOR_V2_DEFAULT_SAMPLE_CONFIG(a,b,c) {0}
#define TOUCH_SENSOR_DEFAULT_BASIC_CONFIG(n,p) {.sample_cfg_num=(n), .sample_cfg=(p)}
#define TOUCH_SENSOR_DEFAULT_FILTER_CONFIG() {{0}}
int touch_sensor_new_controller(const touch_sensor_config_t *, touch_sensor_handle_t *);
int touch_sensor_new_channel(touch_sensor_handle_t, int, const touch_channel_config_t *, touch_channel_handle_t *);
int touch_sensor_config_filter(touch_sensor_handle_t, const touch_sensor_filter_config_t *);
int touch_sensor_enable(touch_sensor_handle_t);
int touch_sensor_disable(touch_sensor_handle_t);
int touch_sensor_del_channel(touch_channel_handle_t);
int touch_sensor_del_controller(touch_sensor_handle_t);
int touch_sensor_trigger_oneshot_scanning(touch_sensor_handle_t, int);
int touch_channel_read_data(touch_channel_handle_t, int, uint32_t *);
int touch_sensor_reconfig_channel(touch_channel_handle_t, const touch_channel_config_t *);
int touch_sensor_register_callbacks(touch_sensor_handle_t, const touch_event_callbacks_t *, void *);
int touch_sensor_start_continuous_scanning(touch_sensor_handle_t);
''')
    harness = root / 'touch.c'
    harness.write_text('''
#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <string.h>
#include "pico_keys.h"
#include "board_config.h"
#include "up/up.h"
#include "up/up_touch.h"
#include "driver/touch_sens.h"
#include "driver/gpio.h"
#include "freertos/FreeRTOS.h"

_Thread_local int stub_critical_depth;
#define OUTSIDE_CRITICAL() assert(stub_critical_depth==0)
struct phy_stub phy_data;
static uint32_t now, base=100000, value=100000;
static int boot=1;
static bool fail_init, fail_read, timeout_on_read, fail_oneshot, fail_initial_benchmark;
static bool controller_live, channel_live, sensor_enabled;
static touch_event_callbacks_t cb;
static bool probe_smooth; /* pause the owner just before its smooth read */
static up_touch_status_t mid; /* what another task saw during that pause */

/* A separate reader thread stands in for the management/card task. The
 * owner (main thread) hands it a request and waits until it has copied. */
static pthread_mutex_t hm=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t hc=PTHREAD_COND_INITIALIZER;
static unsigned requested, served;
static up_touch_status_t seen;
static void *reader_main(void *arg) {
    (void)arg;
    pthread_mutex_lock(&hm);
    for(;;) {
        while(served==requested) pthread_cond_wait(&hc,&hm);
        pthread_mutex_unlock(&hm);
        up_touch_status_t s;up_touch_snapshot(&s);
        pthread_mutex_lock(&hm);
        seen=s;served++;pthread_cond_broadcast(&hc);
    }
    return NULL;
}
static up_touch_status_t remote_snapshot(void) {
    OUTSIDE_CRITICAL(); /* otherwise the reader could never take the lock */
    pthread_mutex_lock(&hm);
    unsigned ticket=++requested;pthread_cond_broadcast(&hc);
    while(served<ticket) pthread_cond_wait(&hc,&hm);
    up_touch_status_t s=seen;
    pthread_mutex_unlock(&hm);
    return s;
}
static up_touch_status_t local_snapshot(void) { up_touch_status_t s;up_touch_snapshot(&s);return s; }
static bool same(up_touch_status_t a,up_touch_status_t b) {
    return a.ready==b.ready && a.active==b.active && a.baseline==b.baseline &&
        a.smooth==b.smooth && a.threshold==b.threshold && a.scans==b.scans &&
        a.touches==b.touches && a.error==b.error;
}
uint32_t board_millis(void) { return now; }
bool is_busy(void) { return false; }
uint32_t led_get_mode(void) { return 0; }
void led_set_mode(uint32_t m) { (void)m; }
int gpio_config(const gpio_config_t *cfg) {
#if defined(CONFIG_LIBREFIDO_UP_TOUCH_BUTTON_FALLBACK)
    assert(cfg->pin_bit_mask==1);
#else
    (void)cfg; assert(!"touch-only build must not configure the fallback GPIO");
#endif
    return 0;
}
int gpio_get_level(int pin) {
#if defined(CONFIG_LIBREFIDO_UP_TOUCH_BUTTON_FALLBACK)
    assert(pin==0);
#else
    (void)pin; assert(!"touch-only build must not read the fallback GPIO");
#endif
    return boot;
}
int touch_sensor_new_controller(const touch_sensor_config_t *cfg, touch_sensor_handle_t *p) {
    OUTSIDE_CRITICAL();
    assert(cfg->sample_cfg_num==1 && cfg->meas_interval_us==10000);
    if (fail_init) return ESP_ERR_INVALID_STATE;
    controller_live=true;*p=(void *)1;return 0;
}
int touch_sensor_new_channel(touch_sensor_handle_t p, int id, const touch_channel_config_t *c, touch_channel_handle_t *r) {
    (void)p;(void)c;assert(controller_live && id==12);channel_live=true;*r=(void *)2;return 0;
}
int touch_sensor_config_filter(touch_sensor_handle_t p,const touch_sensor_filter_config_t *c) {(void)p;(void)c;return 0;}
int touch_sensor_enable(touch_sensor_handle_t p) {(void)p;assert(controller_live && !sensor_enabled);sensor_enabled=true;return 0;}
int touch_sensor_disable(touch_sensor_handle_t p) {(void)p;assert(sensor_enabled);sensor_enabled=false;return 0;}
int touch_sensor_del_channel(touch_channel_handle_t p) {(void)p;assert(channel_live && !sensor_enabled);channel_live=false;return 0;}
int touch_sensor_del_controller(touch_sensor_handle_t p) {(void)p;assert(controller_live && !channel_live && !sensor_enabled);controller_live=false;return 0;}
int touch_sensor_trigger_oneshot_scanning(touch_sensor_handle_t p,int t) {
    OUTSIDE_CRITICAL();
    (void)p;(void)t;return fail_oneshot ? ESP_ERR_TIMEOUT : ESP_OK;
}
int touch_channel_read_data(touch_channel_handle_t p,int kind,uint32_t *v) {
    (void)p;
    OUTSIDE_CRITICAL();
    if(kind==TOUCH_CHAN_DATA_TYPE_SMOOTH && probe_smooth) {
        /* The benchmark of this poll has been read; the poll is incomplete. */
        probe_smooth=false;mid=remote_snapshot();
    }
    if(fail_read) return ESP_ERR_INVALID_STATE;
    if(fail_initial_benchmark && kind==TOUCH_CHAN_DATA_TYPE_BENCHMARK) return ESP_ERR_INVALID_STATE;
    *v=kind==TOUCH_CHAN_DATA_TYPE_BENCHMARK?base:value;
    if(timeout_on_read && cb.on_timeout) cb.on_timeout(NULL,NULL,NULL);
    return 0;
}
int touch_sensor_reconfig_channel(touch_channel_handle_t p,const touch_channel_config_t *c) {
    OUTSIDE_CRITICAL();(void)p;assert(c->active_thresh[0]==5000);return 0;
}
int touch_sensor_register_callbacks(touch_sensor_handle_t p,const touch_event_callbacks_t *c,void *v) {
    OUTSIDE_CRITICAL();(void)p;(void)v;cb=*c;return 0;
}
int touch_sensor_start_continuous_scanning(touch_sensor_handle_t p) {OUTSIDE_CRITICAL();(void)p;return 0;}
static bool frame(uint32_t raw,uint32_t ms) {
    value=raw;now+=ms;cb.on_scan_done(NULL,NULL,NULL);return up_touch_pressed();
}
static void release(void) { assert(!frame(100000,1));assert(!frame(100000,40)); }
static void sample(uint32_t raw,uint32_t ms) {
    value=raw;now+=ms;cb.on_scan_done(NULL,NULL,NULL);up_tick();
}
static void assert_fault(up_touch_status_t s,int error) {
    assert(!s.ready && !s.active && s.error==error && s.threshold==5000);
}
/* Supplementary: a reader spinning while the owner polls. Every published
 * poll with scan number n used baseline == smooth == 90000 + n % 4096. */
static atomic_bool stress_stop;
static unsigned long stress_reads;
static void *stress_reader(void *arg) {
    unsigned first=*(const unsigned *)arg;unsigned long n=0;
    do {
        up_touch_status_t s;up_touch_snapshot(&s);n++;
        if(s.scans>=first) {
            assert(s.error==ESP_OK && s.ready && !s.active && s.threshold==5000);
            assert(s.baseline==90000+s.scans%4096 && s.smooth==s.baseline);
        }
    } while(!atomic_load(&stress_stop));
    stress_reads=n;
    return NULL;
}
static void snapshot_scenario(void) {
    up_touch_status_t prev,s=remote_snapshot(); /* published by init */
    assert(!s.ready && !s.active && s.error==ESP_OK && s.baseline==100000 &&
           s.threshold==5000 && s.touches==0);
    release();assert(frame(106000,10));
    prev=remote_snapshot();
    assert(prev.ready && prev.active && prev.error==ESP_OK && prev.baseline==100000 &&
           prev.smooth==106000 && prev.touches==1);
    assert(same(prev,local_snapshot()));
    /* Pause the owner after it has read a new benchmark and before smooth.
     * Another task must still see the previous complete poll. */
    base=100400;probe_smooth=true;
    assert(!frame(100000,10));assert(!probe_smooth);
    assert(same(mid,prev));
    s=remote_snapshot(); /* then the whole new poll at once */
    assert(s.ready && !s.active && s.error==ESP_OK && s.baseline==100400 &&
           s.smooth==100000 && s.threshold==5000 && s.scans==prev.scans+1 && s.touches==1);
    base=100000;
    /* Fault after the reads (timeout ISR during them): same visibility rule. */
    prev=s;timeout_on_read=true;probe_smooth=true;
    assert(!frame(106000,10));timeout_on_read=false;
    assert(!probe_smooth && same(mid,prev));
    s=remote_snapshot();assert_fault(s,ESP_ERR_TIMEOUT);assert(s.scans==prev.scans+1);
    /* Waiting for a fresh scan is an early return: it republishes the same state. */
    assert(!up_touch_pressed());assert(same(remote_snapshot(),s));
    /* Timeout ISR noticed before any read. */
    release();assert(frame(106000,10));prev=remote_snapshot();assert(prev.error==ESP_OK);
    cb.on_scan_done(NULL,NULL,NULL);cb.on_timeout(NULL,NULL,NULL);assert(!up_touch_pressed());
    s=remote_snapshot();assert_fault(s,ESP_ERR_TIMEOUT);
    assert(s.scans==prev.scans+1 && s.baseline==prev.baseline && s.smooth==prev.smooth);
    /* Stale scans. */
    release();assert(frame(106000,10));prev=remote_snapshot();assert(prev.error==ESP_OK);
    now+=251;assert(!up_touch_pressed());
    s=remote_snapshot();assert_fault(s,ESP_ERR_TIMEOUT);assert(s.scans==prev.scans);
    /* Driver read error. */
    release();assert(frame(106000,10));assert(remote_snapshot().error==ESP_OK);
    fail_read=true;assert(!frame(106000,10));fail_read=false;
    assert_fault(remote_snapshot(),ESP_ERR_INVALID_STATE);
    /* Invalid benchmark value: the rejected reading is what gets published. */
    release();assert(frame(106000,10));assert(remote_snapshot().error==ESP_OK);
    base=0;assert(!frame(106000,10));base=100000;
    s=remote_snapshot();assert_fault(s,ESP_ERR_INVALID_STATE);assert(s.baseline==0);
    /* Owner and an unsynchronized-timing reader running concurrently. */
    release();
    unsigned first=local_snapshot().scans+1;
    pthread_t t;assert(pthread_create(&t,NULL,stress_reader,&first)==0);
    for(unsigned i=0;i<20000;i++) {
        base=90000+(first+i)%4096;assert(!frame(base,10));
    }
    atomic_store(&stress_stop,true);assert(pthread_join(t,NULL)==0);
    assert(stress_reads>0);
    s=remote_snapshot();assert(s.scans==first+19999 && s.baseline==90000+s.scans%4096);
}
int main(int argc,char **argv) {
    assert(argc==2);
    pthread_t reader;assert(pthread_create(&reader,NULL,reader_main,NULL)==0);
    if(!strcmp(argv[1],"init-fail")) fail_init=true;
    if(!strcmp(argv[1],"oneshot-fail")) fail_oneshot=true;
    if(!strcmp(argv[1],"benchmark-fail")) fail_initial_benchmark=true;
    if(!strcmp(argv[1],"invalid-baseline")) base=0;
    if(!strcmp(argv[1],"invalid-max-baseline")) base=UINT32_MAX;
    if(!strcmp(argv[1],"led-conflict")) {phy_data.led_gpio_present=true;phy_data.led_gpio=12;}
    up_init();
    assert(board_gpio_is_presence_input(12) && board_gpio_is_presence_input(0));
    if(fail_init || fail_oneshot || fail_initial_benchmark || base==0 || base==UINT32_MAX || phy_data.led_gpio_present) {
        assert(!controller_live && !channel_live && !sensor_enabled);
        up_touch_status_t failed=remote_snapshot(); /* init publishes its fault */
        assert(!failed.ready && !failed.active && failed.error!=ESP_OK);
        assert(same(failed,local_snapshot()));
        assert(!up_touch_pressed());assert(same(remote_snapshot(),failed));
        up_request(1000);
        boot=0;now+=1;up_tick();now+=40;up_tick();
#if defined(CONFIG_LIBREFIDO_UP_TOUCH_BUTTON_FALLBACK)
        assert(up_poll()==UP_RESULT_PRESSED); /* physical fallback still works */
#else
        assert(up_poll()==UP_RESULT_PENDING); /* BOOT cannot authorize touch-only builds */
        now+=1001;assert(up_poll()==UP_RESULT_TIMEOUT);
#endif
        return 0;
    }
    if(!strcmp(argv[1],"snapshot")) {snapshot_scenario();return 0;}
    if(!strcmp(argv[1],"preheld")) {
        for(int i=0;i<20;i++) assert(!frame(106000,10));
        release();assert(frame(106000,10));return 0;
    }
    release();
    for(int i=0;i<1000;i++) assert(!frame(100000+(i%41),10));
    assert(frame(106000,10));
    up_touch_status_t snapshot;up_touch_snapshot(&snapshot);assert(snapshot.touches==1);
    assert(frame(103000,10));up_touch_snapshot(&snapshot);assert(snapshot.touches==1);
    assert(!frame(102000,10));
    assert(frame(106000,10));fail_read=true;assert(!frame(106000,10));fail_read=false;
    for(int i=0;i<20;i++) assert(!frame(106000,10));
    release();assert(frame(106000,10));
    now+=251;assert(!up_touch_pressed());assert(!frame(106000,10));
    release();assert(frame(106000,10));
    timeout_on_read=true;assert(!frame(106000,10));timeout_on_read=false;
    assert(!frame(106000,10));release();assert(frame(106000,10));
    base=0;assert(!frame(106000,10));base=100000;
    assert(!frame(106000,10));release();assert(frame(106000,10));
    /* Feed real touch samples through the real request/debounce state machine. */
    release();sample(100000,40);up_request(1000);
    for(int i=0;i<10;i++) {sample(100000,10);assert(up_poll()==UP_RESULT_PENDING);}
    sample(106000,1);sample(106000,40);assert(up_poll()==UP_RESULT_PRESSED);
    up_request(1000);sample(106000,40);assert(up_poll()==UP_RESULT_PENDING);
    sample(100000,1);sample(100000,40);assert(up_poll()==UP_RESULT_PENDING);
    sample(106000,1);sample(106000,40);assert(up_poll()==UP_RESULT_PRESSED);
    sample(100000,1);sample(100000,40);up_request(1000);
    sample(106000,1);sample(106000,40); /* fresh press is already eligible */
    up_cancel();assert(up_poll()==UP_RESULT_CANCELLED); /* cancel must beat that press */
    up_request(1000);sample(106000,40);assert(up_poll()==UP_RESULT_PENDING);
    sample(100000,1);sample(100000,40);assert(up_poll()==UP_RESULT_PENDING);
    sample(106000,1);sample(106000,40);assert(up_poll()==UP_RESULT_PRESSED);
    up_request(50);sample(106000,60);assert(up_poll()==UP_RESULT_TIMEOUT);
    sample(100000,1);sample(100000,40);up_request(50);
    sample(100000,60);assert(up_poll()==UP_RESULT_TIMEOUT);
    return 0;
}
''')
    binary = root / 'touch'
    subprocess.run([cc, '-std=c11', '-Wall', '-Wextra', '-Werror', '-pthread',
                    '-D_POSIX_C_SOURCE=200809L', '-DESP_PLATFORM',
                    '-DCONFIG_IDF_TARGET_ESP32S3', '-I'+str(root), '-I'+str(SRC),
                    '-I'+str(SRC/'up'), str(SRC/'up/up.c'), str(SRC/'up/up_touch.c'),
                    str(harness), '-o', str(binary)], check=True, timeout=30)
    return binary


@pytest.mark.parametrize('scenario', ['normal', 'preheld', 'snapshot', 'init-fail',
                                     'led-conflict', 'oneshot-fail', 'benchmark-fail',
                                     'invalid-baseline', 'invalid-max-baseline'])
def test_capacitive_presence(touch_binary, scenario):
    subprocess.run([str(touch_binary), scenario], check=True, timeout=15)
