#!/usr/bin/env bash
# Offline regression for the breathing script's PID-file boundary.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
SCRIPT="$SCRIPT_DIR/kbd-breathing.sh"
TMP=$(mktemp -d)
APP_PID=""
OTHER_PID=""
cleanup() {
    if [[ -n "$APP_PID" ]]; then kill "$APP_PID" 2>/dev/null || true; fi
    if [[ -n "$OTHER_PID" ]]; then kill "$OTHER_PID" 2>/dev/null || true; fi
    if [[ -n "$APP_PID" ]]; then wait "$APP_PID" 2>/dev/null || true; fi
    if [[ -n "$OTHER_PID" ]]; then wait "$OTHER_PID" 2>/dev/null || true; fi
    rm -rf -- "$TMP"
}
trap cleanup EXIT

mkdir -p "$TMP/runtime"
printf '3\n' > "$TMP/brightness"
sleep 30 & OTHER_PID=$!
UID_NOW=$(id -u)
PID_DIR="$TMP/runtime/kbd-breathing-$UID_NOW"
mkdir -p "$PID_DIR"
# A stale file naming another process must never authorize a kill.
printf '%s\n' "$OTHER_PID" > "$PID_DIR/kbd-breathing.pid"

export KBD_BRIGHTNESS_PATH="$TMP/brightness"
export KBD_MAX_BRIGHTNESS=3
export KBD_SLEEP_TIME=0.01
export XDG_RUNTIME_DIR="$TMP/runtime"
bash "$SCRIPT" & APP_PID=$!
ready=0
for _ in $(seq 1 100); do
    if [[ -f "$PID_DIR/kbd-breathing.pid" ]] \
        && [[ $(cat "$PID_DIR/kbd-breathing.pid") != "$OTHER_PID" ]] \
        && kill -0 "$APP_PID" 2>/dev/null; then
        ready=1
        break
    fi
    sleep 0.02
done
if [[ "$ready" != 1 ]]; then
    echo "kbd-breathing regression: fresh instance did not start" >&2
    exit 1
fi
if ! kill -0 "$OTHER_PID" 2>/dev/null; then
    echo "kbd-breathing regression: unrelated process was killed" >&2
    exit 1
fi

# The second invocation must stop the verified breathing process, not the
# unrelated process named by the stale file.
bash "$SCRIPT"
wait "$APP_PID"
APP_PID=""
kill -0 "$OTHER_PID" 2>/dev/null
[[ $(cat "$TMP/brightness") == 3 ]]

# Simulate a takeover while the old process is exiting. Its cleanup must not
# remove the new owner's PID file or restore the old visual state.
export KBD_SLEEP_TIME=1
bash "$SCRIPT" & APP_PID=$!
ready=0
for _ in $(seq 1 100); do
    if [[ -f "$PID_DIR/kbd-breathing.pid" ]] \
        && [[ $(cat "$PID_DIR/kbd-breathing.pid") == "$APP_PID" ]] \
        && [[ $(cat "$TMP/brightness") == 1 ]]; then
        ready=1
        break
    fi
    sleep 0.02
done
if [[ "$ready" != 1 ]]; then
    echo "kbd-breathing regression: takeover fixture did not start" >&2
    exit 1
fi
printf '2\n' > "$TMP/brightness"
printf '%s\n' "$OTHER_PID" > "$PID_DIR/kbd-breathing.pid"
kill -TERM "$APP_PID"
wait "$APP_PID"
APP_PID=""
[[ $(cat "$PID_DIR/kbd-breathing.pid") == "$OTHER_PID" ]]
[[ $(cat "$TMP/brightness") == 2 ]]
rm -f -- "$PID_DIR/kbd-breathing.pid"
echo "kbd-breathing PID and cleanup regressions: ok"
