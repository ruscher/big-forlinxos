# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for the launcher back end (no GUI needed)."""
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

TOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOP / "launcher"))
sys.path.insert(0, str(TOP / "tools"))

import mkscr
from bigforlinx_home import firstrun, library, remote, systems


class PlatformTests(unittest.TestCase):
    def test_ids_unique_and_folders_unique(self):
        ids = [p.id for p in systems.PLATFORMS]
        self.assertEqual(len(ids), len(set(ids)))
        folders = [f for p in systems.PLATFORMS for f in p.folders]
        self.assertEqual(len(folders), len(set(folders)), "a folder maps to two platforms")

    def test_every_platform_has_emulator_and_extension(self):
        for p in systems.PLATFORMS:
            self.assertTrue(p.emulators, p.id)
            self.assertTrue(all(e.startswith(".") for e in p.extensions), p.id)

    def test_platform_for_uses_folder_first(self):
        self.assertEqual(systems.platform_for(Path("/x/Jogos/snes/a.sfc")).id, "snes")
        # .bin is ambiguous without a folder
        self.assertIsNone(systems.platform_for(Path("/x/a.bin")))
        self.assertEqual(systems.platform_for(Path("/x/Jogos/megadrive/a.bin")).id, "megadrive")

    def test_standalone_command_substitutes_rom(self):
        psp = systems.BY_ID["psp"].emulators[0]
        self.assertEqual(psp.build_command(Path("/g/a.iso"))[-1], "/g/a.iso")


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.games = self.tmp / "Jogos"
        library.ensure_layout(self.games)
        (self.games / "snes" / "Game One (USA) [!].sfc").write_bytes(b"x" * 10)
        (self.games / "snes" / "copy.sfc").write_bytes(b"x" * 10)
        (self.games / "snes" / "notes.txt").write_text("ignored")
        (self.games / "psx" / "Disc").mkdir()
        (self.games / "psx" / "Disc" / "game.m3u").write_text("a.cue\n")
        (self.games / "psx" / "Disc" / "a.cue").write_text("")
        self.state = self.tmp / "state.json"

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_scan_titles_and_m3u_hides_discs(self):
        lib = library.Library(self.games, self.state)
        self.assertEqual(lib.scan(), 3)
        titles = sorted(g.title for g in lib.games.values())
        self.assertIn("Game One", titles)
        self.assertNotIn("a", titles)            # .cue hidden by the .m3u

    def test_state_persists_and_session_recorded(self):
        lib = library.Library(self.games, self.state)
        lib.scan()
        path = next(p for p in lib.games if p.endswith("Game One (USA) [!].sfc"))
        self.assertTrue(lib.toggle_favorite(path))
        lib.record_session(path, started=100.0, ended=160.0)
        lib2 = library.Library(self.games, self.state)
        g = lib2.games[path]
        self.assertTrue(g.favorite)
        self.assertEqual(g.play_count, 1)
        self.assertAlmostEqual(g.play_seconds, 60.0)
        self.assertEqual(lib2.recent()[0].path, path)

    def test_duplicates(self):
        lib = library.Library(self.games, self.state)
        lib.scan()
        groups = lib.duplicates()
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]), 2)

    def test_bios_check(self):
        res = {b.file: b.state for b in library.check_bios(self.games)}
        self.assertEqual(res["gba_bios.bin"], "missing")
        (self.games / "bios" / "gba_bios.bin").write_bytes(b"not a bios")
        res = {b.file: b.state for b in library.check_bios(self.games)}
        self.assertEqual(res["gba_bios.bin"], "mismatch")

    def test_corrupt_state_is_ignored(self):
        self.state.write_text("{not json")
        lib = library.Library(self.games, self.state)
        self.assertEqual(lib.games, {})


