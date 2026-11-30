#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# The picture Moonlight shows for this console's "Desktop" entry (600x830, the
# shape of Moonlight's tiles): the Big ForlinxOS wallpaper, a dark fade for the
# text, the logo and the name. Built from branding/; the launcher ships the PNG
# and writes it into Sunshine's apps.json (share.py).
#   tools/make-moonlight-cover.sh [out.png]
set -euo pipefail
TOP=$(cd "$(dirname "$0")/.." && pwd)
out=${1:-$TOP/launcher/bigforlinx_home/data/moonlight-desktop.png}
bold=/usr/share/fonts/noto/NotoSans-Bold.ttf
regular=/usr/share/fonts/noto/NotoSans-Regular.ttf
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
# the medallion of the wallpaper sits left of centre: crop around it
magick "$TOP/branding/wallpaper.jpg" -resize x830 -gravity center -crop 600x830+0+0 +repage "$tmp/bg.png"
magick -size 600x830 gradient:"rgba(8,10,28,0.15)"-"rgba(8,10,28,0.92)" "$tmp/fade.png"
magick "$TOP/branding/logo.png" -resize 300x300 \( +clone -background "#22d3ee" -shadow 70x18+0+0 \) +swap \
	-background none -layers merge +repage "$tmp/logo.png"
magick "$tmp/bg.png" "$tmp/fade.png" -composite \
	"$tmp/logo.png" -gravity center -geometry +0-120 -composite \
	-font "$bold" -fill "#eceeff" -pointsize 54 -gravity center -annotate +0+130 "Big ForlinxOS" \
	-font "$regular" -fill "#b8bdda" -pointsize 36 -annotate +0+200 "Desktop" \
	-fill "#22d3ee" -draw "roundrectangle 240,640 360,646 3,3" \
	-strip "$out"
echo "$out"
