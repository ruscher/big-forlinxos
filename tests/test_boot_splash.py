# SPDX-License-Identifier: GPL-3.0-or-later
"""Boot splash: the Plymouth theme is complete and selected, the kernel
command line asks for it, and the launcher continues the same picture while
it loads (no black screen between Plymouth and the launcher)."""
import os
import re
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOP / "launcher"))
from bigforlinx_home import splash
from PySide6.QtGui import QGuiApplication

APP = QGuiApplication.instance() or QGuiApplication([])
THEME = TOP / "rootfs/overlay/usr/share/plymouth/themes/bigforlinx"


class PlymouthTheme(unittest.TestCase):
    def test_files_and_selection(self):
        desc = (THEME / "bigforlinx.plymouth").read_text()
        self.assertIn("ModuleName=script", desc)
        self.assertIn("ScriptFile=/usr/share/plymouth/themes/bigforlinx/bigforlinx.script", desc)
        script = (THEME / "bigforlinx.script").read_text()
        for name in set(re.findall(r'"([\w-]+\.png)"', script)):
            self.assertTrue((THEME / name).is_file(), name)
        self.assertEqual(len(list(THEME.glob("spinner-*.png"))), 30)
        conf = (TOP / "rootfs/overlay/etc/plymouth/plymouthd.conf").read_text()
        self.assertIn("Theme=bigforlinx", conf)
        quit_ = (TOP / "rootfs/overlay/usr/lib/systemd/system/plymouth-quit.service.d/bigforlinx.conf").read_text()
        self.assertIn("plymouth quit --retain-splash", quit_)

    def test_kernel_command_line(self):
        conf = (TOP / "rootfs/overlay/etc/bigforlinx/boot.conf").read_text()
        cmdline = re.search(r'^CMDLINE="([^"]*)"', conf, re.MULTILINE).group(1).split()
        for arg in ("quiet", "splash", "logo.nologo", "plymouth.ignore-serial-consoles",
                    "drm.edid_firmware=HDMI-A-1:edid/bigforlinx-fallback.bin"):
            self.assertIn(arg, cmdline)
        fallback = (TOP / "rootfs/overlay/usr/lib/bigforlinx/edid-fallback").read_text()
        self.assertIn("/usr/lib/firmware/edid/bigforlinx-fallback.bin", fallback)

    def test_display_driver_loaded_early(self):
        conf = (TOP / "packages/bigforlinx-ok3576c-dkms/bigforlinx-ok3576c.conf").read_text().split()
        self.assertIn("rockchipdrm", conf)


class LauncherSplash(unittest.TestCase):
    def test_without_the_theme_nothing_shows(self):
        b = splash.BootSplash(Path("/nonexistent"))
        self.assertIsNone(b.view)
        b.close_after_first_frame(None)            # harmless

    def test_shows_the_theme_and_closes(self):
        b = splash.BootSplash(THEME, wait_ms=200)
        self.assertIsNotNone(b.view)
        self.assertTrue(b.view.isVisible())
        b.close_after_first_frame(None)            # no main window: closes at once
        self.assertIsNone(b.view)


if __name__ == "__main__":
    unittest.main()
