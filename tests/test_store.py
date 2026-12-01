# SPDX-License-Identifier: GPL-3.0-or-later
"""The Store (catalog, sizes, its root helper and PolicyKit rule) and
Games > Linux (.desktop entries of category Game)."""
import gzip
import importlib.machinery
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOP / "launcher"))
from bigforlinx_home import library, store

CATALOG = """<?xml version="1.0" encoding="UTF-8"?>
<components version="1.0" origin="archlinux-arch-extra">
  <component type="desktop-application">
    <id>net.supertuxkart.SuperTuxKart</id>
    <pkgname>supertuxkart</pkgname>
    <name>SuperTuxKart</name>
    <summary>Kart racing game</summary>
    <summary xml:lang="pt_BR">Corridas de kart</summary>
    <description><p>Karts. Nitro. Action!</p><ul><li>Many tracks</li></ul></description>
    <description xml:lang="pt_BR"><p>Karts. Nitro. Ação!</p></description>
    <icon type="cached" width="64" height="64">supertuxkart_net.png</icon>
    <icon type="cached" width="128" height="128">supertuxkart_net.png</icon>
    <categories><category>Game</category><category>ArcadeGame</category><category>SportsGame</category></categories>
    <url type="homepage">https://supertuxkart.net</url>
    <screenshots><screenshot type="default"><image type="source">https://example.org/stk.png</image></screenshot></screenshots>
  </component>
  <component type="desktop-application">
    <id>org.libretro.RetroArch</id><pkgname>retroarch</pkgname><name>RetroArch</name>
    <categories><category>Game</category><category>Emulator</category></categories>
  </component>
  <component type="desktop-application">
    <id>org.gimp.GIMP</id><pkgname>gimp</pkgname><name>GIMP</name>
    <categories><category>Graphics</category></categories>
  </component>
  <component type="desktop-application">
    <id>bad</id><pkgname>Bad Name!</pkgname><name>Bad</name>
    <categories><category>Game</category></categories>
  </component>
</components>
"""

DESKTOP = """[Desktop Entry]
Type=Application
Name=Mines
Name[pt_BR]=Minas
Exec=gnome-mines %U
Icon=org.gnome.Mines
Categories=GNOME;GTK;Game;LogicGame;
[Desktop Action New]
Name=Other
Exec=ignored
"""


def write(d: Path, name: str, text: str) -> Path:
    p = d / name
    p.write_text(text)
    return p


