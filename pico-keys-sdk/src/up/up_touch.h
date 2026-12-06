/* SPDX-License-Identifier: AGPL-3.0-or-later */
#ifndef LF_UP_TOUCH_H
#define LF_UP_TOUCH_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    bool ready;
    bool active;
    uint32_t baseline;
    uint32_t smooth;
    uint32_t threshold;
    uint32_t scans;
    uint32_t touches;
    int error;
} up_touch_status_t;

bool up_touch_init(void);
/* False on errors, stale samples, or until a stable release was observed. */
bool up_touch_pressed(void);
/* Diagnostics only: there is deliberately no command to set presence.
 * Callable from any task (not from ISRs). Copies the state published at the
 * end of the last completed up_touch_init()/up_touch_pressed() call, so all
 * fields come from that one call; it never exposes a partially computed poll.
 * Calls in progress are not waited for; the copy may be one poll old. */
void up_touch_snapshot(up_touch_status_t *status);

#endif
