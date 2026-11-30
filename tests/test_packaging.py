# SPDX-License-Identifier: GPL-3.0-or-later
"""Packages built from this tree stay in step with it."""
import re
import sys
import unittest
from pathlib import Path

TOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOP / "launcher"))
import bigforlinx_home


def field(pkgbuild: Path, name: str) -> str:
    m = re.search(rf"^{name}=['\"]?([^'\"\n]+)", pkgbuild.read_text(), re.MULTILINE)
    return m.group(1) if m else ""


class Packaging(unittest.TestCase):
    def test_launcher_package_version_matches_the_code(self):
        self.assertEqual(field(TOP / "packages/bigforlinx-home/PKGBUILD", "pkgver"), bigforlinx_home.__version__)

    def test_every_profile_package_built_here_is_in_the_build_list(self):
        built = set(re.search(r"ALL=\(([^)]*)\)", (TOP / "build/build-packages.sh").read_text()).group(1).split())
        ours = {p.name for p in (TOP / "packages").iterdir() if (p / "PKGBUILD").is_file()}
        self.assertEqual(ours - built, set())
        wanted = {ln.strip() for f in (TOP / "profiles").glob("*.packages")
                  for ln in f.read_text().splitlines() if ln.strip() and not ln.startswith("#")}
        self.assertTrue({"bigforlinx-home", "mangohud"} <= wanted)


if __name__ == "__main__":
    unittest.main()
