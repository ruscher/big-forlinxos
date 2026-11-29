# Big ForlinxOS - USB rescue stick for the Forlinx OK3576-C (vendor U-Boot 2017.09)
#
# U-Boot distro boot tries usb0 when the eMMC has nothing bootable. This script:
#   1. records what U-Boot sees on the eMMC (diagnostics) on the stick,
#   2. writes back the known-good GPT (gpt-primary.bin / gpt-backup.bin),
#   3. resets the board.
# Nothing else on the eMMC is touched. Sizes are checked before any write.

setenv rs ${devtype} ${devnum}:${distro_bootpart}
echo "=== Big ForlinxOS USB rescue (${rs}) ==="

# ---- 1. diagnostics -------------------------------------------------------
setenv dg_from "${rs}"
setenv dg_mmcdev fail
if mmc dev 0; then setenv dg_mmcdev ok; fi
setenv dg_bootable none
part list mmc 0 -bootable dg_bootable
setenv dg_fs4 none
fstype mmc 0:4 dg_fs4
setenv dg_bootscr no
if test -e mmc 0:4 /boot.scr; then setenv dg_bootscr yes; fi
setenv dg_bootscr_size none
if load mmc 0:4 0x46000000 /boot.scr; then setenv dg_bootscr_size ${filesize}; fi
setenv dg_conf_size none
if load mmc 0:4 0x46000000 /bf/stable.conf; then setenv dg_conf_size ${filesize}; fi
setenv dg_kernel_size none
if load mmc 0:4 0x46000000 /bsp/Image; then setenv dg_kernel_size ${filesize}; fi
setenv dg_done yes
env export -t 0x45000000
fatwrite ${rs} 0x45000000 /bf-env.txt ${filesize}

# ---- 2. restore the GPT -------------------------------------------------
setenv rs_ok no
if load ${rs} 0x44000000 /gpt-primary.bin; then
	if test "${filesize}" = "4400"; then
		if load ${rs} 0x44100000 /gpt-backup.bin; then
			if test "${filesize}" = "4200"; then
				mmc dev 0
				mmc write 0x44000000 0 22
				mmc write 0x44100000 39cffdf 21
				setenv rs_ok yes
			fi
		fi
	fi
fi
env export -t 0x45000000 rs_ok
fatwrite ${rs} 0x45000000 /bf-restored.txt ${filesize}

# ---- 3. reboot into the restored layout ----------------------------------
if test "${rs_ok}" = "yes"; then
	echo "GPT restored - resetting"
	reset
fi
echo "Rescue could not validate the GPT files - nothing was written"
