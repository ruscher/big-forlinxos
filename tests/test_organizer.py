# SPDX-License-Identifier: GPL-3.0-or-later
"""Organising games on their own device: plan, approval, moves, journal,
resume, undo and the device's trash - on synthetic volumes only (temporary
folders; never anyone's real games)."""
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import organizer

GDI = "3\n1 0 4 2352 track01.bin 0\n2 600 0 2352 track02.raw 0\n3 45000 4 2352 track03.bin 0\n"


class PowerCut(BaseException):
    """Stands for the device being pulled out (nothing in apply catches it)."""


class Organiser(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vol = Path(self.tmp.name) / "USB"
        v = self.vol
        for d in ("Downloads", "Backup/old", "Jogos/SNES", "Fotos", "Sonic Adventure"):
            (v / d).mkdir(parents=True)
        (v / "Downloads" / "Metroid.gba").write_bytes(b"\0" * 4096)
        (v / "Downloads" / "Metroid.srm").write_bytes(b"save")          # its battery save
        (v / "Downloads" / "Metroid.png").write_bytes(b"cover")         # its cover
        (v / "Backup" / "old" / "Pokemon.gbc").write_bytes(b"\1" * 4096)
        (v / "Jogos" / "SNES" / "Mario.sfc").write_bytes(b"\2" * 4096)  # already organised
        (v / "Wario.nds").write_bytes(b"\3" * 4096)                     # loose at the top
        # a Dreamcast game in a folder of its own (+ a readme): moves as a folder
        (v / "Sonic Adventure" / "Sonic Adventure.gdi").write_text(GDI)
        for t in ("track01.bin", "track02.raw", "track03.bin"):
            (v / "Sonic Adventure" / t).write_bytes(b"\4" * 2352 * 4)
        (v / "Sonic Adventure" / "readme.txt").write_text("how to play")
        # personal files that must never move
        (v / "Fotos" / "praia.jpg").write_bytes(b"jpg")
        with zipfile.ZipFile(v / "Fotos" / "pacman.zip", "w") as z:
            z.writestr("festa.jpg", b"x")
        (v / "firmware.bin").write_bytes(b"\0" * 4096)
        (v / "notas.txt").write_text("lista de compras")

    def tearDown(self):
        self.tmp.cleanup()

    def scan(self):
        manifest, path = organizer.scan(self.vol)
        return manifest, path, {e["title"]: e for e in manifest["entries"]}

    def tree(self):
        return sorted(str(p.relative_to(self.vol)) for p in self.vol.rglob("*")
                      if p.is_file() and organizer.STATE_DIR not in p.parts)

    def test_plan_moves_games_and_keeps_everything_else(self):
        manifest, path, by = self.scan()
        self.assertTrue(path.is_file() and organizer.ops_dir(self.vol) in path.parents)
        self.assertEqual(by["Mario"]["action"], "keep")                     # organised already
        self.assertEqual([m["dst"] for m in by["Metroid"]["moves"]],
                         ["Jogos/Game Boy Advance/Metroid.gba", "Jogos/Game Boy Advance/Metroid.png",
                          "Jogos/Game Boy Advance/Metroid.srm"])
        self.assertEqual(by["Wario"]["moves"][0]["dst"], "Jogos/Nintendo DS/Wario.nds")
        # one move for the whole folder: tracks, sheet and readme stay together
        self.assertEqual(by["Sonic Adventure"]["moves"],
                         [{"src": "Sonic Adventure", "dst": "Jogos/Dreamcast/Sonic Adventure",
                           "size": -1, "mtime": 0.0, "done": False}])
        moved = {m["src"] for e in manifest["entries"] for m in e["moves"]}
        for personal in ("Fotos/praia.jpg", "Fotos/pacman.zip", "firmware.bin", "notas.txt"):
            self.assertNotIn(personal, moved)
        self.assertIn("Fotos/pacman.zip", manifest["unknown"])
        self.assertEqual(manifest["counts"]["organised"], 1)
        # an existing console folder under another name is used, never doubled
        (self.vol / "Jogos" / "Super Nintendo").mkdir()
        self.assertEqual(organizer.platform_dir(self.vol, "Jogos", "snes").name, "SNES")

    def test_apply_does_exactly_the_plan_and_is_idempotent(self):
        _, path, _ = self.scan()
        (self.vol / "Downloads" / "Zelda.gba").write_bytes(b"\5" * 4096)   # appeared after the scan
        stats = organizer.apply(self.vol, path)
        self.assertEqual((stats["done"], stats["failed"]), (4, 0))
        files = self.tree()
        for f in ("Jogos/Game Boy Advance/Metroid.gba", "Jogos/Game Boy Advance/Metroid.srm",
                  "Jogos/Game Boy Color/Pokemon.gbc", "Jogos/Nintendo DS/Wario.nds",
                  "Jogos/Dreamcast/Sonic Adventure/track02.raw", "Jogos/Dreamcast/Sonic Adventure/readme.txt",
                  "Jogos/SNES/Mario.sfc", "Fotos/praia.jpg", "notas.txt", "firmware.bin"):
            self.assertIn(f, files)
        self.assertIn("Downloads/Zelda.gba", files)            # not approved: not moved
        self.assertFalse((self.vol / "Backup").exists())        # emptied folders go
        self.assertEqual(organizer.load(path)["status"], "done")
        # the same plan again, and a new scan: nothing more moves
        self.assertEqual(organizer.apply(self.vol, path)["total"], 0)
        manifest2, _, by2 = self.scan()
        self.assertEqual({e["title"] for e in manifest2["entries"] if e["action"] == "move"}, {"Zelda"})
        self.assertEqual(by2["Metroid"]["action"], "keep")

    def test_never_overwrites_and_spots_identical_copies(self):
        gba = self.vol / "Jogos" / "Game Boy Advance"
        gba.mkdir(parents=True)
        (gba / "Metroid.gba").write_bytes(b"other version" * 100)       # same name, different game
        (self.vol / "Jogos" / "Nintendo DS").mkdir()
        (self.vol / "Jogos" / "Nintendo DS" / "Wario.nds").write_bytes(b"\3" * 4096)  # identical
        manifest, path, _ = self.scan()
        loose = next(e for e in manifest["entries"] if e["moves"] and e["moves"][0]["src"] == "Downloads/Metroid.gba")
        self.assertEqual(loose["moves"][0]["dst"], "Jogos/Game Boy Advance/Metroid (2).gba")
        self.assertEqual(loose["moves"][1]["dst"], "Jogos/Game Boy Advance/Metroid (2).png")  # save/cover follow the name
        wario = [e["action"] for e in manifest["entries"] if e["title"] == "Wario"]
        self.assertEqual(sorted(wario), ["duplicate", "keep"])
        organizer.apply(self.vol, path)
        self.assertEqual((gba / "Metroid.gba").read_bytes(), b"other version" * 100)
        self.assertTrue((self.vol / "Wario.nds").exists())      # the duplicate stays put

    def test_a_file_changed_after_the_scan_is_skipped(self):
        _, path, _ = self.scan()
        (self.vol / "Wario.nds").write_bytes(b"edited" * 2000)
        stats = organizer.apply(self.vol, path)
        by = {e["title"]: e for e in organizer.load(path)["entries"]}
        self.assertEqual((by["Wario"]["state"], by["Wario"]["reason"]), ("skipped", "changed"))
        self.assertEqual(stats["skipped"], 1)
        self.assertTrue((self.vol / "Wario.nds").exists())

    def test_interrupted_move_is_resumed_when_the_device_returns(self):
        _, path, _ = self.scan()
        real, calls = organizer._rename_noreplace, []

        def cut_after_second(src, dst):
            if len(calls) == 2:
                raise PowerCut()
            calls.append(src)
            real(src, dst)
        with mock.patch.object(organizer, "_rename_noreplace", cut_after_second), \
                self.assertRaises(PowerCut):
            organizer.apply(self.vol, path)
        m = organizer.load(path)
        self.assertEqual(m["status"], "running")
        self.assertEqual(organizer.interrupted(self.vol), [path])
        moving = [e for e in m["entries"] if e["state"] == "moving"]
        self.assertEqual(len(moving), 1)                         # the journal shows where it stopped
        stats = organizer.apply(self.vol, path)                  # plugged in again: resume
        self.assertEqual(stats["failed"], 0)
        self.assertEqual(organizer.load(path)["status"], "done")
        self.assertIn("Jogos/Game Boy Advance/Metroid.srm", self.tree())
        self.assertNotIn("Downloads/Metroid.srm", self.tree())

    def test_undo_puts_back_unless_changed_since(self):
        before = self.tree()
        _, path, _ = self.scan()
        organizer.apply(self.vol, path)
        (self.vol / "Jogos" / "Nintendo DS" / "Wario.nds").write_bytes(b"played and patched" * 500)
        stats = organizer.undo(self.vol, path)
        self.assertEqual(stats["kept"], 1)                       # Wario changed: left where it is
        after = self.tree()
        self.assertIn("Jogos/Nintendo DS/Wario.nds", after)
        self.assertEqual(sorted(set(before) - {"Wario.nds"}), sorted(set(after) - {"Jogos/Nintendo DS/Wario.nds"}))
        self.assertEqual(organizer.load(path)["status"], "partly-undone")

    def test_trash_keeps_a_game_together(self):
        sonic = self.vol / "Sonic Adventure"
        files = sorted(sonic.iterdir())
        group = organizer.trash_game(self.vol, files, {"Title": "Sonic Adventure", "Platform": "dreamcast",
                                                       "Reason": "missing-files:track04.bin"})
        self.assertFalse(any(sonic.iterdir()))
        [g] = organizer.trash_list(self.vol)
        self.assertEqual((g["group"], g["title"], g["platform"], len(g["files"])),
                         (group, "Sonic Adventure", "dreamcast", 5))
        info = next((organizer.trash_dir(self.vol) / "info").glob("track01.bin.trashinfo")).read_text()
        self.assertIn("Path=Sonic%20Adventure/track01.bin", info)    # relative to the device (spec)
        res = organizer.trash_restore(self.vol, group)
        self.assertEqual((res["restored"], res["kept"]), (5, []))
        self.assertEqual(sorted(sonic.iterdir()), files)
        self.assertEqual(organizer.trash_list(self.vol), [])
        organizer.trash_game(self.vol, [self.vol / "notas.txt"], {"Title": "notas"})
        self.assertEqual(organizer.trash_empty(self.vol), 1)
        self.assertFalse(any((organizer.trash_dir(self.vol) / "files").iterdir()))

    def test_trash_restore_never_overwrites(self):
        group = organizer.trash_game(self.vol, [self.vol / "Wario.nds"], {"Title": "Wario"})
        (self.vol / "Wario.nds").write_text("a new file with the same name")
        res = organizer.trash_restore(self.vol, group)
        self.assertEqual((res["restored"], res["kept"]), (0, ["Wario.nds"]))
        self.assertEqual((self.vol / "Wario.nds").read_text(), "a new file with the same name")

    def test_cli_runs_only_this_devices_plans(self):
        _, path, _ = self.scan()
        elsewhere = Path(self.tmp.name) / "plan.json"
        elsewhere.write_text(path.read_text())
        with self.assertRaises(SystemExit):
            organizer.main(["apply", str(self.vol), str(elsewhere)])
        with mock.patch("sys.stdout") as out:
            self.assertEqual(organizer.main(["apply", str(self.vol), str(path)]), 0)
        printed = "".join(c.args[0] for c in out.write.call_args_list)
        self.assertEqual(json.loads(printed)["done"], 4)

    def test_read_only_device_gets_a_plan_but_no_file(self):
        os.chmod(self.vol, 0o555)
        try:
            if os.access(self.vol, os.W_OK):
                self.skipTest("running as root")
            manifest, path = organizer.scan(self.vol)
            self.assertIsNone(path)
            self.assertTrue(manifest["entries"])
        finally:
            os.chmod(self.vol, 0o755)


if __name__ == "__main__":
    unittest.main()
