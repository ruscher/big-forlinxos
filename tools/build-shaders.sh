#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Compile the launcher's shaders (qml/shaders/*.frag|*.vert) into .qsb files
# Qt Quick loads at run time. The .qsb files are committed: the board needs
# no shader compiler. Needs qsb (qt6-shadertools).
#
#   tools/build-shaders.sh
set -Eeuo pipefail
TOP=$(cd "$(dirname "$0")/.." && pwd)
QSB=${QSB:-$(command -v qsb || echo /usr/lib/qt6/bin/qsb)}
[[ -x $QSB ]] || { echo "build-shaders: qsb not found (qt6-shadertools)" >&2; exit 1; }
shopt -s nullglob
for f in "$TOP"/launcher/bigforlinx_home/qml/shaders/*.{frag,vert}; do
	# OpenGL ES 2/3 (the board), desktop GL (screenshots), Vulkan, D3D, Metal
	"$QSB" --glsl "100 es,300 es,120,150" --hlsl 50 --msl 12 -O -o "$f.qsb" "$f"
	echo "$f.qsb"
done
