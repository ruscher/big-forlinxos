#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Big ForlinxOS - configuration executed inside the new rootfs (arch-chroot).
set -Eeuo pipefail
# Never inherit a restrictive umask (the factory shell uses 077)
umask 022
log() { printf '\033[1;35m  ->\033[0m %s\n' "$*"; }
has() { pacman -Qq "$1" >/dev/null 2>&1; }

log "package signing keys"
# pacstrap -K only populates keyrings that are installed: make sure the
# Arch Linux ARM build keys are trusted, or every update would fail.
pacman-key --populate archlinuxarm >/dev/null

log "locale, time zone, keyboard"
sed -i 's/^#\(en_US.UTF-8\)/\1/; s/^#\(pt_BR.UTF-8\)/\1/' /etc/locale.gen
locale-gen >/dev/null
echo 'LANG=pt_BR.UTF-8' > /etc/locale.conf
ln -sf /usr/share/zoneinfo/America/Sao_Paulo /etc/localtime
echo 'KEYMAP=br-abnt2' > /etc/vconsole.conf
echo bigforlinx > /etc/hostname

log "users"
# The stock Arch Linux ARM 'alarm' user is not used; 'big' is the device user.
id alarm >/dev/null 2>&1 && userdel -r alarm 2>/dev/null || true
for g in input video render audio uucp lp gamemode; do getent group $g >/dev/null || groupadd -r $g; done
if ! id big >/dev/null 2>&1; then
	useradd -m -u 1000 -U -G wheel,input,video,render,audio,uucp,lp,gamemode -s /bin/bash -c "Big ForlinxOS" big
fi
# No usable passwords: root is locked, 'big' gets one in the first-run wizard
# (or Settings > Security). SSH accepts keys only.
passwd -l root >/dev/null
usermod -p '*' big   # no usable password until the first-run wizard sets one

log "sudo / polkit"
install -d -m750 /etc/sudoers.d
echo '%wheel ALL=(ALL:ALL) ALL' > /etc/sudoers.d/10-wheel
chmod 750 /etc/sudoers.d
chown root:root /etc/sudoers.d/* /usr/lib/bigforlinx/firstboot-helper
chmod 440 /etc/sudoers.d/*
chmod 755 /usr/lib/bigforlinx/firstboot-helper
visudo -c >/dev/null || { echo "configure-rootfs: sudoers syntax error" >&2; exit 1; }
# First-run wizard: the launcher asks for a password and a device name while
# this root-owned flag exists (see /usr/lib/bigforlinx/firstboot-helper)
install -d -m755 /var/lib/bigforlinx
: > /var/lib/bigforlinx/firstboot
if [[ ${BF_DEV:-0} == 1 ]]; then
	echo 'big ALL=(ALL:ALL) NOPASSWD: ALL' > /etc/sudoers.d/90-bigforlinx-dev
	chmod 440 /etc/sudoers.d/90-bigforlinx-dev
fi

log "initramfs"
# Only the default image: /boot is small and the fallback image is ~3x larger.
if [[ -f /etc/mkinitcpio.d/linux-aarch64.preset ]]; then
	sed -i "s/^PRESETS=.*/PRESETS=('default')/" /etc/mkinitcpio.d/linux-aarch64.preset
	rm -f /boot/initramfs-linux-fallback.img
	mkinitcpio -P >/dev/null
fi

log "pacman repositories"
# Arch Linux ARM enables [aur] (prebuilt AUR packages) by default. Big ForlinxOS
# uses only the official repositories plus its own packages: less surface,
# and pacman stops warning about a database that is never synced.
sed -i '/^\[aur\]$/,/^$/ s/^/#/' /etc/pacman.conf

log "services"
systemctl enable NetworkManager sshd nftables systemd-timesyncd avahi-daemon \
	bigforlinx-vendor-macs bigforlinx-boot-confirm.timer bigforlinx-modules-fallback \
	bigforlinx-edid-fallback bluetooth paccache.timer bigforlinx-rtc-sync.timer bigforlinx-rtc-sync.path >/dev/null
systemctl enable systemd-oomd.service >/dev/null 2>&1 || true
systemctl disable systemd-networkd systemd-resolved >/dev/null 2>&1 || true
systemctl mask systemd-networkd-wait-online.service >/dev/null 2>&1 || true
if has greetd; then systemctl enable greetd >/dev/null; fi
systemctl set-default multi-user.target >/dev/null
if has greetd; then systemctl set-default graphical.target >/dev/null; fi

log "boot (second-stage U-Boot trial logic and entries)"
if [[ -f /boot/Image ]]; then
	bigforlinx-boot install-script
	bigforlinx-boot extlinux
fi

log "journal / misc"
install -d /var/log/journal
systemd-tmpfiles --create --prefix /var/log/journal >/dev/null 2>&1 || true
chown -R big:big /home/big
