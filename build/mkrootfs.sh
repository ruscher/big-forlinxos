#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Big ForlinxOS - build a root filesystem from package profiles + overlay.
#
# Runs as root on any Arch Linux ARM (aarch64) environment with
# arch-install-scripts: the board itself, an ARM64 CI runner or QEMU.
# The result is fully described by: profiles/*.packages, rootfs/overlay/,
# build/configure-rootfs.sh and the package versions recorded in the
# generated manifest (/usr/share/bigforlinx/manifest.txt).
#
# usage: mkrootfs.sh -t /mnt/target [-p "base hw-rk3576 gaming"] [-k pubkey]
#                    [-r /path/to/localrepo] [--dev]
set -Eeuo pipefail
# Never inherit a restrictive umask (the factory shell uses 077)
umask 022

HERE=$(cd "$(dirname "$0")" && pwd)
TOP=$(cd "$HERE/.." && pwd)
TARGET=""
PROFILES="base hw-rk3576"
SSH_KEY=""
LOCALREPO=""
DEV=0

die() { echo "mkrootfs: $*" >&2; exit 1; }
log() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }

while [[ $# -gt 0 ]]; do
	case $1 in
	-t) TARGET=$2; shift 2 ;;
	-p) PROFILES=$2; shift 2 ;;
	-k) SSH_KEY=$2; shift 2 ;;
	-r) LOCALREPO=$2; shift 2 ;;
	--dev) DEV=1; shift ;;
	-h|--help) sed -n '3,16p' "$0"; exit 0 ;;
	*) die "unknown argument: $1" ;;
	esac
done

[[ $EUID -eq 0 ]] || die "must run as root"
[[ $(uname -m) == aarch64 ]] || die "must run on aarch64 (use the board, an ARM64 runner or QEMU)"
[[ -n $TARGET && -d $TARGET ]] || die "target directory missing (-t)"
mountpoint -q "$TARGET" || die "$TARGET is not a mount point"
command -v pacstrap >/dev/null || die "pacstrap not found (pacman -S arch-install-scripts)"

# Collect packages from the selected profiles
PKGS=()
for p in $PROFILES; do
	f="$TOP/profiles/$p.packages"
	[[ -f $f ]] || die "unknown profile: $p"
	mapfile -t -O "${#PKGS[@]}" PKGS < <(grep -vE '^\s*(#|$)' "$f")
done
log "profiles: $PROFILES (${#PKGS[@]} packages)"

CONF=$(mktemp)
cleanup() {
	rm -f "$CONF"
	# pacstrap -K starts a gpg-agent inside the target; left running (above
	# all after a failure) it keeps the target busy and it cannot be unmounted
	gpgconf --homedir "$TARGET/etc/pacman.d/gnupg" --kill all 2>/dev/null || true
}
trap cleanup EXIT
cp "$HERE/pacman.conf" "$CONF"
if [[ -n $LOCALREPO ]]; then
	# The local repository holds Big ForlinxOS packages built with makepkg
	sed -i "/^\[core\]/i [bigforlinx]\nSigLevel = Optional TrustAll\nServer = file://$LOCALREPO\n" "$CONF"
fi

log "pacstrap"
# Upstream packaging overlap (same file in two Arch Linux ARM packages):
#   libretro-core-info and libretro-pcsx-rearmed both ship pcsx_rearmed_libretro.info
# --overwrite only covers files already on disk, never two packages of the
# same transaction: install the second package in a transaction of its own.
LATE=(libretro-pcsx-rearmed)
OVERWRITE=(--overwrite /usr/share/libretro/info/pcsx_rearmed_libretro.info)
FIRST=() SECOND=()
for p in "${PKGS[@]}"; do
	if [[ " ${LATE[*]} " == *" $p "* ]]; then SECOND+=("$p"); else FIRST+=("$p"); fi
