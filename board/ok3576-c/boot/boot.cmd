# Big ForlinxOS - U-Boot boot selector (Forlinx OK3576-C, vendor U-Boot 2017.09)
#
# Loaded by distro boot from the BFBOOT FAT partition. Implements a one-shot
# "trial" boot with automatic fallback:
#   /bftry     present  -> next boot tries /bf/trial.conf once
#   /bftrying  present  -> the trial did not confirm success: boot stable
# Linux removes both files after a confirmed good boot (bigforlinx-boot).
# Normal boots never write to the disk.

setenv bfdev ${devnum}:${distro_bootpart}
echo "== Big ForlinxOS boot selector (mmc ${bfdev}) =="

if test -e mmc ${bfdev} /bftrying; then
	echo "Trial boot was not confirmed: falling back to stable entry"
else
	if test -e mmc ${bfdev} /bftry; then
		mw.b ${scriptaddr} 0x31 1
		fatwrite mmc ${bfdev} ${scriptaddr} /bftrying 1
		if test -e mmc ${bfdev} /bftrying; then
			echo "Trial boot: /bf/trial.conf"
			sysboot mmc ${bfdev} any ${pxefile_addr_r} /bf/trial.conf
			echo "Trial entry failed to load"
		else
			echo "Could not record trial marker: refusing trial boot"
		fi
	fi
fi

echo "Stable boot: /bf/stable.conf"
sysboot mmc ${bfdev} any ${pxefile_addr_r} /bf/stable.conf
echo "Stable entry failed: trying rescue entry"
sysboot mmc ${bfdev} any ${pxefile_addr_r} /bf/rescue.conf
