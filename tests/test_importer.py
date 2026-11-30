# SPDX-License-Identifier: GPL-3.0-or-later
"""bigforlinx-import-games: identification and filing, on synthetic files that
carry the real console signatures (no game data is used or shipped)."""
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

TOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOP / "launcher"))

from bigforlinx_home import importer, library, media, reasons, systems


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
        gc = bytearray(2048); struct.pack_into(">I", gc, 0x1C, 0xC2339F3D)      # whole 2048-byte sectors
        (s / "misc" / "Cube.iso").write_bytes(bytes(gc))
        pbp = bytearray(0x80); pbp[0:4] = b"\x00PBP"; struct.pack_into("<I", pbp, 0x24, 0x60)
        pbp[0x60:0x68] = b"PSISOIMG"
        (s / "misc" / "Classic.pbp").write_bytes(bytes(pbp))
        with zipfile.ZipFile(s / "misc" / "Pocket.zip", "w") as z:
            z.writestr("Pocket.gba", b"\0" * 64)
        def rom_set(path, n=3):                                                # MAME-style ROM chips
            with zipfile.ZipFile(path, "w") as z:
                for i in range(n):
                    z.writestr(f"ep0{i}-4.11c", b"\0" * 64)
        (s / "arcade").mkdir()
        rom_set(s / "arcade" / "robocop.zip")         # playable in MAME
        rom_set(s / "arcade" / "robocopj.zip")        # clone: parent robocop present
        rom_set(s / "misc" / "robocopb.zip")          # clone: its parent is in another folder - still fine
        rom_set(s / "misc" / "wpt_1400.zip")          # Stern pinball: known, not playable
        rom_set(s / "misc" / "neogeo.zip")            # BIOS set: support file
        rom_set(s / "misc" / "fighter.zip")           # not a MAME set: unknown
        good = (s / "arcade" / "robocop.zip").read_bytes()               # truncated copy of a set
        (s / "misc" / "robocop2.zip").write_bytes(good[:40] + b"\0" * 200)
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
            "robocop.zip": ("arcade", "mame"),
            "robocopj.zip": ("arcade", "mame"),
            "robocopb.zip": ("arcade", "mame"),
            "wpt_1400.zip": ("arcade", "unsupported"),
            "neogeo.zip": ("arcade", "mame-support"),
            "robocop2.zip": ("arcade", "unsupported"),
            "Epic.m3u": ("psx", "content"),
        }
        self.assertEqual(got, expect)
        self.assertEqual(sorted(u.name for u in unknown), ["fighter.zip"])   # readme.txt: never a game
        items, _ = importer.plan([self.src], self.dest)
        by = {i.source.name: i for i in items}
        self.assertEqual(by["robocop.zip"].title, "Robocop (World, revision 4)")
        self.assertEqual(by["wpt_1400.zip"].note, "mechanical")
        self.assertEqual(by["robocop2.zip"].note, "corrupt")
        self.assertEqual(by["robocopj.zip"].note, "")                 # parent found among sources

    def test_clone_without_parent_is_flagged(self):
        only = Path(self.tmp.name) / "only"
        only.mkdir()
        (self.src / "arcade" / "robocopj.zip").rename(only / "robocopj.zip")
        items, _ = importer.plan([only], self.dest)
        self.assertEqual(items[0].note, "needs-parent:robocop")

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
        self.assertIn(("arcade", "Robocop (World, revision 4)"), titles)   # MAME title
        self.assertTrue((self.dest / "mame" / "neogeo.zip").is_symlink())   # BIOS next to the games
        self.assertFalse((self.dest / "mame" / "wpt_1400.zip").exists())    # not playable: not filed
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
        # a ROMs/ folder never narrows the search: games in Downloads/ count too
        (self.root / "ROMs").mkdir()
        self.assertEqual(media.search_roots(str(self.root)), ([str(self.root)], True))

    def test_strict_whole_drive(self):
        items, unknown = importer.plan([self.root], Path(self.tmp.name) / "lib", strict=True)
        got = {i.source.name: i.platform for i in items}
        self.assertEqual(got, {"robocop.zip": "arcade"})                      # system folders skipped
        self.assertEqual(sorted(u.name for u in unknown), ["firmware.bin", "photos.zip"])
        # the same small .bin is an Atari cart when the user organised it as games
        loose, _ = importer.plan([self.root / "Documents"], Path(self.tmp.name) / "lib")
        self.assertIn(("firmware.bin", "atari2600"), {(i.source.name, i.platform) for i in loose})

    def test_personal_archive_named_like_an_arcade_set_is_not_a_game(self):
        """pacman.zip full of photos shares a MAME set's name, nothing else."""
        with zipfile.ZipFile(self.root / "Documents" / "pacman.zip", "w") as z:
            z.writestr("party.jpg", b"x"); z.writestr("list.pdf", b"x")
        items, unknown = importer.plan([self.root], Path(self.tmp.name) / "lib", strict=True)
        self.assertNotIn("pacman.zip", {i.source.name for i in items})
        self.assertIn("pacman.zip", {u.name for u in unknown})
        # a broken download with a set's name is still reported as damaged
        (self.root / "puckman.zip").write_bytes(b"PK\x03\x04 interrupted")
        items, _ = importer.plan([self.root], Path(self.tmp.name) / "lib", strict=True)
        self.assertIn(("puckman.zip", "corrupt"), {(i.source.name, i.note) for i in items})

    def test_never_walks_into_another_filesystem(self):
        """A drive mounted inside the volume is not part of what was chosen."""
        other = self.root / "Mounted drive"
        other.mkdir()
        (other / "Game.gba").write_bytes(b"\0" * 512)
        real = importer._same_dev
        with mock.patch.object(importer, "_same_dev", lambda p, dev: p != other and real(p, dev)):
            items, unknown = importer.plan([self.root], Path(self.tmp.name) / "lib", strict=True)
        self.assertNotIn("Game.gba", {i.source.name for i in items} | {u.name for u in unknown})

    def test_dos_folders_count_once_and_program_helpers_not_at_all(self):
        game = self.root / "PRINCE"
        (game / "SOUND").mkdir(parents=True)
        for f in ("PRINCE.EXE", "INSTALL.EXE", "SOUND/SETSOUND.EXE"):
            (game / f).write_bytes(b"MZ" + b"\0" * 200)
        app = self.root / "JCastawy"
        (app / "SB16").mkdir(parents=True)
        (app / "SETUP.EXE").write_bytes(b"MZ" + b"\0" * 58 + b"\x40\0\0\0" + b"PE\0\0" + b"\0" * 100)  # Windows
        (app / "SB16" / "INSTALL.EXE").write_bytes(b"MZ" + b"\0" * 200)                                  # its driver
        items, _ = importer.plan([self.root], Path(self.tmp.name) / "lib", strict=True)
        dos = sorted(str(i.source.relative_to(self.root)) for i in items if i.platform == "dos")
        self.assertEqual(dos, ["PRINCE/PRINCE.EXE"])
        self.assertIn(("JCastawy", "windows"), {(i.title, i.note) for i in items})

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
        self.assertEqual(media.human_size(15_728_640_000, "."), "16 GB")
        self.assertEqual(media.human_size(1_234_000_000, ","), "1,2 GB")


class RemovalAndCopyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.media, self.games = t / "media" / "big", t / "Jogos"
        self.card = self.media / "CARD"
        (self.card / "Games").mkdir(parents=True)
        (self.games / "snes").mkdir(parents=True)
        (self.card / "Games" / "Linked.sfc").write_bytes(b"\1" * 3000)
        (self.games / "snes" / "Copied.sfc").write_bytes(b"\2" * 10)                  # a copied game
        (self.games / "snes" / "Linked.sfc").symlink_to(self.card / "Games" / "Linked.sfc")
        (self.games / "psx" / "Disc").mkdir(parents=True)                              # multi-file game
        (self.card / "Games" / "d.cue").write_text('FILE "d.bin" BINARY\n')
        (self.games / "psx" / "Disc" / "d.cue").symlink_to(self.card / "Games" / "d.cue")
        (self.games / "notes").symlink_to("/etc/hostname")                            # not ours

    def tearDown(self):
        self.tmp.cleanup()

    def test_prune_only_links_into_removed_devices(self):
        self.assertEqual(media.prune_links(self.games, self.media), 0)        # device present: keep
        shutil.rmtree(self.card)                                               # device removed
        self.assertEqual(media.prune_links(self.games, self.media), 2)
        self.assertFalse((self.games / "snes" / "Linked.sfc").is_symlink())
        self.assertTrue((self.games / "snes" / "Copied.sfc").is_file())      # copies never touched
        self.assertFalse((self.games / "psx" / "Disc").exists())               # empty game folder gone
        self.assertTrue((self.games / "psx").is_dir())                         # platform folder kept
        self.assertTrue((self.games / "notes").is_symlink())                   # other links kept

    def test_copy_with_progress_leaves_no_partial_files(self):
        items, _ = importer.plan([self.card / "Games"], Path(self.tmp.name) / "lib")
        lines = []
        real_print = print
        try:
            import builtins
            builtins.print = lambda *a, **k: lines.append(" ".join(map(str, a)))
            stats = importer.apply(items, "copy", show_progress=True)
        finally:
            builtins.print = real_print
        self.assertEqual(stats["error"], 0)
        copied = Path(self.tmp.name) / "lib" / "snes" / "Linked.sfc"
        self.assertTrue(copied.is_file() and not copied.is_symlink())
        self.assertEqual(lines[-1], "PROGRESS 3000 3000")      # d.cue lists no existing file: not a game
        self.assertEqual(list(copied.parent.glob(".*.part")), [])

    def test_history_survives_removal(self):
        lib = library.Library(base=self.games, state_file=Path(self.tmp.name) / "s.json")
        lib.scan()
        key = str(self.games / "snes" / "Linked.sfc")
        lib.games[key].favorite, lib.games[key].play_count = True, 3
        lib.save()
        shutil.move(str(self.card), str(self.card) + ".away")                  # unplugged
        lib.scan()
        self.assertNotIn(key, lib.games)
        shutil.move(str(self.card) + ".away", str(self.card))                  # back
        lib2 = library.Library(base=self.games, state_file=Path(self.tmp.name) / "s.json")
        lib2.scan()
        self.assertTrue(lib2.games[key].favorite)
        self.assertEqual(lib2.games[key].play_count, 3)


