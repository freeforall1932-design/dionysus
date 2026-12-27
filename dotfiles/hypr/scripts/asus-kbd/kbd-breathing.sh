#!/bin/bash
# ─────────────────────────────────────────────────────────────────────────────
#  Toggles ASUS keyboard backlight "breathing" effect.
#  Bound to XF86Launch3 (F4) in Hyprland config.
# ─────────────────────────────────────────────────────────────────────────────

KEY_BRIGHTNESS_PATH="${KBD_BRIGHTNESS_PATH:-/sys/class/leds/asus::kbd_backlight/brightness}"
if [[ -n "${KBD_MAX_BRIGHTNESS:-}" ]]; then
    MAX_BRIGHTNESS="$KBD_MAX_BRIGHTNESS"
else
    MAX_BRIGHTNESS=$(cat /sys/class/leds/asus::kbd_backlight/max_brightness)
fi

SLEEP_TIME="${KBD_SLEEP_TIME:-0.2}"  # Adjust speed for slower effect
MIN_BRIGHTNESS=1  # Prevents light from turning completely off

# A per-user runtime directory avoids the shared, predictable /tmp PID-file
# attack. Refuse a pre-existing symlink or a directory owned by somebody else.
UID_NOW=$(id -u)
RUNTIME_ROOT="${XDG_RUNTIME_DIR:-/tmp}"
PID_DIR="$RUNTIME_ROOT/kbd-breathing-$UID_NOW"
if [[ -L "$PID_DIR" ]]; then
    echo "kbd-breathing: refusing symlink runtime directory: $PID_DIR" >&2
    exit 1
fi
if ! mkdir -p -- "$PID_DIR"; then
    echo "kbd-breathing: cannot create runtime directory: $PID_DIR" >&2
    exit 1
fi
if [[ $(stat -c '%u' -- "$PID_DIR") != "$UID_NOW" ]]; then
    echo "kbd-breathing: runtime directory is not owned by this user: $PID_DIR" >&2
    exit 1
fi
if ! chmod 700 -- "$PID_DIR"; then
    echo "kbd-breathing: cannot secure runtime directory: $PID_DIR" >&2
    exit 1
fi
PID_FILE="$PID_DIR/kbd-breathing.pid"

# Serialize only the PID-file critical sections, not the breathing loop. The
# directory itself is the lock object, so no predictable lock file is needed.
# A new invocation and an old process's EXIT cleanup therefore cannot interleave
# between checking ownership, removing the PID file, and restoring brightness.
if ! command -v flock >/dev/null 2>&1; then
    echo "kbd-breathing: flock is required for safe PID-file handling" >&2
    exit 1
fi
exec 9<"$PID_DIR"

process_is_ours() {
    local pid="$1" script_path
    [[ "$pid" =~ ^[1-9][0-9]*$ ]] || return 1
    kill -0 "$pid" 2>/dev/null || return 1
    [[ -r "/proc/$pid/cmdline" ]] || return 1
    script_path=$(readlink -f -- "$0" 2>/dev/null || printf '%s' "$0")
    # The process must be this script, not merely a process with a reused PID.
    tr '\0' '\n' < "/proc/$pid/cmdline" | grep -Fx -- "$0" >/dev/null 2>&1 && return 0
    tr '\0' '\n' < "/proc/$pid/cmdline" | grep -Fx -- "$script_path" >/dev/null 2>&1
}

# If this script is already running, stop only that verified process. A stale
# PID file (including one naming an unrelated process) is removed without a
# signal, then a fresh instance can start.
if ! flock -x 9; then
    echo "kbd-breathing: cannot acquire runtime lock" >&2
    exit 1
fi
if [[ -e "$PID_FILE" && ! -f "$PID_FILE" && ! -L "$PID_FILE" ]]; then
    echo "kbd-breathing: refusing non-regular PID file: $PID_FILE" >&2
    flock -u 9
    exit 1
fi
if [[ -e "$PID_FILE" || -L "$PID_FILE" ]]; then
    pid=""
    if [[ -f "$PID_FILE" && ! -L "$PID_FILE" ]]; then
        read -r pid < "$PID_FILE" || true
    fi
    if [[ -n "$pid" ]] && process_is_ours "$pid"; then
        kill "$pid" 2>/dev/null || true
        rm -f -- "$PID_FILE"
        printf '3\n' > "$KEY_BRIGHTNESS_PATH"
        flock -u 9
        exit 0
    fi
    rm -f -- "$PID_FILE"
fi

if ! printf '%s\n' "$$" > "$PID_FILE"; then
    echo "kbd-breathing: cannot write PID file: $PID_FILE" >&2
    flock -u 9
    exit 1
fi
flock -u 9

cleanup() {
    trap - EXIT INT TERM
    local owner=""
    if ! flock -x 9; then
        return
    fi
    if [[ -f "$PID_FILE" && ! -L "$PID_FILE" ]]; then
        read -r owner < "$PID_FILE" || true
        if [[ "$owner" == "$$" ]]; then
            rm -f -- "$PID_FILE"
            # Another invocation may have taken over while this process was
            # exiting. The lock and owner check make that state transition
            # atomic with respect to the other invocation.
            printf '3\n' > "$KEY_BRIGHTNESS_PATH" 2>/dev/null || true
        fi
    fi
    flock -u 9
}
trap cleanup EXIT
trap 'exit 0' INT TERM

while true; do
    # Fade in
    for level in $(seq "$MIN_BRIGHTNESS" "$MAX_BRIGHTNESS"); do
        printf '%s\n' "$level" > "$KEY_BRIGHTNESS_PATH"
        sleep "$SLEEP_TIME" 9<&-
    done

    # Fade out (but never go below MIN_BRIGHTNESS)
    for level in $(seq "$MAX_BRIGHTNESS" -1 "$MIN_BRIGHTNESS"); do
        printf '%s\n' "$level" > "$KEY_BRIGHTNESS_PATH"
        sleep "$SLEEP_TIME" 9<&-
    done
done
