#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Build the Big ForlinxOS second-stage U-Boot (run on aarch64, e.g. the board).
#   build.sh /path/to/u-boot-v2026.10  ->  <tree>/u-boot.bin
set -Eeuo pipefail
EXTRA=()
HERE=$(cd "$(dirname "$0")" && pwd)
U=$1
cd "$U"
# LINUX_KERNEL_IMAGE_HEADER is a hidden symbol upstream: make it selectable
sed -i '/^config LINUX_KERNEL_IMAGE_HEADER$/,/^\tbool$/ s/^\tbool$/\tbool "Linux kernel image header"/' arch/arm/Kconfig
sed -i '/^config LNX_KRNL_IMG_TEXT_OFFSET_BASE$/,/^\thex$/ s/^\thex$/\thex "Text offset base"/' arch/arm/Kconfig
# the vendor U-Boot console runs at 115200
sed -i 's/stdout-path = "serial0:1500000n8"/stdout-path = "serial0:115200n8"/' arch/arm/dts/rk3576-generic.dts
# binutils 2.46 no longer implies "lsl #12" for large add immediates
sed -i 's|add\tx0, x0, #CONFIG_SYS_INIT_SP_BSS_OFFSET$|add\tx0, x0, #(CONFIG_SYS_INIT_SP_BSS_OFFSET >> 12), lsl #12|' arch/arm/lib/crt0_64.S
grep -q 'CONFIG_SYS_INIT_SP_BSS_OFFSET >> 12' arch/arm/lib/crt0_64.S || { echo "crt0 patch failed" >&2; exit 1; }
make generic-rk3576_defconfig
scripts/kconfig/merge_config.sh -m .config "$HERE/chainload.config"
make olddefconfig
for o in LINUX_KERNEL_IMAGE_HEADER POSITION_INDEPENDENT OF_EMBED INIT_SP_RELATIVE; do
	grep -q "^CONFIG_$o=y" .config || { echo "build.sh: CONFIG_$o not set" >&2; exit 1; }
done
# U-Boot host tools still use the OpenSSL ENGINE API removed in OpenSSL 4:
# build them against Arch's openssl-3 compatibility package.
if [[ -f /usr/lib/openssl-3/pkgconfig/libcrypto.pc ]]; then
	export PKG_CONFIG_PATH=/usr/lib/openssl-3/pkgconfig
	EXTRA=(HOSTCFLAGS="-I/usr/include/openssl-3" HOSTLDFLAGS="-L/usr/lib/openssl-3 -Wl,-rpath,/usr/lib/openssl-3")
fi
make -j"$(nproc)" "${EXTRA[@]}" u-boot.bin
# arm64 Image magic "ARM\x64" at offset 0x38
[[ $(dd if=u-boot.bin bs=1 skip=56 count=4 2>/dev/null) == $'ARM\x64' ]] || { echo "no Image header" >&2; exit 1; }
ls -la u-boot.bin
