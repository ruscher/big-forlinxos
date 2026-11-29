#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Big ForlinxOS - restore the original GPT of the OK3576-C from MaskROM mode.
#
# Why: the Forlinx U-Boot reads its anti-clone EEPROM through the *kernel*
# device tree, which it loads from the 'boot'/'recovery' partitions. With
# those renamed it cannot read the EEPROM and stops at
# "WARRNING: Please contact Forlinx !!" before any SD/USB boot. Writing back
# the original GPT (67 sectors) restores the factory boot.
#
# Board: debug USB-C to this PC (Ctrl+B is sent through it to enter MaskROM)
#        and the "Type-C" OTG port to this PC.
# usage: sudo recovery/maskrom-restore-gpt.sh
set -Eeuo pipefail

TOP=$(cd "$(dirname "$0")/.." && pwd)
RKBIN=${RKBIN:-/tmp/claude-1000/-home-ruscher-Documentos-Git-big-forlinxos/0a8de737-7904-4975-827b-b34f027d42e8/scratchpad/rkbin-dl/rkbin}
GPT1=$TOP/backup/gpt-primary.bin
GPT2=$TOP/backup/gpt-backup.bin
SHA1=cdceb839392762c0177411f4080ac0f84721ce508325fc6c045f5cf00cdef09a
SHA2=9d45caebfc3c8ba2a9421cdc280b1bfcd2d4d634ab3f73a601cdf31e8122e259
BACKUP_LBA=60620767

die() { echo "ERRO: $*" >&2; exit 1; }
step() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }

[[ $EUID -eq 0 ]] || die "rode com sudo"
command -v rkdeveloptool >/dev/null || die "instale o rkdeveloptool (AUR: rkdeveloptool-git)"
echo "$SHA1  $GPT1" | sha256sum -c --quiet - || die "gpt-primary.bin não confere"
echo "$SHA2  $GPT2" | sha256sum -c --quiet - || die "gpt-backup.bin não confere"

step "Montando o loader do RK3576 (rkbin oficial da Rockchip)"
loader=$(ls "$RKBIN"/rk3576_loader_*.bin 2>/dev/null | head -1 || true)
if [[ -z $loader ]]; then
	(cd "$RKBIN" && ./tools/boot_merger RKBOOT/RK3576MINIALL.ini)
	loader=$(ls "$RKBIN"/rk3576_loader_*.bin | head -1)
fi
echo "loader: $loader"

step "Procurando a placa em MaskROM"
for i in $(seq 1 30); do
	rkdeveloptool ld 2>/dev/null | grep -qi maskrom && break
	sleep 1
done
rkdeveloptool ld | grep -qi maskrom || die "placa não está em MaskROM (veja as instruções do Claude)"

step "Carregando o loader na RAM da placa (nada é gravado)"
rkdeveloptool db "$loader"
sleep 2
rkdeveloptool cs 1 2>/dev/null || true      # storage: eMMC (versões novas)

step "Tabela atual (deve mostrar bsp_boot e bfboot)"
rkdeveloptool ppt | tee /tmp/bfgpt-before.txt
grep -q bsp_boot /tmp/bfgpt-before.txt || die "a tabela não é a esperada: nada foi gravado"

step "Gravando a tabela original (67 setores)"
rkdeveloptool wl 0 "$GPT1"
rkdeveloptool wl $BACKUP_LBA "$GPT2"

step "Conferindo"
rkdeveloptool rl 0 34 /tmp/bfgpt-check.bin
cmp /tmp/bfgpt-check.bin "$GPT1" || die "a releitura não confere"
rkdeveloptool ppt | tee /tmp/bfgpt-after.txt
grep -qw boot /tmp/bfgpt-after.txt || die "a partição boot não apareceu"
echo "Tabela original restaurada."

step "Reiniciando a placa"
rkdeveloptool rd
echo "Pronto: o sistema original deve iniciar em ~30 s."