class Catalog(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.xml = Path(self.tmp.name) / "extra.xml.gz"
        with gzip.open(self.xml, "wt", encoding="utf-8") as fh:
            fh.write(CATALOG)

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_games_not_emulators(self):
        games = store.parse_catalog([self.xml], langs=["pt_BR", "pt"])
        self.assertEqual(list(games), ["supertuxkart"])
        g = games["supertuxkart"]
        self.assertEqual(g["summary"], "Corridas de kart")
        self.assertEqual(g["description"], "Karts. Nitro. Ação!")
        self.assertEqual(g["icon"], "archlinux-arch-extra/128x128/supertuxkart_net.png")
        self.assertEqual(g["sections"], ["ArcadeGame", "SportsGame"])
        self.assertEqual(g["screenshot"], "https://example.org/stk.png")

    def test_untranslated_fallback(self):
        g = store.parse_catalog([self.xml], langs=[])["supertuxkart"]
        self.assertEqual(g["summary"], "Kart racing game")
        self.assertEqual(g["description"], "Karts. Nitro. Action!\n• Many tracks")

    def test_only_what_this_board_has(self):
        def run(cmd, **_):
            out = {"-Sl": "extra supertuxkart 1.4-1\nextra gimp 3.0-1\n", "-Qq": "pacman\n"}[cmd[1]]
            return subprocess.CompletedProcess(cmd, 0, out, "")
        items = store.build_catalog([self.xml], run=run)
        self.assertEqual([(i["pkg"], i["version"], i["installed"]) for i in items], [("supertuxkart", "1.4-1", False)])
        none = store.build_catalog([self.xml], run=lambda cmd, **_: subprocess.CompletedProcess(cmd, 0, "", ""))
        self.assertEqual(none, [])

    def test_sizes_with_dependencies(self):
        info = ("Name            : supertuxkart\nDownload Size   : 663.12 MiB\nInstalled Size  : 774.17 MiB\n\n"
                "Name            : libsquish\nDownload Size   : 20.00 KiB\nInstalled Size  : 60.00 KiB\n")

        def run(cmd, **_):
            if cmd[1] == "-Sp":
                return subprocess.CompletedProcess(cmd, 0, "libsquish\nsupertuxkart\n", "")
            self.assertEqual(cmd[-2:], ["libsquish", "supertuxkart"])
            return subprocess.CompletedProcess(cmd, 0, info, "")
        dl, inst = store.transaction_sizes("supertuxkart", run=run)
        self.assertEqual(dl, int(663.12 * 1024 ** 2) + 20 * 1024)
        self.assertEqual(inst, int(774.17 * 1024 ** 2) + 60 * 1024)

    def test_icons_qt_cannot_read_are_dropped(self):
        self.assertEqual(store.readable_icon("/x/a.jxl", {"png", "jpg"}), "")
        self.assertEqual(store.readable_icon("/x/a.jxl", {"png", "jxl"}), "/x/a.jxl")
        self.assertEqual(store.readable_icon("/x/a.svg", set()), "/x/a.svg")


class LinuxGames(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_games(self):
        write(self.d, "org.gnome.Mines.desktop", DESKTOP)
        write(self.d, "retroarch.desktop", DESKTOP.replace("Game;LogicGame;", "Game;Emulator;"))
        write(self.d, "steam.desktop", DESKTOP.replace("Name=Mines", "Name=Steam"))
        write(self.d, "com.heroicgameslauncher.hgl.desktop", DESKTOP)
        write(self.d, "hidden.desktop", DESKTOP.replace("Type=Application", "Type=Application\nNoDisplay=true"))
        write(self.d, "gimp.desktop", DESKTOP.replace("Game;LogicGame;", "Graphics;"))
        write(self.d, "term.desktop", DESKTOP.replace("Type=Application", "Type=Application\nTerminal=true"))
        with mock.patch.dict("os.environ", {"LANG": "pt_BR.UTF-8", "LC_ALL": "", "LC_MESSAGES": ""}):
            games = store.native_games([self.d])
        self.assertEqual(games, [(str(self.d / "org.gnome.Mines.desktop"), "Minas")])

    def test_user_entry_hides_the_system_one(self):
        user, system = self.d / "user", self.d / "system"
        user.mkdir()
        system.mkdir()
        write(user, "org.gnome.Mines.desktop", DESKTOP.replace("Type=Application", "Type=Application\nHidden=true"))
        write(system, "org.gnome.Mines.desktop", DESKTOP)
        self.assertEqual(store.native_games([user, system]), [])

    def test_exec_without_field_codes(self):
        self.assertEqual(store.launch_argv("gnome-mines %U"), ["gnome-mines"])
        self.assertEqual(store.launch_argv('env SDL_VIDEODRIVER=x11 "/opt/My Game/run" --full %f'),
                         ["env", "SDL_VIDEODRIVER=x11", "/opt/My Game/run", "--full"])
        self.assertEqual(store.launch_argv("game --progress=50%%"), ["game", "--progress=50%"])
        self.assertEqual(store.launch_argv('broken "quote'), [])

    def test_library_lists_them_with_stats(self):
        games = self.d / "Jogos"
        library.ensure_layout(games)
        desk = write(self.d, "org.gnome.Mines.desktop", DESKTOP)
        lib = library.Library(games, self.d / "state.json", native=lambda: [(str(desk), "Minas")])
        self.assertEqual(lib.scan(), 1)
        self.assertEqual([g.platform for g in lib.visible()], [library.NATIVE])
        lib.record_session(str(desk), started=0.0, ended=60.0)
        self.assertEqual(lib.recent()[0].title, "Minas")
        self.assertEqual(lib.duplicates(), [])
        again = library.Library(games, self.d / "state.json", native=lambda: [(str(desk), "Minas")])
        again.scan()
        self.assertEqual(again.games[str(desk)].play_count, 1)


def load_helper():
    path = str(TOP / "launcher/system/store-helper")
    loader = importlib.machinery.SourceFileLoader("store_helper", path)
    spec = importlib.util.spec_from_loader("store_helper", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class Helper(unittest.TestCase):
    def setUp(self):
        self.h = load_helper()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_refuses_without_root(self):
        with mock.patch.object(self.h.os, "geteuid", return_value=1000), mock.patch("builtins.print"):
            self.assertEqual(self.h.main(["remove", "supertuxkart"]), 126)

    def test_install_only_catalog_games_on_a_device(self):
        media = self.root / "media"
        dev = media / "big" / "PEN"
        (dev / "BigForlinxOS" / "Loja").mkdir(parents=True)
        calls = []

        def fake_pacman(args, fds=()):
            if "--cachedir" not in args:
                return 0, ""                                   # remove
            calls.append((args, fds))
            cache = args[args.index("--cachedir") + 1]
            Path(cache, "supertuxkart-1.0-1-aarch64.pkg.tar.zst").write_bytes(b"pkg")
            Path(cache, "x.pkg.tar.zst.part").write_bytes(b"half")
            return 0, ""
        with mock.patch.object(self.h.os, "geteuid", return_value=0), \
             mock.patch.object(self.h, "MEDIA", media), \
             mock.patch.object(self.h.os.path, "ismount", lambda p: Path(p) == dev), \
             mock.patch.object(self.h, "is_catalog_game", lambda p: p == "supertuxkart"), \
             mock.patch.object(self.h, "download_config", lambda: Path("/tmp/x.conf")), \
             mock.patch.object(self.h, "fs_type", lambda _m: "exfat"), \
             mock.patch.object(self.h, "pacman", fake_pacman), \
             mock.patch.object(self.h, "INSTALLED", self.root / "installed"), \
             mock.patch("builtins.print"):
            folder = str(dev / "BigForlinxOS" / "Loja")
            self.assertEqual(self.h.main(["install", "gimp", folder]), 2)                  # not a game
            self.assertEqual(self.h.main(["install", "supertuxkart", str(self.root)]), 2)  # not a device
            self.assertEqual(self.h.main(["install", "supertuxkart", folder + "/../../.."]), 2)
            self.assertEqual(self.h.main(["install", "supertuxkart", folder]), 0)
            self.assertEqual(len(calls), 1)
            args, fds = calls[0]
            self.assertEqual(args[:5], ["--config", "/tmp/x.conf", "-S", "--needed", "--cachedir"])
            self.assertEqual(args[5], f"/proc/self/fd/{fds[0]}")       # a descriptor, not a path
            self.assertEqual(args[6:], ["--", "supertuxkart"])
            # the packages end up in the chosen folder; partial downloads stay hidden
            self.assertTrue((Path(folder) / "supertuxkart-1.0-1-aarch64.pkg.tar.zst").is_file())
            self.assertTrue((Path(folder) / self.h.PRIVATE / "x.pkg.tar.zst.part").is_file())
            self.assertEqual(self.h.installed_list(), ["supertuxkart"])
            # remove: only what it installed
            self.assertEqual(self.h.main(["remove", "pacman"]), 2)
            self.assertEqual(self.h.main(["remove", "supertuxkart"]), 0)
            self.assertEqual(self.h.installed_list(), [])

    def test_private_cache_drops_planted_links(self):
        folder = self.root / "Loja"
        (folder / self.h.PRIVATE).mkdir(parents=True)
        target = self.root / "precious"
        target.write_text("root's file")
        os.symlink(target, folder / self.h.PRIVATE / "game.pkg.tar.zst.part")
        ffd = self.h.open_dir(folder)
        try:
            cfd = self.h.private_cache(ffd, "exfat")
            try:
                self.assertEqual(os.listdir(cfd), [], "the planted link is gone")
            finally:
                os.close(cfd)
            # a file system with symlinks: the folder must become root's, which a
            # normal user cannot do - refused rather than downloading there
            if os.geteuid() != 0:
                with self.assertRaises(PermissionError):
                    self.h.private_cache(ffd, "ext4")
        finally:
            os.close(ffd)
        self.assertEqual(target.read_text(), "root's file")

    def test_download_config_drops_the_download_user(self):
        conf = self.root / "pacman.conf"
        conf.write_text("[options]\nDownloadUser = alpm\nCheckSpace\n")
        real = Path
        with mock.patch.object(self.h, "Path", lambda p: conf if p == "/etc/pacman.conf"
                               else (self.root / "run" if p == "/run/bigforlinx-store" else real(p))):
            out = self.h.download_config().read_text()
        self.assertIn("#DownloadUser = alpm", out)
        self.assertIn("CheckSpace", out)


class PolkitRule(unittest.TestCase):
    """The rule's regular expressions (JavaScript, same syntax here)."""

    def setUp(self):
        text = (TOP / "launcher/system/50-bigforlinx-store.rules").read_text()
        self.res = [re.compile(r) for r in re.findall(r"/(\^.*?\$)/\.test", text)]
        self.assertEqual(len(self.res), 2)

    def allowed(self, cmd):
        return any(r.search(cmd) for r in self.res)

    def test_command_lines(self):
        h = "/usr/lib/bigforlinx/store-helper"
        self.assertTrue(self.allowed(f"{h} install supertuxkart /run/media/big/PEN DRIVE/BigForlinxOS/Loja"))
        self.assertTrue(self.allowed(f"{h} remove 0ad"))
        self.assertFalse(self.allowed(f"{h} install supertuxkart /var/cache/pacman/pkg"))
        self.assertFalse(self.allowed(f"{h} install supertuxkart /run/media/other/PEN"))
        self.assertFalse(self.allowed(f"{h} install --root=/ x /run/media/big/P"))
        self.assertFalse(self.allowed(f"{h} remove 0ad extra"))
        self.assertFalse(self.allowed(f"{h} install x /run/media/big/P\n{h} remove y"))


if __name__ == "__main__":
    unittest.main()
