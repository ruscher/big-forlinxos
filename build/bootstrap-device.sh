#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Big ForlinxOS - build the system ON the board, starting from any aarch64
# Linux (e.g. the factory Buildroot image).
#
# 1. unpacks the official Arch Linux ARM tarball (already verified on the PC:
#    GPG + SHA-256) into a temporary bootstrap environment,
# 2. inside it installs arch-install-scripts,
# 3. runs build/mkrootfs.sh into the mounted target partition.
#
# usage (as root on the board, repository copied to /root/big-forlinxos):
#   bootstrap-device.sh <alarm-tarball> <sha256> <target-mountpoint> "<profiles>" [pubkey]
set -Eeuo pipefail
# Never inherit a restrictive umask (the factory shell uses 077)
umask 022

TARBALL=$1 SHA=$2 TARGET=$3 PROFILES=$4 PUBKEY=${5:-}
TOP=$(cd "$(dirname "$0")/.." && pwd)
BS=${BS:-/opt/alarm-bootstrap}

log() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
die() { echo "bootstrap: $*" >&2; exit 1; }

[[ $(id -u) -eq 0 ]] || die "run as root"
[[ $(uname -m) == aarch64 ]] || die "aarch64 only"
mountpoint -q "$TARGET" || die "$TARGET is not mounted"
echo "$SHA  $TARBALL" | sha256sum -c - >/dev/null || die "tarball checksum mismatch"

if [[ ! -x $BS/usr/bin/pacman ]]; then
	log "unpacking Arch Linux ARM bootstrap into $BS"
	rm -rf "$BS"; mkdir -p "$BS"
	tar -xzf "$TARBALL" -C "$BS"
fi

cleanup() {
	for m in "$BS/build/target" "$BS/build/src" "$BS/run" "$BS/dev/pts" "$BS/dev" "$BS/sys" "$BS/proc" "$BS"; do
		mountpoint -q "$m" && umount -l "$m"
	done
	return 0
}
trap cleanup EXIT

# pacman needs the chroot root to be a mount point (disk space checks)
mountpoint -q "$BS" || mount --bind "$BS" "$BS"
mount -t proc proc "$BS/proc"
mount --rbind /sys "$BS/sys"
mount --rbind /dev "$BS/dev"
mountpoint -q "$BS/dev/pts" || mount -t devpts devpts "$BS/dev/pts"
mount -t tmpfs tmpfs "$BS/run"
rm -f "$BS/etc/resolv.conf"; cp -L /etc/resolv.conf "$BS/etc/resolv.conf"
mkdir -p "$BS/build/src" "$BS/build/target"
mount --bind "$TOP" "$BS/build/src"
mount --bind "$TARGET" "$BS/build/target"
[[ -n $PUBKEY ]] && cp "$PUBKEY" "$BS/build/pubkey"

log "preparing bootstrap environment"
chroot "$BS" /bin/bash -euo pipefail -c '
	# The factory kernel may lack features the pacman sandbox wants.
	grep -q "^DisableSandbox" /etc/pacman.conf || sed -i "/^\[options\]/a DisableSandbox" /etc/pacman.conf
	pacman-key --init >/dev/null 2>&1
	pacman-key --populate archlinuxarm >/dev/null 2>&1
	pacman -Syu --noconfirm --needed arch-install-scripts python >/dev/null
'

log "building Big ForlinxOS into $TARGET (profiles: $PROFILES)"
key=()
[[ -n $PUBKEY ]] && key=(-k /build/pubkey)
chroot "$BS" /bin/bash -c "/build/src/build/mkrootfs.sh -t /build/target -p '$PROFILES' ${key[*]} ${BF_DEV:+--dev}"
log "done"