done
pacstrap -C "$CONF" -K -c "$TARGET" "${FIRST[@]}"
if (( ${#SECOND[@]} )); then
	# inside the new system (its keyring and hooks; arch-chroot mounts a fresh
	# tmpfs on /tmp, hence /var/tmp) with the build's
	# repositories, so versions match the first transaction
	install -m644 "$CONF" "$TARGET/var/tmp/bigforlinx-build-pacman.conf"
	arch-chroot "$TARGET" pacman --config /var/tmp/bigforlinx-build-pacman.conf -S --noconfirm \
		--needed --disable-sandbox "${OVERWRITE[@]}" "${SECOND[@]}"
	rm -f "$TARGET/var/tmp/bigforlinx-build-pacman.conf"
fi
install -Dm644 "$HERE/pacman.conf" "$TARGET/usr/share/bigforlinx/pacman.conf.build"
# Keep the image's NoExtract rules for future updates on the device
sed -n '/^NoExtract/p' "$HERE/pacman.conf" > "$TARGET/etc/pacman.d/bigforlinx-noextract.conf"
grep -q bigforlinx-noextract "$TARGET/etc/pacman.conf" ||
	sed -i '/^\[options\]/a Include = /etc/pacman.d/bigforlinx-noextract.conf' "$TARGET/etc/pacman.conf"

log "overlay"
cp -a --no-preserve=ownership "$TOP/rootfs/overlay/." "$TARGET/"

log "Big ForlinxOS Home launcher"
if arch-chroot "$TARGET" pacman -Q bigforlinx-home >/dev/null 2>&1; then
	echo "  installed by the bigforlinx-home package (updates through pacman)"
else
	# no package in the repository: the tree itself (not updatable by pacman)
	rm -rf "$TARGET/usr/lib/bigforlinx/home"
	install -d "$TARGET/usr/lib/bigforlinx/home"
	cp -a "$TOP/launcher/bigforlinx_home" "$TARGET/usr/lib/bigforlinx/home/"
	find "$TARGET/usr/lib/bigforlinx/home" -name __pycache__ -prune -exec rm -rf {} +
	# app icon: hicolor PNG sizes come with the overlay; the full-size logo here
	install -Dm644 "$TOP/branding/logo.png" "$TARGET/usr/share/pixmaps/bigforlinx.png"
fi
# helpers used at runtime by bigforlinx-boot and bigforlinx-edid-fallback
for t in mkscr.py mkfit.py checkfit.py rkresource.py mkedid.py; do
	install -Dm644 "$TOP/tools/$t" "$TARGET/usr/lib/bigforlinx/$t"
done
install -Dm644 "$TOP/board/ok3576-c/boot/boot.cmd" "$TARGET/usr/share/bigforlinx/boot/boot.cmd"
python3 "$TOP/tools/mkscr.py" "$TOP/board/ok3576-c/boot/boot.cmd" "$TARGET/usr/share/bigforlinx/boot/boot.scr"

log "configure"
install -Dm755 "$HERE/configure-rootfs.sh" "$TARGET/root/configure-rootfs.sh"
BF_PROFILES="$PROFILES" BF_DEV=$DEV arch-chroot "$TARGET" /root/configure-rootfs.sh
rm -f "$TARGET/root/configure-rootfs.sh"

if [[ -n $SSH_KEY ]]; then
	log "installing SSH public key for user 'big'"
	install -d -m700 -o 1000 -g 1000 "$TARGET/home/big/.ssh"
	install -m600 -o 1000 -g 1000 "$SSH_KEY" "$TARGET/home/big/.ssh/authorized_keys"
fi

log "manifest"
{
	echo "# Big ForlinxOS build manifest"
	echo "date=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
	echo "profiles=$PROFILES"
	echo "git=$(git -C "$TOP" describe --always --dirty 2>/dev/null || echo unknown)"
	echo "# installed packages"
	arch-chroot "$TARGET" pacman -Q
} > "$TARGET/usr/share/bigforlinx/manifest.txt"
log "done: $TARGET"
