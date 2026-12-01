#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Build the Big ForlinxOS packages (packages/*) into a local pacman
# repository that build/mkrootfs.sh installs from (-r REPO).
#
#   build/build-packages.sh [-o REPO_DIR] [--index-only] [package ...]
#
# Runs on aarch64 (the board, an ARM64 runner or QEMU) as a normal user:
# makepkg refuses root and builds must never run as root. sudo is used only
# to install bigforlinx-ffmpeg-v4l2request, a build dependency of
# bigforlinx-moonlight that no other repository provides.
set -Eeuo pipefail
umask 022

HERE=$(cd "$(dirname "$0")" && pwd)
TOP=$(cd "$HERE/.." && pwd)
REPO=$TOP/repo/aarch64
# dependency order
ALL=(bigforlinx-ffmpeg-v4l2request bigforlinx-moonlight bigforlinx-ok3576c-dkms bigforlinx-ok3576c-dtb
     bigforlinx-joypad-autoconfig bigforlinx-dolphin-sys bigforlinx-libretro-cores bigforlinx-libretro-gles bigforlinx-libretro-pcsx sunshine
     mangohud bigforlinx-home armsx2)

die() { echo "build-packages: $*" >&2; exit 1; }
log() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }

while [[ $# -gt 0 ]]; do
	case $1 in
	-o) REPO=$2; shift 2 ;;
	--index-only) INDEX_ONLY=1; shift ;;
	-h|--help) sed -n '3,12p' "$0"; exit 0 ;;
	-*) die "unknown option: $1" ;;
	*) break ;;
	esac
done
PKGS=("${@:-${ALL[@]}}")
[[ -n ${INDEX_ONLY:-} ]] && PKGS=()

[[ $EUID -ne 0 ]] || die "run as a normal user (makepkg must not run as root)"
[[ $(uname -m) == aarch64 ]] || die "must run on aarch64"
command -v makepkg >/dev/null && command -v repo-add >/dev/null || die "pacman/makepkg missing"

mkdir -p "$REPO"
REPO=$(cd "$REPO" && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

for p in ${PKGS[@]+"${PKGS[@]}"}; do
	[[ -f $TOP/packages/$p/PKGBUILD ]] || die "unknown package: $p"
	log "$p"
	# BUILDDIR keeps src/ and pkg/ out of the tree; PKGDEST is the repository
	(cd "$TOP/packages/$p" && BUILDDIR=$WORK PKGDEST=$REPO \
		makepkg --syncdeps --noconfirm --force --cleanbuild)
	if [[ $p == bigforlinx-ffmpeg-v4l2request ]]; then
		# needed to build bigforlinx-moonlight
		f=$(cd "$TOP/packages/$p" && PKGDEST=$REPO makepkg --packagelist | head -1)
		sudo pacman -U --needed --noconfirm "$f"
	fi
done

log "repository index"
# Rebuild the index with the newest version of each package (pacman's own
# vercmp, not file dates) and delete the superseded files.
declare -A best=()
shopt -s nullglob
for f in "$REPO"/*.pkg.tar.*; do
	[[ $f == *.sig ]] && continue
	b=${f##*/}; b=${b%.pkg.tar.*}         # name-ver-rel-arch
	name=${b%-*-*-*}; ver=${b#"$name"-}; ver=${ver%-*}
	cur=${best[$name]:-}
	if [[ -z $cur ]]; then best[$name]=$f; continue; fi
	cb=${cur##*/}; cb=${cb%.pkg.tar.*}; cver=${cb#"$name"-}; cver=${cver%-*}
	if (( $(vercmp "$ver" "$cver") > 0 )); then rm -f "$cur"; best[$name]=$f; else rm -f "$f"; fi
done
rm -f "$REPO"/bigforlinx.{db,files}{,.tar.zst,.tar.zst.old}
repo-add -q "$REPO/bigforlinx.db.tar.zst" "${best[@]}"
log "done: $REPO"
ls -1 "$REPO"
