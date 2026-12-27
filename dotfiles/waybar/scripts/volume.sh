#!/bin/bash
# ── volume.sh ─────────────────────────────────────────────
# Description: Shows current audio volume with ASCII bar + tooltip
# Usage: Waybar `custom/volume` every 1s
# Dependencies: wpctl, awk, seq, printf
# ───────────────────────────────────────────────────────────

# Get raw volume and convert to int. wpctl missing or failing must not take
# the whole module down with unbound-variable and arithmetic errors.
vol_raw=$(wpctl get-volume @DEFAULT_AUDIO_SINK@ 2>/dev/null | awk '{ print $2 }')
if [ -z "$vol_raw" ]; then
  echo '{"text":"", "tooltip":"Audio: wpctl unavailable"}'
  exit 0
fi
vol_int=$(awk -v v="$vol_raw" 'BEGIN { printf "%d", v * 100 }')
[ -z "$vol_int" ] && vol_int=0

# Check mute status
is_muted=$(wpctl get-volume @DEFAULT_AUDIO_SINK@ | grep -q MUTED && echo true || echo false)

# Get default sink description (human-readable)
sink=$(wpctl status 2>/dev/null | awk '/Sinks:/,/Sources:/' | grep '\*' | cut -d'.' -f2- | sed 's/^\s*//; s/\[.*//')
# Escape for JSON: quotes or backslashes in a sink name break waybar parsing.
sink=${sink//\\/\\\\}
sink=${sink//\"/\\\"}

# Icon logic
if [ "$is_muted" = true ]; then
  icon=""
  vol_int=0
elif [ "$vol_int" -lt 50 ]; then
  icon=""
else
  icon=""
fi

# ASCII bar (PipeWire can report >100% volume; seq 1 -5 once made this emit
# a malformed bar, so the bar length is clamped to 0..100)
bar_vol=$vol_int
[ "$bar_vol" -gt 100 ] && bar_vol=100
[ "$bar_vol" -lt 0 ] && bar_vol=0
filled=$((bar_vol / 10))
empty=$((10 - filled))
# printf with no arguments still prints its format once, so a zero-length
# side must be skipped or the bar gains a phantom block at 0% and 100%.
bar=""
pad=""
[ "$filled" -gt 0 ] && bar=$(printf '█%.0s' $(seq 1 $filled))
[ "$empty" -gt 0 ] && pad=$(printf '░%.0s' $(seq 1 $empty))
ascii_bar="[$bar$pad]"

# Color logic
if [ "$is_muted" = true ] || [ "$vol_int" -lt 10 ]; then
  fg="#bf616a" # red
elif [ "$vol_int" -lt 50 ]; then
  fg="#fab387" # orange
else
  fg="#56b6c2" # cyan
fi

# Tooltip text
if [ "$is_muted" = true ]; then
  tooltip="Audio: Muted\nOutput: $sink"
else
  tooltip="Audio: $vol_int%\nOutput: $sink"
fi

# Final JSON output
echo "{\"text\":\"<span foreground='$fg'>$icon $ascii_bar $vol_int%</span>\",\"tooltip\":\"$tooltip\"}"

