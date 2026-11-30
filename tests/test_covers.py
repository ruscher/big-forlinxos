# SPDX-License-Identifier: GPL-3.0-or-later
"""Game covers: name matching against a system's cover list, the cache, the
'no cover upstream' memory and the PNG check - with a fake server (no network)."""
import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import covers

NAMES = ["Streets of Rage 2 (Europe)", "Streets of Rage 2 (USA)", "Streets of Rage 2 (Japan) (Beta)",
         "Castle of Illusion Starring Mickey Mouse (Europe)", "Castle of Illusion Starring Mickey Mouse (USA)",
         "Revenge of Shinobi, The (USA, Europe) (Rev B)", "Sonic The Hedgehog (USA, Europe)", "Robocop (World revision 4)"]
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64


class Matching(unittest.TestCase):
    def test_exact_name_then_title_with_preferred_region(self):
        self.assertEqual(covers.best_match(NAMES, "Streets of Rage 2 (Europe)"), "Streets of Rage 2 (Europe)")
        self.assertEqual(covers.best_match(NAMES, "Streets of Rage 2 (Brazil)"), "Streets of Rage 2 (USA)")
        self.assertEqual(covers.best_match(NAMES, "Castle of Illusion starring Mickey Mouse"),
                         "Castle of Illusion Starring Mickey Mouse (USA)")
        self.assertEqual(covers.best_match(NAMES, "Sonic", "Sonic the Hedgehog"), "Sonic The Hedgehog (USA, Europe)")
        self.assertEqual(covers.best_match(NAMES, "robocop", "Robocop (World, revision 4)"), "Robocop (World revision 4)")
        self.assertIsNone(covers.best_match(NAMES, "Pac-Land (USA)"))

    def test_forbidden_characters_follow_libretro_naming(self):
        self.assertEqual(covers.safe_name("Ren & Stimpy: Show"), "Ren _ Stimpy_ Show")


class Fetching(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name)
        self.calls = []
        self.offline = False

    def tearDown(self):
        self.tmp.cleanup()

    def server(self, url, limit=covers.MAX_BYTES):
        self.calls.append(url)
        if self.offline:
            raise urllib.error.URLError("no network")
        if url.endswith("/git/trees/master"):
            return json.dumps({"tree": [{"path": "Named_Boxarts", "type": "tree", "sha": "b0x"},
                                        {"path": "Named_Titles", "type": "tree", "sha": "t1t"}]}).encode()
        if url.endswith("/git/trees/b0x"):
            return json.dumps({"tree": [{"path": f"{n}.png", "type": "blob"} for n in NAMES]}).encode()
        name = urllib.parse.unquote(url.rsplit("/", 1)[1])[:-4]
        if name not in NAMES:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        return PNG if "Streets" in name else b"<html>oops</html>"

    def api_calls(self):
        return sum("api.github.com" in c for c in self.calls)

    def test_exact_name_needs_no_list(self):
        p = covers.fetch_cover("megadrive", "Streets of Rage 2 (USA)", "", self.cache, self.server)
        self.assertEqual(p.read_bytes(), PNG)
        self.assertEqual(self.api_calls(), 0)
        self.assertEqual(covers.cached_cover("megadrive", "Streets of Rage 2 (USA)", self.cache), p)
        n = len(self.calls)
        covers.fetch_cover("megadrive", "Streets of Rage 2 (USA)", "", self.cache, self.server)
        self.assertEqual(len(self.calls), n)                      # cached: no request

    def test_title_match_from_the_box_art_list_and_misses(self):
        p = covers.fetch_cover("megadrive", "Streets of Rage 2 (Brazil)", "", self.cache, self.server)
        self.assertEqual(p.name, "Streets of Rage 2 (Brazil).png")
        self.assertEqual(self.api_calls(), 2)                     # the root, then Named_Boxarts only
        self.assertIsNone(covers.fetch_cover("megadrive", "Pac-Land (USA)", "", self.cache, self.server))
        n = len(self.calls)
        self.assertIsNone(covers.fetch_cover("megadrive", "Pac-Land (USA)", "", self.cache, self.server))
        self.assertEqual(len(self.calls), n)                      # remembered as missing
        self.assertEqual(self.api_calls(), 2)                     # one list per system

    def test_network_failure_is_not_a_miss(self):
        self.offline = True
        self.assertIsNone(covers.fetch_cover("megadrive", "Streets of Rage 2 (Brazil)", "", self.cache, self.server))
        self.assertFalse((self.cache / "megadrive" / ".misses.json").exists())
        self.offline = False
        self.assertIsNotNone(covers.fetch_cover("megadrive", "Streets of Rage 2 (Brazil)", "",
                                                self.cache, self.server))

    def test_not_a_png_is_not_kept(self):
        self.assertIsNone(covers.fetch_cover("megadrive", "Castle of Illusion Starring Mickey Mouse (USA)", "",
                                             self.cache, self.server))
        self.assertFalse(list(self.cache.glob("megadrive/*.png")))


if __name__ == "__main__":
    unittest.main()
