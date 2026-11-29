# Big ForlinxOS - trial boot logic, sourced by the second-stage mainline U-Boot
# (board/ok3576-c/u-boot). Installed as /boot/bigforlinx/boot.scr.
#
# State: one 512-byte sector inside the pre-allocated file
# /boot/bigforlinx/bootstate, whose disk address is in bootstate.env. Only
# that data sector is rewritten here: ext4 metadata never changes.
#   "TRY1" new kernel installed   -> mark TRY2, boot extlinux.conf (new kernel)
#   "TRY2" trial not confirmed    -> mark FAIL, boot fallback.conf (known-good)
#   "FAIL" new kernel failed      -> keep booting fallback.conf
#   anything else                 -> return; the U-Boot boot command continues
# Linux clears the state once a boot is confirmed (bigforlinx-boot confirm).

setenv bf_state_lba
if load mmc 0:8 ${loadaddr} /boot/bigforlinx/bootstate.env; then
	env import -t ${loadaddr} ${filesize}
fi

if test -n "${bf_state_lba}"; then
	mmc dev 0
	mmc read ${loadaddr} ${bf_state_lba} 1

	if itest.l *${loadaddr} == 0x31595254; then
		echo "Big ForlinxOS: trying the new kernel"
		mw.l ${loadaddr} 0x32595254 1
		mmc write ${loadaddr} ${bf_state_lba} 1
		sysboot mmc 0:8 any ${pxefile_addr_r} /boot/extlinux/extlinux.conf
	fi

	if itest.l *${loadaddr} == 0x32595254; then
		echo "Big ForlinxOS: the new kernel did not confirm its boot - using the known-good kernel"
		mw.l ${loadaddr} 0x4c494146 1
		mmc write ${loadaddr} ${bf_state_lba} 1
		sysboot mmc 0:8 any ${pxefile_addr_r} /boot/extlinux/fallback.conf
	fi

	if itest.l *${loadaddr} == 0x4c494146; then
		echo "Big ForlinxOS: booting the known-good kernel (last update failed)"
		sysboot mmc 0:8 any ${pxefile_addr_r} /boot/extlinux/fallback.conf
	fi
fi
