#!/bin/bash
# ── battery.sh ─────────────────────────────────────────────
# Description: Shows battery % with ASCII bar + dynamic tooltip
# Usage: Waybar `custom/battery` every 10s
# Dependencies: upower, awk, seq, printf
#  ──────────────────────────────────────────────────────────

capacity=$(cat /sys/class/power_supply/BAT0/capacity 2>/dev/null)
status=$(cat /sys/class/power_supply/BAT0/status 2>/dev/null)

# A missing battery must not spam waybar's log with arithmetic errors.
if [ -z "$capacity" ] || [ -z "$status" ]; then
  echo '{"text":"", "tooltip":"Battery: no data"}'
  exit 0
fi

# Get detailed info from upower
time_to_empty=$(upower -i /org/freedesktop/UPower/devices/battery_BAT0 | awk -F: '/time to empty/ {print $2}' | xargs)
time_to_full=$(upower -i /org/freedesktop/UPower/devices/battery_BAT0 | awk -F: '/time to full/ {print $2}' | xargs)

# Icons
charging_icons=(󰢜 󰂆 󰂇 󰂈 󰢝 󰂉 󰢞 󰂊 󰂋 󰂅)
default_icons=(󰁺 󰁻 󰁼 󰁽 󰁾 󰁿 󰂀 󰂁 󰂂 󰁹)

index=$((capacity / 10))
[ $index -ge 10 ] && index=9

if [[ "$status" == "Charging" ]]; then
    icon=${charging_icons[$index]}
elif [[ "$status" == "Full" ]]; then
    icon="󰂅"
else
    icon=${default_icons[$index]}
fi

# ASCII bar
filled=$((capacity / 10))
empty=$((10 - filled))
# printf with no arguments still prints its format once, so a zero-length
# side must be skipped or the bar gains a phantom block at 0% and 100%.
bar=""
pad=""
[ "$filled" -gt 0 ] && bar=$(printf '█%.0s' $(seq 1 $filled))
[ "$empty" -gt 0 ] && pad=$(printf '░%.0s' $(seq 1 $empty))
ascii_bar="[$bar$pad]"

# Color thresholds
if [ "$capacity" -lt 20 ]; then
    fg="#bf616a"  # red
elif [ "$capacity" -lt 55 ]; then
    fg="#fab387"  # orange
else
    fg="#56b6c2"  # cyan
fi


# Tooltip text — the ETAs are finally used; escape for JSON so quotes or
# backslashes in upower output cannot produce invalid waybar JSON.
if [ "$status" = "Charging" ]; then
  tooltip="Battery: $capacity% — charging"
  [ -n "$time_to_full" ] && tooltip="$tooltip, full in $time_to_full"
elif [ "$status" = "Full" ]; then
  tooltip="Battery: full"
else
  tooltip="Battery: $capacity%"
  [ -n "$time_to_empty" ] && tooltip="$tooltip, empty in $time_to_empty"
fi
tooltip=${tooltip//\\/\\\\}
tooltip=${tooltip//\"/\\\"}

# JSON output
echo "{\"text\":\"<span foreground='$fg'>$icon $ascii_bar $capacity%</span>\",\"tooltip\":\"$tooltip\"}"

