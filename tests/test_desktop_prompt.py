# SPDX-License-Identifier: GPL-3.0-or-later
"""Desktop mode offers the same organisation as the game mode, with the same
backend: Organise automatically sends the plan's ticked games, the review sends
exactly what was ticked, Cancel sends nothing. Widgets need a QApplication of
their own, so the check runs in a child process (offscreen)."""
import os
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path

LAUNCHER = Path(__file__).resolve().parents[1] / "launcher"

SCRIPT = textwrap.dedent('''
    import sys
    from unittest import mock
    sys.path.insert(0, sys.argv[1])
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    app = QApplication([])
    from bigforlinx_home import media_prompt

    org = {"plan": "/v/.bigforlinx/operations/x.json", "toMove": 1, "offered": 2, "organised": 0, "problems": 0,
           "root": "Jogos", "entries": [
               {"id": "e1", "title": "Sonic", "platform": "Mega Drive", "from": "D/Sonic.md",
                "to": "Jogos/Mega Drive/Sonic.md", "selected": True, "confidence": "high", "action": "move"},
               {"id": "p0", "title": "Double Dragon", "platform": "MAME", "from": "ddragon",
                "to": "Jogos/MAME/ddragon.zip", "selected": False, "confidence": "high", "action": "pack"}]}
    res = {"path": "/v", "total": 2, "organize": org}
    calls = []

    def run(label, review_ticks=None):
        p = media_prompt.DesktopPrompt.__new__(media_prompt.DesktopPrompt)
        p.monitor = mock.Mock()
        p.monitor.organizeVolume.side_effect = lambda *a: calls.append(("organize", a[2]))
        p.monitor.importVolume.side_effect = lambda *a: calls.append(("link",))
        p.busy, p.pending = None, [{"path": "/v", "writable": True}]
        p.ask = lambda: calls.append(("next",))
        p._wait = lambda *a, **k: None

        def exec_box(box):
            for b in box.buttons():
                if b.text() == label:
                    b.click()
                    return 0
            raise AssertionError("no button " + label)
        with mock.patch.object(QMessageBox, "exec", exec_box), \\
                mock.patch.object(QDialog, "exec", lambda d: QDialog.DialogCode.Accepted), \\
                mock.patch.object(media_prompt.DesktopPrompt, "_review",
                                  lambda self, o: review_ticks):
            return p._offer_organize(res, org)

    tr = media_prompt.tr
    assert run(tr("Organise automatically")) is True
    assert calls[-1] == ("organize", ["e1"]), calls
    assert run(tr("Review the games found"), ["p0"]) is True
    assert calls[-1] == ("organize", ["p0"]), calls
    assert run(tr("Play from the device")) is True and calls[-1] == ("link",), calls
    n = len(calls)
    assert run(tr("Cancel")) is True and calls[n:] == [("next",)], calls
    print("ok")
''')


class DesktopOrganise(unittest.TestCase):
    def test_same_choices_as_the_game_mode(self):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        r = subprocess.run([sys.executable, "-c", SCRIPT, str(LAUNCHER)], capture_output=True, text=True,
                           timeout=60, env=env, check=False)
        self.assertEqual(r.stdout.strip().splitlines()[-1:], ["ok"], r.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
