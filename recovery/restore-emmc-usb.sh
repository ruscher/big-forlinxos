#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Big ForlinxOS - restore the factory eMMC image of the Forlinx OK3576-C over
# USB (Rockchip Loader/Rockusb mode). Plan B when the USB rescue stick cannot
# run.
#
# Prepare the board:
#   1. power off; connect the board's USB-C (OTG) port to this PC;
#   2. hold the RECOVERY key, power on, release after ~3 s.
#
# usage: sudo recovery/restore-emmc-usb.sh [backup/emmc-full.img.zst]
set -Eeuo pipefail

TOP=$(cd "$(dirname "$0")/.." && pwd)
IMG_ZST=${1:-$TOP/backup/emmc-full.img.zst}
EXPECTED=d48ffde31a756bf608ce882ec59aa17d63a3183d823d0a43483c8b54dbcecfb6
SIZE=31037849600

die() { echo "ERRO: $*" >&2; exit 1; }
[[ $EUID -eq 0 ]] || die "rode com sudo"
command -v rkdeveloptool >/dev/null ||
	die "instale o rkdeveloptool (Manjaro/Arch: 'pamac build rkdeveloptool' ou 'yay -S rkdeveloptool')"
[[ -f $IMG_ZST ]] || die "imagem não encontrada: $IMG_ZST"

echo "==> Procurando a placa em modo Loader/MaskROM..."
list=$(rkdeveloptool ld 2>&1 || true)
echo "$list"
grep -qiE "Loader|Maskrom" <<<"$list" || die "placa não encontrada: confira o cabo USB-C e o botão RECOVERY"
grep -qi Maskrom <<<"$list" &&
	die "placa em MaskROM: é preciso o loader do RK3576 ('rkdeveloptool db rk3576_spl_loader_*.bin'); use o modo Loader (botão RECOVERY)"

tmp=$(mktemp -d /var/tmp/bigforlinx-restore.XXXXXX)
trap 'rm -rf "$tmp"' EXIT
echo "==> Descomprimindo e verificando a imagem (31 GB, alguns minutos)..."
zstd -dc "$IMG_ZST" > "$tmp/emmc.img"
[[ $(stat -c %s "$tmp/emmc.img") -eq $SIZE ]] || die "tamanho inesperado da imagem"
echo "$EXPECTED  $tmp/emmc.img" | sha256sum -c - || die "SHA-256 não confere: imagem corrompida, nada foi gravado"

echo "==> Gravando a eMMC (não desligue a placa)..."
rkdeveloptool wl 0 "$tmp/emmc.img"
echo "==> Reiniciando a placa"
rkdeveloptool rd
echo "Pronto: a placa deve iniciar o sistema original em ~30 s."
