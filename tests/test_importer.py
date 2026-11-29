# SPDX-License-Identifier: GPL-3.0-or-later
"""bigforlinx-import-games: identification and filing, on synthetic files that
carry the real console signatures (no game data is used or shipped)."""
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

TOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOP / "launcher"))

from bigforlinx_home import importer, library, media


def pvd(system_id: str, root_lba: int = 0, root_size: int = 0) -> bytes:
    """ISO9660 primary volume descriptor (2048 bytes)."""
    d = bytearray(2048)
    d[0:7] = b"\x01CD001\x01"
    d[8:40] = system_id.encode().ljust(32)
    struct.pack_into("<I", d, 158, root_lba)
    struct.pack_into("<I", d, 166, root_size)
    return bytes(d)


def dir_record(name: str, lba: int, size: int) -> bytes:
    n = name.encode()
    rec = bytearray(33 + len(n) + (len(n) + 1) % 2)
    rec[0] = len(rec)
    struct.pack_into("<I", rec, 2, lba)
    struct.pack_into("<I", rec, 10, size)
    rec[32] = len(n)
    rec[33:33 + len(n)] = n
    return bytes(rec)


def cooked_iso(system_id: str, files: dict[str, bytes] | None = None) -> bytes:
    img = bytearray(64 * 2048)
    root = b""
    lba = 21
    for name, content in (files or {}).items():
        root += dir_record(name + ";1", lba, len(content))
        img[lba * 2048:lba * 2048 + len(content)] = content
        lba += 1
    img[20 * 2048:20 * 2048 + len(root)] = root
    img[16 * 2048:17 * 2048] = pvd(system_id, 20, 2048)
    return bytes(img)


def raw_ps1_bin() -> bytes:
    """MODE2/2352 image: sync pattern + PVD at sector 16 (user data at +24)."""
    img = bytearray(20 * 2352)
    img[0:12] = b"\x00" + b"\xff" * 10 + b"\x00"
    img[16 * 2352 + 24:16 * 2352 + 24 + 2048] = pvd("PLAYSTATION")
    return bytes(img)


class ImporterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.src, self.dest = t / "card" / "Games", t / "library"
        s = self.src
        for d in ("Super Nintendo", "misc", "PS1", "multi"):
            (s / d).mkdir(parents=True)
        (s / "Super Nintendo" / "Platformer.sfc").write_bytes(b"\0" * 1024)
        (s / "misc" / "Puzzle.smc").write_bytes(b"\0" * 1024)                 # unique extension
        md = bytearray(0x400); md[0x100:0x104] = b"SEGA"
        (s / "misc" / "Sonic Clone.bin").write_bytes(bytes(md))               # Mega Drive header
        (s / "misc" / "Pitfall Clone.bin").write_bytes(b"\0" * 4096)          # Atari 2600 size
        (s / "PS1" / "Racer (Track 1).bin").write_bytes(raw_ps1_bin())
        (s / "PS1" / "Racer.cue").write_text('FILE "Racer (Track 1).bin" BINARY\n  TRACK 01 MODE2/2352\n')
        (s / "misc" / "Shooter.iso").write_bytes(
            cooked_iso("PLAYSTATION", {"SYSTEM.CNF": b"BOOT2 = cdrom0:\\SLUS_000.00;1\r\n"}))
        (s / "misc" / "Portable.iso").write_bytes(cooked_iso("PSP GAME"))
        gc = bytearray(0x40); struct.pack_into(">I", gc, 0x1C, 0xC2339F3D)
        (s / "misc" / "Cube.iso").write_bytes(bytes(gc))
        pbp = bytearray(0x80); pbp[0:4] = b"\x00PBP"; struct.pack_into("<I", pbp, 0x24, 0x60)
        pbp[0x60:0x68] = b"PSISOIMG"
        (s / "misc" / "Classic.pbp").write_bytes(bytes(pbp))
        with zipfile.ZipFile(s / "misc" / "Pocket.zip", "w") as z:
            z.writestr("Pocket.gba", b"\0" * 64)
        with zipfile.ZipFile(s / "misc" / "fighter.zip", "w") as z:
            for i in range(3):
                z.writestr(f"chip{i}.bin", b"\0" * 64)
        for disc in (1, 2):                                                    # multi-disc m3u
            (s / "multi" / f"Epic (Disc {disc}).bin").write_bytes(raw_ps1_bin())
            (s / "multi" / f"Epic (Disc {disc}).cue").write_text(f'FILE "Epic (Disc {disc}).bin" BINARY\n')
        (s / "multi" / "Epic.m3u").write_text("Epic (Disc 1).cue\nEpic (Disc 2).cue\n")
        (s / "readme.txt").write_text("not a game")

    def tearDown(self):
        self.tmp.cleanup()

    def plan(self):
        items, unknown = importer.plan([self.src], self.dest)
        return {i.source.name: (i.platform, i.how) for i in items}, unknown

    def test_identification(self):
        got, unknown = self.plan()
        expect = {
            "Platformer.sfc": ("snes", "folder"),
            "Puzzle.smc": ("snes", "extension"),
            "Sonic Clone.bin": ("megadrive", "content"),
            "Pitfall Clone.bin": ("atari2600", "content"),
            "Racer.cue": ("psx", "folder"),
            "Shooter.iso": ("ps2", "content"),
            "Portable.iso": ("psp", "content"),
            "Cube.iso": ("gc", "content"),
            "Classic.pbp": ("psx", "content"),
            "Pocket.zip": ("gba", "content"),
            "fighter.zip": ("arcade", "content"),
            "Epic.m3u": ("psx", "content"),
        }
        self.assertEqual(got, expect)
        self.assertEqual([u.name for u in unknown], ["readme.txt"])

    def test_sets_are_not_separate_games(self):
        got, _ = self.plan()
        for name in ("Racer (Track 1).bin", "Epic (Disc 1).cue", "Epic (Disc 2).bin"):
            self.assertNotIn(name, got)

    def test_link_mode_files_and_library(self):
        items, _ = importer.plan([self.src], self.dest)
        stats = importer.apply(items, "link")
        self.assertEqual(stats["error"], 0)
        epic = self.dest / "psx" / "Epic"
        self.assertEqual(sorted(p.name for p in epic.iterdir()),
                         ["Epic (Disc 1).bin", "Epic (Disc 1).cue", "Epic (Disc 2).bin",
                          "Epic (Disc 2).cue", "Epic.m3u"])
        self.assertTrue((self.dest / "snes" / "Platformer.sfc").is_symlink())
        # the source is untouched
        self.assertTrue((self.src / "Super Nintendo" / "Platformer.sfc").is_file())
        lib = library.Library(base=self.dest, state_file=Path(self.tmp.name) / "state.json")
        titles = {(g.platform, g.title) for g in [*lib.games.values()]} if lib.scan() else set()
        self.assertIn(("psx", "Epic"), titles)              # m3u hides its cue files
        self.assertNotIn(("psx", "Epic (Disc 1)"), titles)
        self.assertIn(("megadrive", "Sonic Clone"), titles)
        self.assertIn(("gba", "Pocket"), titles)              # zipped cartridge is listed
        self.assertIn(("arcade", "fighter"), titles)
        # running it again changes nothing
        again = importer.apply(importer.plan([self.src], self.dest)[0], "link")
        self.assertEqual(again["done"], 0)

    def test_copy_never_overwrites(self):
        (self.dest / "snes").mkdir(parents=True)
        (self.dest / "snes" / "Platformer.sfc").write_bytes(b"mine")
        items, _ = importer.plan([self.src], self.dest)
        importer.apply(items, "copy")
        self.assertEqual((self.dest / "snes" / "Platformer.sfc").read_bytes(), b"mine")