class MoonlightConfTests(unittest.TestCase):
    def test_paired_hosts(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            conf = tmp / "Moonlight.conf"
            conf.write_text(
                "[hosts]\n1\\hostname=GAMING-PC\n1\\localaddress=192.168.0.10\n"
                "1\\srvcert=@ByteArray(abc)\n2\\hostname=LAPTOP\n2\\manualaddress=10.0.0.5\n"
                "size=2\n")
            old = remote.CONF_CANDIDATES
            remote.CONF_CANDIDATES = (conf,)
            try:
                hosts = remote.paired_hosts()
            finally:
                remote.CONF_CANDIDATES = old
            self.assertEqual([h["name"] for h in hosts], ["GAMING-PC", "LAPTOP"])
            self.assertTrue(hosts[0]["paired"])
            self.assertFalse(hosts[1]["paired"])
            self.assertEqual(hosts[1]["address"], "10.0.0.5")
        finally:
            shutil.rmtree(tmp)


class MkscrTests(unittest.TestCase):
    def test_header_crc_and_payload(self):
        img = mkscr.build(b"echo hi\n", timestamp=0)
        hdr = bytearray(img[:64])
        magic, hcrc = struct.unpack(">II", hdr[:8])
        self.assertEqual(magic, 0x27051956)
        hdr[4:8] = b"\0\0\0\0"
        self.assertEqual(zlib.crc32(bytes(hdr)) & 0xFFFFFFFF, hcrc)
        size, dcrc = struct.unpack(">I", img[12:16])[0], struct.unpack(">I", img[24:28])[0]
        payload = img[64:]
        self.assertEqual(len(payload), size)
        self.assertEqual(zlib.crc32(payload) & 0xFFFFFFFF, dcrc)
        self.assertEqual(payload[8:], b"echo hi\n")

    def test_reproducible(self):
        self.assertEqual(mkscr.build(b"x", timestamp=1), mkscr.build(b"x", timestamp=1))


class BootScriptTests(unittest.TestCase):
    def test_rescue_lbas_match_backup_gpt(self):
        cmd = (TOP / "recovery/usb-rescue/rescue.cmd").read_text()
        self.assertIn("mmc write 0x44100000 39cffdf 21", cmd)
        self.assertIn("mmc dev ${emmc}", cmd)
        self.assertNotIn("mmc dev 0\n", cmd)
        self.assertEqual(0x39cffdf + 0x21 - 1, 60620800 - 1)
        self.assertIn('test "${filesize}" = "4400"', cmd)
        self.assertEqual(0x4400, 34 * 512)
        self.assertEqual(0x4200, 33 * 512)

    def test_boot_cmd_is_ascii(self):
        for p in ("board/ok3576-c/boot/boot.cmd", "recovery/usb-rescue/rescue.cmd"):
            (TOP / p).read_bytes().decode("ascii")


class FirstRunValidationTests(unittest.TestCase):
    """UI-side checks; firstboot-helper repeats them as the security boundary."""

    def test_password_rules(self):
        ok = firstrun.password_problem
        self.assertEqual(ok("abcdefgh", "abcdefgh"), "")
        self.assertEqual(ok("pässwörd çom espaço", "pässwörd çom espaço"), "")
        self.assertNotEqual(ok("abcdefg", "abcdefg"), "")             # too short
        self.assertNotEqual(ok("a" * 129, "a" * 129), "")             # too long
        self.assertNotEqual(ok("abcdefgh", "abcdefgX"), "")           # mismatch
        for bad in ("abc\ndefgh", "abcd\x00efgh", "abcdefg\x7f"):     # chpasswd format/control
            self.assertNotEqual(ok(bad, bad), "", repr(bad))

    def test_hostname_rules(self):
        ok = firstrun.hostname_problem
        for good in ("bigforlinx", "sala-tv", "a", "x" * 63, "ok3576c-01"):
            self.assertEqual(ok(good), "", good)
        for bad in ("", "-tv", "tv-", "Sala", "sala tv", "sala_tv", "x" * 64, "tv.local", "ação"):
            self.assertNotEqual(ok(bad), "", bad)


class TranslationRuntimeTests(unittest.TestCase):
    """Python messages must reach the screen translated (their tr() context
    must match the one pyside6-lupdate stored in the catalogue)."""

    def test_python_messages_translate(self):
        from bigforlinx_home import firstrun, mamedb
        from bigforlinx_home import media as media_mod
        from PySide6.QtCore import QCoreApplication, QTranslator
        app = QCoreApplication.instance() or QCoreApplication([])
        tr = QTranslator()
        self.assertTrue(tr.load("bigforlinx_home_pt_BR", str(TOP / "launcher/bigforlinx_home/i18n")))
        app.installTranslator(tr)
        try:
            self.assertEqual(firstrun.password_problem("abcdefgh", "x"), "As senhas não conferem.")
            self.assertTrue(mamedb.reason_text("mechanical").startswith("pinball ou máquina mecânica"))
            self.assertEqual(media_mod.tr("The search failed."), "A busca falhou.")
        finally:
            app.removeTranslator(tr)




class CoreOptionTests(unittest.TestCase):
    def test_defaults_added_never_overwritten(self):
        import tempfile
        from pathlib import Path

        from bigforlinx_home import systems
        with tempfile.TemporaryDirectory() as t:
            cfg = Path(t)
            systems.seed_core_options("melonds_libretro.so", cfg)
            opt = cfg / "config" / "melonDS" / "melonDS.opt"
            self.assertEqual(opt.read_text(), 'melonds_touch_mode = "Joystick"\n')
            opt.write_text('melonds_touch_mode = "Mouse"\nmelonds_screen_gap = "0"')   # the user's choice
            systems.seed_core_options("melonds_libretro.so", cfg)
            self.assertEqual(opt.read_text(), 'melonds_touch_mode = "Mouse"\nmelonds_screen_gap = "0"')
            systems.seed_core_options("mgba_libretro.so", cfg)                       # nothing to set
            self.assertFalse((cfg / "config" / "mGBA").exists())


class MediaScanTests(unittest.TestCase):
    def test_walk_is_bounded_and_skips_hidden(self):
        from bigforlinx_home import app
        with tempfile.TemporaryDirectory() as t:
            top = Path(t)
            (top / "a" / "b").mkdir(parents=True)
            (top / ".hidden").mkdir()
            for i in range(30):
                (top / "a" / "b" / f"clip{i}.mkv").write_bytes(b"")
            (top / ".hidden" / "secret.mkv").write_bytes(b"")
            (top / "top.mkv").write_bytes(b"")
            names = {p.name for p in app._walk_files(top, True, [1000])}
            self.assertEqual(len(names), 31)
            self.assertNotIn("secret.mkv", names)
            self.assertEqual({p.name for p in app._walk_files(top, False, [1000])}, {"top.mkv"})
            self.assertEqual(len(list(app._walk_files(top, True, [10]))), 10)    # budget


class PointerTests(unittest.TestCase):
    def test_emulators_get_no_pointer_the_browser_does(self):
        """A mouse moved once left RetroArch's pointer in the middle of the game."""
        from unittest import mock

        from bigforlinx_home import app
        overlay = Path(__file__).resolve().parents[1] / "rootfs/overlay"
        with mock.patch.dict("os.environ", {"XCURSOR_THEME": app.HIDDEN_CURSORS}), \
             mock.patch.object(app, "HIDDEN_CURSOR_PATH", overlay / "usr/share/bigforlinx/cursors-hidden"):
            emulator, browser = app._game_env(pointer=False), app._game_env()
        self.assertEqual(browser["XCURSOR_THEME"], "default")
        self.assertNotIn("XCURSOR_PATH", browser)
        self.assertNotIn("XCURSOR_THEME", emulator)          # stays bigforlinx-hidden (SDL)
        path = Path(emulator["XCURSOR_PATH"])
        hidden = (overlay / "usr/share/icons/bigforlinx-hidden").resolve()
        for theme in ("default", "Adwaita", "bigforlinx-hidden"):   # RetroArch loads "default"
            self.assertEqual((path / theme).resolve(), hidden)
        self.assertTrue((path / "default/cursors/left_ptr").is_file())


class CoverArtTests(unittest.TestCase):
    def test_sidecar_and_covers_folder(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            rom = d / "Racer (USA).sfc"; rom.write_bytes(b"")
            self.assertEqual(library.cover_art(rom), "")                  # nothing: generated cover
            (d / "covers").mkdir()
            (d / "covers" / "Racer (USA).jpg").write_bytes(b"x")
            self.assertEqual(library.cover_art(rom), (d / "covers" / "Racer (USA).jpg").resolve().as_uri())
            (d / "Racer (USA).png").write_bytes(b"x")                     # beside the game wins
            self.assertEqual(library.cover_art(rom), (d / "Racer (USA).png").resolve().as_uri())
            saga = d / "Saga"; saga.mkdir()                                # multi-disc folder
            (saga / "Saga.m3u").write_text("")
            (saga / "Saga.webp").write_bytes(b"x")
            self.assertEqual(library.cover_art(saga / "Saga.m3u"), (saga / "Saga.webp").resolve().as_uri())


if __name__ == "__main__":
    unittest.main()
