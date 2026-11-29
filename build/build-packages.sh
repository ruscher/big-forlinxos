#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Build the Big ForlinxOS packages (packages/*) into a local pacman
# repository that build/mkrootfs.sh installs from (-r REPO).
#
#   build/build-packages.sh [-o REPO_DIR] [package ...]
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
ALL=(bigforlinx-ffmpeg-v4l2request bigforlinx-moonlight bigforlinx-ok3576c-dkms bigforlinx-ok3576c-dtb)

die() { echo "build-packages: $*" >&2; exit 1; }
log() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }

while [[ $# -gt 0 ]]; do
	case $1 in
	-o) REPO=$2; shift 2 ;;
	-h|--help) sed -n '3,12p' "$0"; exit 0 ;;
	-*) die "unknown option: $1" ;;
	*) break ;;
	esac
done
PKGS=("${@:-${ALL[@]}}")

[[ $EUID -ne 0 ]] || die "run as a normal user (makepkg must not run as root)"
[[ $(uname -m) == aarch64 ]] || die "must run on aarch64"
command -v makepkg >/dev/null && command -v repo-add >/dev/null || die "pacman/makepkg missing"

mkdir -p "$REPO"
REPO=$(cd "$REPO" && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

for p in "${PKGS[@]}"; do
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
# newest version of each package only; -R drops the files it replaces
mapfile -t files < <(cd "$REPO" && ls -t -- *.pkg.tar.* | grep -v '\.sig$')
repo-add -q -R -n "$REPO/bigforlinx.db.tar.zst" "${files[@]/#/$REPO/}"
log "done: $REPO"
ls -1 "$REPO"