class WholeDriveTests(unittest.TestCase):
    """Searching a whole drive (no Games/ folder): signatures only."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "drive"
        (self.root / "Documents").mkdir(parents=True)
        (self.root / "$RECYCLE.BIN").mkdir()
        (self.root / "System Volume Information").mkdir()
        (self.root / "Documents" / "firmware.bin").write_bytes(b"\0" * 4096)      # not an Atari game
        with zipfile.ZipFile(self.root / "Documents" / "photos.zip", "w") as z:
            z.writestr("beach.jpg", b"x"); z.writestr("notes.pdf", b"x")
        with zipfile.ZipFile(self.root / "robocop.zip", "w") as z:                   # MAME-style set
            for n in ("ep05-4.11c", "ep01-4.11b", "ep00-3.10b", "ep20.9e", "readme.txt"):
                z.writestr(n, b"\0" * 64)
        (self.root / "$RECYCLE.BIN" / "old.sfc").write_bytes(b"\0" * 512)
        (self.root / "System Volume Information" / "x.gba").write_bytes(b"\0" * 512)

    def tearDown(self):
        self.tmp.cleanup()

    def test_search_roots(self):
        self.assertEqual(media.search_roots(str(self.root)), ([str(self.root)], True))
        (self.root / "ROMs").mkdir()
        self.assertEqual(media.search_roots(str(self.root)), ([str(self.root / "ROMs")], False))

    def test_strict_whole_drive(self):
        items, unknown = importer.plan([self.root], Path(self.tmp.name) / "lib", strict=True)
        got = {i.source.name: i.platform for i in items}
        self.assertEqual(got, {"robocop.zip": "arcade"})                      # system folders skipped
        self.assertEqual(sorted(u.name for u in unknown), ["firmware.bin", "photos.zip"])
        # the same small .bin is an Atari cart when the user organised it as games
        loose, _ = importer.plan([self.root / "Documents"], Path(self.tmp.name) / "lib")
        self.assertIn(("firmware.bin", "atari2600"), {(i.source.name, i.platform) for i in loose})

    def test_rom_set_heuristic(self):
        self.assertTrue(importer.looks_like_rom_set([".11c", "", ".bin", ".txt"]))
        self.assertFalse(importer.looks_like_rom_set([".jpg", ".pdf"]))
        self.assertFalse(importer.looks_like_rom_set([".txt"]))

    def test_summary(self):
        rep = {"games": [{"platform": "arcade"}, {"platform": "arcade"}, {"platform": "snes"}], "unknown": ["a"]}
        s = media.summarize(rep)
        self.assertEqual(s["total"], 3)
        self.assertEqual(s["unknown"], 1)
        self.assertEqual(s["platforms"][0]["count"], 2)
        self.assertEqual(media.human_size(15_728_640_000), "16 GB")


if __name__ == "__main__":
    unittest.main()
