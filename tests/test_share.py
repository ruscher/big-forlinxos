# SPDX-License-Identifier: GPL-3.0-or-later
"""Share this console: Sunshine config, admin account, PIN prompt (fake Sunshine)."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import share
from PySide6.QtCore import QCoreApplication

APP = QCoreApplication.instance() or QCoreApplication([])


class FakeHost:
    """Big Remote Play's SunshineHost, used only for its web API (PINs,
    sessions). Starting and stopping is the user service's job: its start()
    would make Sunshine a child of the launcher (dies with the TV session) and
    its stop() falls back to 'pkill -x sunshine'."""

    def __init__(self, conf_dir):
        self.conf_dir, self.pins, self.pending = conf_dir, [], []
        self.process = None

    def start(self):
        raise AssertionError("Sunshine runs as the bigforlinx-share user service")

    def stop(self):
        raise AssertionError("stop() may pkill a server the launcher did not start")

    def is_running(self):      # like the real one: any sunshine counts - must not be used
        raise AssertionError("is_running() also sees servers the launcher did not start")

    def pending_pairings(self, auth):
        return [SimpleNamespace(pairing_id=p[0], name=p[1], address=p[2]) for p in self.pending], 200

    def send_pin(self, pin, auth=None, pairing_id=None, name=None):
        self.pins.append((pin, auth, pairing_id))
        return SimpleNamespace(ok=pin == "1234", status=200)

    closed = 0

    def close_app(self, auth=None):
        self.closed += 1
        return True


OTHER_SUNSHINE = []
UNIT = {"pid": 0}                                  # the fake bigforlinx-share.service


DEFAULT_SINK = "alsa_output.platform-hdmi-sound.stereo-fallback"


def fake_run(argv, **_k):
    if argv[:1] == ["pgrep"]:
        return subprocess.CompletedProcess(argv, 0 if OTHER_SUNSHINE else 1, "\n".join(OTHER_SUNSHINE), "")
    if argv[:1] == ["ip"]:
        out = [{"ifname": "lo", "addr_info": [{"local": "127.0.0.1"}]},
               {"ifname": "tailscale0", "addr_info": [{"local": "100.119.131.16"}]},
               {"ifname": "end0", "addr_info": [{"local": "192.168.0.155"}]},
               {"ifname": "docker0", "addr_info": [{"local": "172.17.0.1"}]},
               {"ifname": "wlan0", "flags": ["BROADCAST"], "addr_info": [{"local": "10.0.0.5"}]}]
        return subprocess.CompletedProcess(argv, 0, json.dumps(out), "")
    if argv[:2] == ["systemctl", "--user"]:
        verb = argv[2]
        if verb == "start":
            UNIT["pid"] = 31337
        elif verb == "stop":
            UNIT["pid"] = 0
        elif verb == "show":
            return subprocess.CompletedProcess(argv, 0, f"{UNIT['pid']}\n", "")
        return subprocess.CompletedProcess(argv, 0, "", "")
    if argv[:2] == ["pactl", "get-default-sink"]:
        return subprocess.CompletedProcess(argv, 0, f"{DEFAULT_SINK}\n", "")
    return subprocess.CompletedProcess(argv, 0, "", "")      # sunshine --creds


def wait(cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


class ConsoleShareTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "sunshine"
        self.calls = []
        UNIT["pid"] = 0

        def run(argv, **k):
            self.calls.append(argv)
            return fake_run(argv, **k)
        p = mock.patch.object(share.ConsoleShare, "_executable", staticmethod(lambda: "/usr/bin/sunshine"))
        p.start()
        self.addCleanup(p.stop)
        # never the real Sunshine of the machine running the tests
        self.app = {"running": None, "streaming": False}
        for name in ("app_running", "streaming"):
            q = mock.patch.object(share, name, lambda *_a, _n=name, **_k: self.app[_n.replace("app_", "")])
            q.start()
            self.addCleanup(q.stop)
        self.s = share.ConsoleShare(host_class=FakeHost, conf_dir=self.dir, run=run)
        self.toasts = []
        self.s.message.connect(lambda k, t: self.toasts.append(k))

    def tearDown(self):
        self.s._timer.stop()
        self.tmp.cleanup()

    def turn_on(self):
        self.s.setSharing(True)
        self.assertTrue(wait(lambda: self.s.running and not self.s.busy))

    def test_start_writes_board_config_and_private_account(self):
        self.turn_on()
        conf = (self.dir / "sunshine.conf").read_text()
        for line in ("encoder = software", "sw_preset = ultrafast", "upnp = disabled",
                     "origin_web_ui_allowed = pc", "hevc_mode = 1", "gamepad = x360"):
            self.assertIn(line, conf)
        helper = self.dir / "stream-display.sh"
        self.assertTrue(os.access(helper, os.X_OK))
        prep = json.loads(conf.split("global_prep_cmd = ", 1)[1].splitlines()[0])
        self.assertEqual(prep[0]["do"], f"{helper} do")      # 720p while a device watches
        apps = json.loads((self.dir / "apps.json").read_text())["apps"]
        self.assertEqual([a["name"] for a in apps], ["Desktop"])   # Big Remote Play asks for it
        cover = Path(apps[0]["image-path"])                          # Moonlight's tile: our picture
        self.assertTrue(cover.is_file() and cover.parent == self.dir and cover.name.startswith("bigforlinx-desktop-"))
        self.assertEqual(cover.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        api = self.dir / "api.json"
        self.assertEqual(stat.S_IMODE(api.stat().st_mode), 0o600)
        user, pw = json.loads(api.read_text()).values()
        creds = [c for c in self.calls if "--creds" in c]
        self.assertEqual(creds[0][-2:], [user, pw])
        self.assertGreaterEqual(len(pw), 24)
        self.assertEqual(self.s.addresses, ["192.168.0.155", "100.119.131.16"])
        self.assertEqual(self.toasts[-1], "ok")

    def test_sound_stays_on_the_tv(self):
        self.turn_on()
        conf = (self.dir / "sunshine.conf").read_text()
        self.assertIn(f"audio_sink = {DEFAULT_SINK}\n", conf)

    def test_sunshine_virtual_sink_is_not_the_tv(self):
        global DEFAULT_SINK
        old, DEFAULT_SINK = DEFAULT_SINK, "sink-sunshine-stereo"   # left over by a crash
        try:
            self.turn_on()
        finally:
            DEFAULT_SINK = old
        self.assertNotIn("audio_sink", (self.dir / "sunshine.conf").read_text())

    def test_account_created_once(self):
        self.turn_on()
        self.s.setSharing(False)
        self.assertTrue(wait(lambda: not self.s.running and not self.s.busy))
        self.turn_on()
        self.assertEqual(sum("--creds" in c for c in self.calls), 1)

    def test_waiting_device_opens_pin_prompt_once(self):
        self.turn_on()
        asked = []
        self.s.pinRequested.connect(lambda n, a: asked.append((n, a)))
        self.s._host.pending = [("a" * 32, "Pixel", "100.70.248.41")]
        self.s._poll()
        self.assertTrue(wait(lambda: asked))
        self.s._poll()
        wait(lambda: False, 0.2)
        self.assertEqual(asked, [("Pixel", "100.70.248.41")])

    def test_pin_sent_for_the_waiting_device(self):
        self.turn_on()
        self.s._host.pending = [("b" * 32, "Pixel", "x")]
        self.s._poll()
        self.assertTrue(wait(lambda: self.s.pending))
        self.s.sendPin("1234")
        self.assertTrue(wait(lambda: self.s._host.pins and not self.s.busy))
        pin, auth, pid = self.s._host.pins[0]
        self.assertEqual((pin, pid), ("1234", "b" * 32))
        self.assertEqual(auth[0], "bigforlinx")
        self.assertEqual(self.toasts[-1], "ok")

    def test_device_that_left_loses_its_controller(self):
        """Sunshine keeps the app and the controller of a device that left
        without quitting: after LEFT_GRACE with nobody streaming, the app is
        ended (Sunshine then removes the controller)."""
        self.turn_on()
        self.s._left.grace = 0.05
        self.app.update(running=True, streaming=True)          # watching
        for _ in range(3):
            self.poll_once()
        self.assertEqual(self.s._host.closed, 0)
        self.app["streaming"] = False                          # left
        self.poll_once()
        self.assertEqual(self.s._host.closed, 0)               # grace starts
        time.sleep(0.06)
        self.poll_once()
        self.assertEqual(self.s._host.closed, 1)
        self.assertEqual(self.toasts[-1], "info")

    def test_grace_starts_again_when_sharing_is_turned_back_on(self):
        """A grace period started before sharing was turned off must not end
        the app the next device opens (CodeRabbit, #6)."""
        self.turn_on()
        self.s._left.grace = 0.05
        self.app.update(running=True, streaming=False)
        self.poll_once()                                       # grace starts
        self.s.setSharing(False)
        self.assertTrue(wait(lambda: not self.s.running and not self.s.busy))
        time.sleep(0.06)                                       # it would have expired
        self.turn_on()
        self.assertEqual(self.s._left.grace, 0.05)
        self.poll_once()                                       # a fresh launch: grace again
        self.assertEqual(self.s._host.closed, 0)
        time.sleep(0.06)
        self.poll_once()
        self.assertEqual(self.s._host.closed, 1)

    def test_polls_do_not_pile_up_when_sunshine_is_slow(self):
        self.turn_on()
        gate = __import__("threading").Event()
        calls = []

        def slow(auth):
            calls.append(1)
            gate.wait(2)
            return [], 200
        self.s._host.pending_pairings = slow
        for _ in range(5):
            self.s._poll()
        gate.set()
        self.assertTrue(wait(lambda: not self.s._polling))
        self.assertEqual(len(calls), 1)

    def poll_once(self):
        self.s._poll()
        self.assertTrue(wait(lambda: not self.s._polling))
        APP.processEvents()

    def test_wrong_and_invalid_pin(self):
        self.turn_on()
        self.s.sendPin("12a4")
        self.assertEqual(self.toasts[-1], "error")
        self.assertEqual(self.s._host.pins, [])
        self.s.sendPin("9999")
        self.assertTrue(wait(lambda: self.s._host.pins and not self.s.busy))
        self.assertEqual(self.toasts[-1], "error")

    def test_runs_as_a_user_service(self):
        self.turn_on()
        self.assertIn(["systemctl", "--user", "start", share.UNIT], self.calls)
        self.assertIn("capture = kms\n", (self.dir / "sunshine.conf").read_text())  # cage and Xorg alike

    def test_sharing_outlives_the_launcher(self):
        # switching game <-> desktop mode closes the launcher: the stream stays
        self.turn_on()
        self.s.stop()
        self.assertNotIn(["systemctl", "--user", "stop", share.UNIT], self.calls)
        self.assertEqual(UNIT["pid"], 31337)

    def test_running_sharing_is_remembered_as_on(self):
        # Sunshine already up (left running by an earlier launcher) while the
        # setting said off: after the next reboot nobody could connect
        wanted = []
        self.s.wanted.connect(wanted.append)
        UNIT["pid"] = 31337
        self.s.refresh()
        self.assertTrue(wait(lambda: self.s.running and not self.s.busy))
        self.assertEqual(wanted, [True])
        self.s.refresh()                                   # still running: nothing new to record
        self.assertTrue(wait(lambda: not self.s.busy))
        self.assertEqual(wanted, [True])
        self.s.setSharing(False)
        self.assertTrue(wait(lambda: not self.s.running and not self.s.busy))
        self.assertEqual(wanted, [True, False])

    def test_turning_off_stops_the_service(self):
        self.turn_on()
        self.s.setSharing(False)
        self.assertTrue(wait(lambda: not self.s.running and not self.s.busy))
        self.assertIn(["systemctl", "--user", "stop", share.UNIT], self.calls)
        self.assertEqual(UNIT["pid"], 0)

    def test_never_touches_a_server_it_did_not_start(self):
        OTHER_SUNSHINE.append("4242")             # e.g. Big Remote Play's Sunshine
        self.addCleanup(OTHER_SUNSHINE.clear)
        self.s.refresh()
        self.assertTrue(wait(lambda: not self.s.busy))
        self.assertFalse(self.s.running)
        self.s.setSharing(True)
        self.assertTrue(wait(lambda: not self.s.busy and self.toasts))
        self.assertEqual(self.toasts[-1], "error")
        self.assertEqual(UNIT["pid"], 0)
        self.s.setSharing(False)
        self.assertTrue(wait(lambda: not self.s.busy))
        self.s.stop()
        self.assertFalse([c for c in self.calls if c[:1] == ["pkill"] or c[2:3] == ["stop"]])

    def test_without_sunshine(self):
        s = share.ConsoleShare(host_class=False, conf_dir=self.dir, run=fake_run)
        s.setSharing(True)
        self.assertFalse(s.running)


if __name__ == "__main__":
    unittest.main()


class LeftBehindTest(unittest.TestCase):
    def test_grace_and_reset(self):
        lb = share.LeftBehind(grace=20)
        self.assertFalse(lb.update(True, False, 0))        # launch: the session is on its way
        self.assertFalse(lb.update(True, True, 5))         # it came: nothing to do
        self.assertFalse(lb.update(True, False, 6))        # left
        self.assertFalse(lb.update(True, False, 25))       # 19 s: may come back
        self.assertTrue(lb.update(True, False, 26.5))      # 20.5 s: ended once
        self.assertFalse(lb.update(True, False, 27))
        self.assertFalse(lb.update(None, False, 100))      # Sunshine not answering: never
        self.assertFalse(lb.update(False, False, 200))     # nothing running

    def test_streaming_reads_the_control_socket(self):
        head = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid\n"
        with tempfile.TemporaryDirectory() as d:
            net = Path(d)
            (net / "udp").write_text(head + "  1: 00000000:14E9 00000000:0000 07 00000000:00000000 00:00000000 00000000  1000\n")
            self.assertFalse(share.streaming(47999, net))
            (net / "udp").write_text(head + "  9: 00000000:BB7F 00000000:0000 07 00000000:00000000 00:00000000 00000000  1000\n")
            self.assertTrue(share.streaming(47999, net))
            self.assertFalse(share.streaming(47999, net / "missing"))

    def test_app_running_from_serverinfo(self):
        import contextlib
        import io

        def opener(body):
            return lambda url, timeout: contextlib.nullcontext(io.BytesIO(body.encode()))
        busy = "<root><currentgame>239241496</currentgame><state>SUNSHINE_SERVER_BUSY</state></root>"
        free = "<root><currentgame>0</currentgame><state>SUNSHINE_SERVER_FREE</state></root>"
        self.assertTrue(share.app_running(opener=opener(busy)))
        self.assertFalse(share.app_running(opener=opener(free)))

        def down(url, timeout):
            raise OSError("refused")
        self.assertIsNone(share.app_running(opener=down))
