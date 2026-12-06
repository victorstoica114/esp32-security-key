# Experimental native capacitive user presence

The optional ESP32-S3 input uses its native touch controller, initially on
GPIO12. GPIO8 through GPIO13 all have native touch channels. The regular builds
continue to use the physical GPIO button. Touch builds keep BOOT/GPIO0 as a
physical fallback unless `CONFIG_LIBREFIDO_UP_TOUCH_BUTTON_FALLBACK` is disabled.

Connect a short wire and small metal electrode to the pin marked IO12/GPIO12.
Espressif recommends a series resistor in the 470 ohm to 2 kilohm range,
typically 510 ohms. The electrode is a capacitive input, not a connection to
3.3 V or ground. Leave it untouched during startup calibration.

The touch build uses the ESP-IDF 5.5 native sensor driver and hardware filtering.
The initial threshold is 5% above the calibrated idle count; release uses half
that difference for hysteresis. The existing user-presence debounce still
applies. A held input at request start must be released before a new press can
authorize it. After missing/stale/invalid samples, the touch adapter requires a
stable release again. There is no USB command to inject presence. The LED pin
cannot be reassigned to the touch electrode through management commands.

`librefido info --help` describes the host tool options; the `board.touch`
information returned by `Management.info()` is read-only. It includes GPIO,
ready/active flags, baseline, smooth count, threshold, fallback, error and scan
counter and physical touch-edge count. These measurements contain no credential
material. Keep device info captures and firmware images outside Git.

Use the hardware BOOT button to approve installing this build from the original
firmware. Its A/B update can be left unconfirmed while validating the sensor.
Only confirm after actual touch and no-touch tests succeed; a restart of an
unconfirmed image returns to the previous firmware. Partition layout, root
keys, eFuses and profile data are not changed by the touch feature.

Host tests cover no-touch noise, hysteresis, pre-held touch, initialization and
read failures, stale scans, timeout interrupts, LED pin conflict, physical
fallback and the real user-presence state machine. On an ESP32-S3 with Secure
Boot and flash encryption already enabled, hardware validation passed local
FIDO2 registration and authentication using the electrode, rejection of a
request without a touch, preservation of existing resident credentials, and
retention of the confirmed touch firmware after a normal restart. Both touch
builds and both original button builds also compile with ESP-IDF 5.5.4.
Capacitance thresholds depend on the electrode and wiring.

## Operational limits

Touch also feeds the inherited idle gestures. When an OTP button slot is
configured and its store is unlocked, a short idle touch can type an OTP into
the focused application. A five-second idle hold can switch to another profile
and restart the device when another profile exists. These actions need no
pending FIDO request. Release the electrode before the restart; calibration
with a finger or metal object on it can reduce sensitivity. The host tests
exercise pre-held input relative to a supplied baseline, not the physical
calibration process or resistance to environmental interference.

A stored LED pin from an older, non-touch build can already equal GPIO12.
Touch then refuses to initialize. Check the stored LED assignment before
enabling touch, and keep BOOT fallback available until the new configuration
has been verified. New management commands reject either presence pin as an
LED assignment.

The touch input's state machine runs only on the core0 task, which owns its
working state; ISR callbacks only update lock-free atomic counters. At the end
of every initialization or poll, including early returns and faults, that task
copies the complete status into a separate published record under a FreeRTOS
`portMUX` critical section. The management task copies the published record
under the same lock. The lock covers only those small in-memory copies, never
sensor driver calls, waiting, logging or CBOR encoding. A diagnostic read
therefore returns all fields from one completed initialization or poll and
never a partially computed one. It can be one poll behind the sensor, and
consecutive host reads can come from different polls. Diagnostics are
troubleshooting information and do not authorize any operation; presence
decisions use the core0 task's own state, not the published copy.

Host regressions compile with and without BOOT fallback and check sensor-init,
oneshot, benchmark-read and invalid-baseline failures, as well as cancellation
while touch is held. A threaded host test pauses a poll between its benchmark
and smooth reads and checks that a reader on another thread still gets the
previous complete status, then the new one. It also checks publication after
fault and early-return paths. The host lock is a pthread mutex standing in for
`portMUX`, so this does not test the ESP32-S3 spinlock itself. Hardware
validation used BOOT fallback enabled. This bounded review and the tests are
not a full audit of the inherited crypto,
USB parsers or third-party dependencies, and are not FIDO certification.

References:

- [ESP32-S3 touch GPIOs and electrode guidance](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html#touch-sensor)
- [ESP-IDF 5.5 capacitive touch driver](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/api-reference/peripherals/cap_touch_sens.html)