def snes_rom(blank_header: bool = False) -> bytes:
    """256 KiB LoROM image with a valid internal header (or a blanked one)."""
    rom = bytearray(256 * 1024)
    if not blank_header:
        rom[0x7FC0:0x7FD5] = b"TEST CART".ljust(21)
        rom[0x7FD5] = 0x20                                   # LoROM
        struct.pack_into("<HH", rom, 0x7FDC, 0x1234 ^ 0xFFFF, 0x1234)
    rom[0:4] = b"\x5c\x0c\x80\x80"
    return bytes(rom)


def pe_exe() -> bytes:
    exe = bytearray(0x200); exe[0:2] = b"MZ"; struct.pack_into("<I", exe, 0x3C, 0x80); exe[0x80:0x84] = b"PE\0\0"
    return bytes(exe)


def elf(machine: int) -> bytes:
    h = bytearray(64); h[0:4] = b"\x7fELF"; h[4] = 2; h[5] = 1
    struct.pack_into("<HH", h, 16, 3, machine)
    return bytes(h)


class DeviceTests(unittest.TestCase):
    """What the user found on a real pendrive: an emulator bundle, programs for
    other systems, a Redump Dreamcast disc, damaged copies, console folders."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.vol, self.lib = t / "media" / "PENDRIVE", t / "lib"
        v = self.vol
        rr = v / "Rock Racer"; rr.mkdir(parents=True)
        (rr / "ROCK.BIN").write_bytes(snes_rom(blank_header=True))
        (rr / "zsnesw.cfg").write_text("x"); (rr / "Rock Racer.exe").write_bytes(pe_exe())
        (v / "bomber").mkdir(); (v / "bomber" / "Bomber.exe").write_bytes(pe_exe())
        for arch, m in (("x64", 0x3E), ("arm64", 0xB7)):
            (v / "Beast Remake" / arch).mkdir(parents=True)
            (v / "Beast Remake" / arch / "Beast Remake").write_bytes(elf(m))
            (v / "Beast Remake" / arch / "libcef.so").write_bytes(elf(m))
        (v / "Nintendo").mkdir(); (v / "Nintendo" / "Kart [v0].nsp").write_bytes(b"PFS0")
        dc = v / "Dreamcast" / "Saga (Disc 1)"; dc.mkdir(parents=True)
        track = bytearray(2352 * 20); track[0:12] = b"\x00" + b"\xff" * 10 + b"\x00"
        track[16:31] = b"SEGA SEGAKATANA"
        (dc / "Saga (Disc 1) (Track 1).bin").write_bytes(bytes(track))
        (dc / "Saga (Disc 1) (Track 2).bin").write_bytes(b"\0" * 2352 * 4)
        (dc / "Saga (Disc 1).cue").write_text(
            'FILE "Saga (Disc 1) (Track 1).bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
            'FILE "Saga (Disc 1) (Track 2).bin" BINARY\n  TRACK 02 AUDIO\n    INDEX 01 00:00:00\n')
        ps = v / "PlayStation"; ps.mkdir()
        (ps / "Half.cue").write_text('FILE "Half (Track 1).bin" BINARY\n  TRACK 01 MODE2/2352\n'
                                     'FILE "Half (Track 2).bin" BINARY\n  TRACK 02 AUDIO\n')
        (ps / "Half (Track 1).bin").write_bytes(raw_ps1_bin())          # track 2 never copied
        (ps / "Cut.cue").write_text('FILE "Cut.bin" BINARY\n  TRACK 01 MODE2/2352\n')
        (ps / "Cut.bin").write_bytes(raw_ps1_bin()[:-100])               # copy interrupted
        (ps / "Lone Racer.bin").write_bytes(raw_ps1_bin())               # no .cue at all
        (v / "SNES").mkdir()
        (v / "SNES" / "Cart.bin").write_bytes(snes_rom())                # SNES ROM named .bin
        (v / "SNES" / "movie.iso").write_bytes(b"\0" * 4096)            # not a SNES format
        (v / "SNES" / "cover.jpg").write_bytes(b"x")                     # ignored
        (v / "Mega Drive").mkdir()
        (v / "Mega Drive" / "Rage 2 (USA).md").write_bytes(b"\0" * 4096)   # .md in its console's folder
        md = bytearray(0x400); md[0x100:0x104] = b"SEGA"
        (v / "Brawler (USA).md").write_bytes(bytes(md))                  # .md with a cartridge header
        (v / "NOTES.md").write_text("# my notes")                        # Markdown: never a game
        (v / "Form1.vb").write_text("Public Class Form1")                # weak extensions on a
        (v / "server.crt").write_text("-----BEGIN CERTIFICATE-----")    # whole-drive search
        (v / "start.bat").write_text("@echo off")

    def tearDown(self):
        self.tmp.cleanup()

    def plan(self, strict=True):
        items, unknown = importer.plan([self.vol], self.lib, strict=strict)
        return {i.source.name: i for i in items}, {u.name for u in unknown}

    def test_found_and_why_not(self):
        by, unknown = self.plan()
        rock = by["ROCK.BIN"]
        self.assertEqual((rock.platform, rock.how, rock.title), ("snes", "bundle", "Rock Racer"))
        self.assertEqual(rock.dest.name, "Rock Racer.sfc")                # the library shows .sfc
        self.assertNotIn("Rock Racer.exe", by)                             # the bundled emulator
        self.assertEqual((by["Bomber.exe"].note, by["Bomber.exe"].title), ("windows", "bomber"))
        progs = [i for i in by.values() if i.note.startswith("linux")]
        self.assertEqual([(i.note, i.title) for i in progs], [("linux-arm", "Beast Remake")])  # one per program
        self.assertEqual(by["Kart [v0].nsp"].note, "system:Nintendo Switch")
        saga = by["Saga (Disc 1).cue"]
        self.assertEqual((saga.platform, saga.how), ("dreamcast", "folder"))
        self.assertEqual(by["Half.cue"].note, "missing-files:Half (Track 2).bin")
        self.assertEqual(by["Cut.cue"].note, "truncated")
        lone = by["Lone Racer.bin"]
        self.assertEqual((lone.platform, lone.dest.name), ("psx", "Lone Racer.cue"))
        self.assertIn("MODE2/2352", lone.cue)
        self.assertEqual((by["Cart.bin"].platform, by["Cart.bin"].dest.name), ("snes", "Cart.sfc"))
        self.assertEqual(by["movie.iso"].note, "wrong-format:snes:.iso")
        self.assertNotIn("cover.jpg", by)
        self.assertEqual((by["Rage 2 (USA).md"].platform, by["Rage 2 (USA).md"].how), ("megadrive", "folder"))
        self.assertEqual(by["Brawler (USA).md"].platform, "megadrive")
        self.assertNotIn("NOTES.md", by)
        self.assertNotIn("NOTES.md", unknown)
        for weak in ("Form1.vb", "server.crt", "start.bat"):
            self.assertNotIn(weak, by)
            self.assertIn(weak, unknown)
        self.assertTrue(all(reasons.is_damaged(by[n].note) for n in ("Half.cue", "Cut.cue")))
        self.assertFalse(reasons.is_damaged(by["Bomber.exe"].note))

    def test_import_library_and_removal(self):
        state = Path(self.tmp.name) / "s.json"
        self.assertEqual(importer.main(["--volume", str(self.vol), "--dest", str(self.lib), "--json",
                                        "--strict", str(self.vol)]), 0)
        lib = library.Library(base=self.lib, state_file=state)
        lib.scan()
        titles = {(g.platform, g.title) for g in lib.games.values()}
        for t in (("snes", "Rock Racer"), ("dreamcast", "Saga"), ("psx", "Lone Racer"), ("snes", "Cart"),
                  ("megadrive", "Rage 2"), ("megadrive", "Brawler")):
            self.assertIn(t, titles)
        self.assertEqual(len(titles), 6)                                   # nothing broken was filed
        cue = self.lib / "psx" / "Lone Racer" / "Lone Racer.cue"
        self.assertTrue(cue.is_file() and not cue.is_symlink())
        # the device is removed: links, the written .cue and the game folders go
        shutil.rmtree(self.vol)
        media.prune_links(self.lib, self.vol.parent)
        self.assertFalse(cue.exists())
        self.assertFalse((self.lib / "psx" / "Lone Racer").exists())
        lib.scan()
        self.assertEqual(lib.games, {})

    def test_reimport_follows_the_device(self):
        args = ["--volume", str(self.vol), "--dest", str(self.lib), "--json", str(self.vol)]
        importer.main(args)
        link = self.lib / "snes" / "Cart.sfc"
        self.assertTrue(link.is_symlink())
        (self.vol / "SNES" / "Cart.bin").unlink()                          # deleted on a computer
        importer.main(args)
        self.assertFalse(link.is_symlink())
        # linked first, copied later: the link becomes a real copy
        rock = self.lib / "snes" / "Rock Racer.sfc"
        self.assertTrue(rock.is_symlink())
        importer.main(["--mode", "copy", *args])
        self.assertTrue(rock.is_file() and not rock.is_symlink())

    def test_reorganised_device_keeps_every_game(self):
        # the user moved the games into Jogos/<console>/ on a computer: the
        # old links are broken, the new import must replace them, not skip
        args = ["--volume", str(self.vol), "--dest", str(self.lib), "--json", str(self.vol)]
        importer.main(args)
        link = self.lib / "snes" / "Cart.sfc"
        self.assertTrue(link.is_symlink())
        new = self.vol / "Jogos" / "SNES"
        new.mkdir(parents=True)
        (self.vol / "SNES" / "Cart.bin").rename(new / "Cart.bin")
        self.assertFalse(link.exists())                                    # broken now
        importer.main(args)
        self.assertTrue(link.is_symlink() and link.exists())
        self.assertEqual(link.resolve(), (new / "Cart.bin").resolve())
        # a real file with the same name is still never replaced
        (self.lib / "snes" / "Cart.sfc").unlink()
        (self.lib / "snes" / "Cart.sfc").write_bytes(b"mine")
        importer.main(args)
        self.assertEqual((self.lib / "snes" / "Cart.sfc").read_bytes(), b"mine")

    def test_trash_damaged(self):
        self.assertEqual(importer.main(["--trash-damaged", "--volume", str(self.vol), "--json", str(self.vol)]), 0)
        trash = self.vol / f".Trash-{os.getuid()}"
        moved = sorted(p.name for p in (trash / "files").iterdir())
        self.assertEqual(moved, ["Cut.bin", "Cut.cue", "Half (Track 1).bin", "Half.cue"])
        info = (trash / "info" / "Cut.cue.trashinfo").read_text()
        self.assertIn("Path=PlayStation/Cut.cue", info)
        self.assertTrue((self.vol / "PlayStation" / "Lone Racer.bin").is_file())   # good games stay
        self.assertTrue((self.vol / "bomber" / "Bomber.exe").is_file())           # not damaged: stays
        with self.assertRaises(SystemExit):                                         # needs --volume
            importer.main(["--trash-damaged", str(self.vol)])

    def test_console_folders(self):
        root, missing = media.folder_layout(str(self.vol))
        self.assertEqual(root, "Jogos")
        self.assertEqual(len(missing), len(systems.PLATFORMS))
        made, err = media.create_folders(str(self.vol))
        self.assertEqual((made, err), (len(systems.PLATFORMS), ""))
        self.assertEqual(media.folder_layout(str(self.vol))[1], [])
        readme = next((self.vol / "Jogos").glob("*.txt")).read_text()
        self.assertIn("Dreamcast/", readme)
        # every folder created is recognised again, and only as its console
        for plat in systems.PLATFORMS:
            self.assertTrue((self.vol / "Jogos" / plat.device_folder).is_dir(), plat.id)
            self.assertEqual(importer.FOLDER_TO_PLATFORM[importer._norm(plat.device_folder)], plat.id)
            self.assertFalse(set(plat.device_folder) & set('\\/:*?"<>|'), plat.id)  # valid on FAT/NTFS
        self.assertEqual(media.search_roots(str(self.vol)), ([str(self.vol)], True))
        # a game in its console's folder is found by the folder, even in a
        # strict whole-volume search (no signature in an Atari cartridge)
        (self.vol / "Jogos" / "Atari 2600" / "River.bin").write_bytes(b"\0" * 4096 * 2)
        items, _ = importer.plan([self.vol], self.lib, strict=True)
        self.assertIn(("River.bin", "atari2600", "folder"), {(i.source.name, i.platform, i.how) for i in items})


def xbe(title: str) -> bytes:
    """Xbox executable: XBEH magic, base address, certificate with the title."""
    base, cert = 0x10000, 0x10200
    d = bytearray(0x400)
    d[0:4] = b"XBEH"
    struct.pack_into("<I", d, 0x104, base)
    struct.pack_into("<I", d, 0x118, cert)
    t = title.encode("utf-16-le")
    d[cert - base + 0x0C:cert - base + 0x0C + len(t)] = t
    return bytes(d)


def param_sfo(title: str) -> bytes:
    keys = b"TITLE\0\0\0"
    value = title.encode() + b"\0"
    head = struct.pack("<4sIIII", b"\x00PSF", 0x101, 20 + 16, 20 + 16 + len(keys), 1)
    entry = struct.pack("<HHIII", 0, 0x0204, len(value), len(value), 0)
    return head + entry + keys + value


class OtherSystemsTests(unittest.TestCase):
    """What the user's game SSD had: PS3 and Xbox games, a Switch game with its
    update, a Dreamcast game in .7z files and a PS2 cheat disc on CD."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.vol, self.lib = t / "GAMES", t / "lib"
        v = self.vol
        xb = v / "XBOX360" / "Game.JTAG.Freeboot" / "BlackRus"
        (xb / "data").mkdir(parents=True)
        (xb / "default.xbe").write_bytes(xbe("XMenu"))                 # a repack's language menu
        (xb / "eng.xbe").write_bytes(xbe("Black"))
        (xb / "rus.xbe").write_bytes(xbe("Black"))
        (xb / "GlobData.bin").write_bytes(b"\0" * 4096)
        (xb / "data" / "Andy.aku").write_bytes(b"x")
        (v / "Last of Us").mkdir()
        (v / "Last of Us" / "Last of Us, The (USA).iso").write_bytes(cooked_iso("PS3VOLUME"))
        (v / "Last of Us" / "README.TXT").write_text("x")
        (v / "Raider").mkdir()
        (v / "Raider" / "Raider (USA).iso").write_bytes(cooked_iso("", {"PS3_DISC.SFB": b"x"}))
        ps3 = v / "Folder Game" / "PS3_GAME"; (ps3 / "USRDIR").mkdir(parents=True)
        (ps3 / "PARAM.SFO").write_bytes(param_sfo("Big Adventure"))
        (ps3 / "USRDIR" / "EBOOT.BIN").write_bytes(b"\0" * 4096)
        sw = v / "Nintendo Switch" / "Kart [NSP]"; sw.mkdir(parents=True)
        (sw / "Kart [0100ED100BA3A000][v0].nsp").write_bytes(b"PFS0")
        (sw / "Kart [0100ED100BA3A800][v196608].nsp").write_bytes(b"PFS0")
        (v / "Sega Dreamcast").mkdir()
        for disc in (1, 2):
            (v / "Sega Dreamcast" / f"Saga (Disc {disc}).7z").write_bytes(b"7z\xbc\xaf\x27\x1c" + b"\0" * 64)
        ar = v / "Cheats"; ar.mkdir()
        img = bytearray(raw_ps1_bin()) + bytearray(2352 * 4)
        cnf = b"BOOT2 = cdrom0:\\SLUS_200.90;1\nVMODE = NTSC\n"
        root = dir_record("SYSTEM.CNF;1", 21, len(cnf))
        img[20 * 2352 + 24:20 * 2352 + 24 + len(root)] = root
        img[21 * 2352 + 24:21 * 2352 + 24 + len(cnf)] = cnf
        img[16 * 2352 + 24:16 * 2352 + 24 + 2048] = pvd("PLAYSTATION", 20, 2048)
        (ar / "Action Codes.bin").write_bytes(bytes(img))
        (ar / "Action Codes.cue").write_text('FILE "Action Codes.bin" BINARY\n  TRACK 01 MODE2/2352\n')

    def tearDown(self):
        self.tmp.cleanup()

    def test_each_game_is_reported_once_with_its_system(self):
        items, unknown = importer.plan([self.vol], self.lib)
        self.assertEqual(unknown, [])                       # no loose files of those games
        got = sorted((i.title, i.note) for i in items if i.how == "unsupported")
        self.assertEqual(got, [("Big Adventure", "system:PlayStation 3"),
                               ("Black", "system:Xbox"),
                               ("Kart", "system:Nintendo Switch"),          # base + update: one line
                               ("Last of Us, The", "system:PlayStation 3"),
                               ("Raider", "system:PlayStation 3"),
                               ("Saga", "packed:dreamcast")])               # never arcade; one line for both discs
        self.assertEqual(reasons.reason_text("packed:dreamcast", {"dreamcast": "Dreamcast"}),
                         "compressed Dreamcast disc: extract it (or convert it to .chd) and copy it again")

    def test_iso_shorter_than_it_declares_is_truncated(self):
        # Burnout Legends on the SSD: 56 MB of a 506 MB image, whole sectors
        img = bytearray(cooked_iso("PSP GAME"))
        struct.pack_into("<I", img, 16 * 2048 + 80, 1000)          # volume space size: 1000 sectors
        struct.pack_into("<H", img, 16 * 2048 + 128, 2048)
        (self.vol / "Racer (USA).iso").write_bytes(bytes(img))
        complete = bytearray(img)
        struct.pack_into("<I", complete, 16 * 2048 + 80, len(img) // 2048)
        (self.vol / "Whole (USA).iso").write_bytes(bytes(complete))
        items, _ = importer.plan([self.vol / "Racer (USA).iso", self.vol / "Whole (USA).iso"], self.lib)
        by = {i.source.name: (i.platform, i.how, i.note) for i in items}
        self.assertEqual(by["Racer (USA).iso"], ("psp", "unsupported", "truncated"))
        self.assertEqual(by["Whole (USA).iso"], ("psp", "content", ""))
        self.assertTrue(reasons.is_damaged("truncated"))

    def test_ps2_cd_is_not_ps1(self):
        items, _ = importer.plan([self.vol / "Cheats"], self.lib)
        self.assertEqual([(i.source.name, i.platform, i.how) for i in items],
                         [("Action Codes.cue", "ps2", "content")])
        self.assertEqual(items[0].dest, self.lib / "ps2" / "Action Codes.cue")
        importer.apply(items, "link")
        lib = library.Library(base=self.lib, state_file=Path(self.tmp.name) / "s.json")
        lib.scan()
        self.assertEqual({(g.platform, g.title) for g in lib.games.values()}, {("ps2", "Action Codes")})


if __name__ == "__main__":
    unittest.main()
