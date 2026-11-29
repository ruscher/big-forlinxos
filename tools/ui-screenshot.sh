#!/usr/bin/env bash
# Render the launcher in a virtual X server with an isolated HOME and save a
# screenshot. Never touches the real home directory or the real screen.
#   tools/ui-screenshot.sh out.png [keys] [theme] [WxH] [fixture-home]
set -euo pipefail
TOP=$(cd "$(dirname "$0")/.." && pwd)
out=$(realpath -m "$1"); keys=${2:-}; theme=${3:-dark}; size=${4:-1920x1080}; fixture=${5:-}
sandbox=$(mktemp -d)
trap 'rm -rf "$sandbox"' EXIT
[[ -n $fixture ]] && cp -a "$fixture/." "$sandbox/"
mkdir -p "$sandbox/.config/bigforlinx"
printf '{"theme": "%s", "sounds": false}\n' "$theme" > "$sandbox/.config/bigforlinx/home.json"
cd "$TOP/launcher"
QT_FORCE_STDERR_LOGGING=1 HOME=$sandbox XDG_CONFIG_HOME=$sandbox/.config XDG_DATA_HOME=$sandbox/.local/share \
QT_QPA_PLATFORM=xcb BIGFORLINX_MEDIA_ROOT=$sandbox/media BIGFORLINX_SCREENSHOT=$out BIGFORLINX_KEYS=$keys BIGFORLINX_SIZE=$size \
timeout 60 xvfb-run -a -s "-screen 0 ${size}x24" python3 -m bigforlinx_home --windowed 2>&1 |
	grep -vE "^\[(gamepad|library|screenshot)\]" || true
[[ -s $out ]] || { echo "screenshot failed: $out" >&2; exit 1; }
