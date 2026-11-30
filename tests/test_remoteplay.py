# SPDX-License-Identifier: GPL-3.0-or-later
"""Big Remote Play inside the launcher. Hermetic: no real VPN command runs;
the privileged path is checked with a fake subprocess runner."""
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

TOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOP / "launcher"))

from bigforlinx_home import remote, remoteplay
from PySide6.QtCore import QCoreApplication

APP = QCoreApplication.instance() or QCoreApplication([])
# Big Remote Play's backend: the installed package, or a checkout next to this one
BRP_SRC = next((p for p in (Path("/usr/lib/big-remote-play"), TOP.parent / "big-remote-play" / "src")
                if (p / "big_remote_play").is_dir()), None)


class FakeRun:
    """Records commands. ``pkexec`` answers like PolicyKit without an agent
    (127, no output) unless ``polkit_allows`` (a Big ForlinxOS rule matched)."""

    def __init__(self, returncode=0, polkit_allows=False):
        self.calls = []
        self.returncode = returncode
        self.polkit_allows = polkit_allows

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw.get("input")))
        if argv[:1] == ["pkexec"] and not self.polkit_allows:
            return subprocess.CompletedProcess(argv, 127, "", "Error executing command as another user: Not authorized")
        return subprocess.CompletedProcess(argv, self.returncode, "out", "")

    def ran(self):
        """Commands that actually ran as root (pkexec authorized, or sudo)."""
        return [a for a, _ in self.calls if a[:1] == ["sudo"] or (a[:1] == ["pkexec"] and self.polkit_allows)]


class PrivilegedRunnerTests(unittest.TestCase):
    def test_ordinary_commands_run_as_they_are(self):
        run = FakeRun()
        r = remoteplay.PrivilegedRunner(run)(["tailscale", "status", "--json"])
        self.assertEqual((r.returncode, run.calls[0]), (0, (["tailscale", "status", "--json"], None)))

    def test_without_the_rule_it_needs_the_password_and_never_runs_without_it(self):
        run = FakeRun()
        pr = remoteplay.PrivilegedRunner(run)
        r = pr(["pkexec", "/usr/bin/tailscale", "set", "--operator=big"])
        self.assertEqual(r.returncode, remoteplay.NEEDS_PASSWORD)
        self.assertTrue(pr.asked)
        self.assertEqual(run.ran(), [])                        # PolicyKit refused; nothing ran as root
        self.assertEqual(run.calls[0][0][:2], ["pkexec", "--disable-internal-agent"])

    def test_with_the_rule_it_runs_without_a_password(self):
        run = FakeRun(polkit_allows=True)
        pr = remoteplay.PrivilegedRunner(run)
        r = pr(["pkexec", "/usr/bin/zerotier-cli", "-j", "listnetworks"])
        self.assertEqual((r.returncode, pr.asked), (0, False))
        self.assertEqual(run.calls, [(["pkexec", "--disable-internal-agent", "/usr/bin/zerotier-cli", "-j",
                                       "listnetworks"], None)])

    def test_a_command_failing_with_126_after_running_is_not_a_refusal(self):
        run = FakeRun(returncode=126, polkit_allows=True)        # ran, and printed something
        pr = remoteplay.PrivilegedRunner(run)
        r = pr(["pkexec", "/usr/bin/tailscale", "down"])
        self.assertEqual((r.returncode, pr.asked), (126, False))

    def test_with_the_password_it_goes_through_sudo_on_stdin(self):
        run = FakeRun()
        pr = remoteplay.PrivilegedRunner(run)
        pr.password = "s3cret pass"
        pr(["pkexec", "/usr/bin/zerotier-cli", "-j", "join", "8056c2e21c000001"])
        argv, stdin = run.calls[0]
        self.assertEqual(argv, ["sudo", "-S", "-k", "-p", "", "--", "/usr/bin/zerotier-cli", "-j", "join",
                                "8056c2e21c000001"])
        self.assertEqual(stdin, "s3cret pass\n")
        self.assertNotIn("s3cret pass", " ".join(argv))       # never in argv (/proc is readable)

    def test_other_programs_are_refused_even_with_the_password(self):
        run = FakeRun()
        pr = remoteplay.PrivilegedRunner(run)
        pr.password = "x"
        self.assertEqual(pr(["pkexec", "/usr/bin/bash", "-c", "id"]).returncode, 2)
        self.assertEqual(pr(["pkexec", "bash"]).returncode, 2)
        self.assertEqual(run.calls, [])                        # not even offered to PolicyKit


class FakeManager:
    """VPNAccountManager stand-in: start_service goes through the runner, as
    the real one does (pkexec helper)."""

    def __init__(self, runner):
        self.runner = runner
        self.zerotier_user_token_file = Path(tempfile.gettempdir()) / "no-such-zt-token-for-tests"

    def _run(self, argv, timeout=15.0):
        if argv[:2] == ["systemctl", "is-active"]:
            return remoteplay._Result(3, "", "")             # services are off
        return self.runner(argv, timeout=timeout)

    def start_service(self, unit):
        return self.runner(["pkexec", "/usr/share/big-remote-play/scripts/vpn-service-helper.sh", "start", unit])


def wait_idle(rp, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        APP.processEvents()
        if not rp.busy:
            return
        time.sleep(0.01)
    raise AssertionError("worker did not finish")


class RemotePlayTests(unittest.TestCase):
    def setUp(self):
        self.run = FakeRun()
        self.pr = remoteplay.PrivilegedRunner(self.run)
        backend = (SimpleNamespace(valid_zerotier_network_id=lambda v: len(v) == 16), None,
                   SimpleNamespace(encode=lambda t: [[True, False], [False, True]]))
        self.rp = remoteplay.RemotePlay(backend=backend, manager=FakeManager(self.pr), runner=self.pr,
                                        which=lambda name: None)

    def test_privileged_step_asks_password_then_runs_once_and_forgets_it(self):
        self.rp.tailscaleService(True)
        wait_idle(self.rp)
        self.assertTrue(self.rp.needsPassword)
        self.assertEqual(self.run.ran(), [])
        self.rp.retryWithPassword("pw")
        wait_idle(self.rp)
        self.assertFalse(self.rp.needsPassword)
        self.assertEqual(self.run.ran()[0][:6], ["sudo", "-S", "-k", "-p", "", "--"])
        self.assertIsNone(self.pr.password)                    # held only for that operation

    def test_cancel_drops_the_pending_action(self):
        self.rp.zerotierService(True)
        wait_idle(self.rp)
        self.rp.cancelPassword()
        self.assertFalse(self.rp.needsPassword)
        self.rp.retryWithPassword("pw")                        # nothing pending: nothing runs
        self.assertEqual(self.run.ran(), [])

    def test_invalid_network_id_never_reaches_a_command(self):
        got = []
        self.rp.message.connect(lambda k, t: got.append(k))
        self.rp.zerotierJoin("not-an-id")
        self.assertEqual(got, ["warn"])
        self.assertEqual(self.run.calls, [])


class ViewTests(unittest.TestCase):
    def test_tailscale_view(self):
        dev = SimpleNamespace(addresses=("100.64.0.7",), dns_name="console.tail.ts.net", name="console")
        peer = SimpleNamespace(name="pc", addresses=("100.64.0.2",), online=True, os="windows")
        st = SimpleNamespace(state=SimpleNamespace(value="connected"), network_name="tail",
                             account="me", auth_url="", self_device=dev, peers=(peer,))
        v = remoteplay.tailscale_view(st, True, True)
        self.assertEqual((v["state"], v["address"], v["peers"][0]["name"]), ("connected", "100.64.0.7", "pc"))
        self.assertEqual(remoteplay.tailscale_view(None, False, False)["state"], "missing")
        self.assertEqual(remoteplay.tailscale_view(None, True, False)["state"], "off")

    def test_pc_game_list_from_moonlight_cache(self):
        with tempfile.TemporaryDirectory() as t:
            conf = Path(t) / "Moonlight.conf"
            conf.write_text(
                "[hosts]\n1\\hostname=GAMEPC\n1\\localaddress=192.168.0.10\n1\\srvcert=@ByteArray(x)\n"
                "1\\apps\\size=3\n1\\apps\\1\\name=Desktop\n1\\apps\\1\\hidden=false\n"
                "1\\apps\\2\\name=Steam Big Picture\n1\\apps\\3\\name=Hidden Tool\n1\\apps\\3\\hidden=true\n")
            old = remote.CONF_CANDIDATES
            remote.CONF_CANDIDATES = (conf,)
            try:
                hosts = remote.paired_hosts()
            finally:
                remote.CONF_CANDIDATES = old
        self.assertEqual(hosts[0]["apps"], ["Desktop", "Steam Big Picture"])
        self.assertTrue(hosts[0]["paired"])


@unittest.skipUnless(BRP_SRC and shutil.which("zbarimg") and shutil.which("magick"),
                     "needs Big Remote Play's backend, zbarimg and ImageMagick")
class QrRoundTripTests(unittest.TestCase):
    def test_the_qr_on_screen_decodes_to_the_same_text(self):
        backend = remoteplay.load_backend(BRP_SRC)
        self.assertIsNotNone(backend)
        text = "https://login.tailscale.com/a/1a2b3c4d5e6f7"
        svg = remoteplay.qr_svg(backend[2].encode(text))
        with tempfile.TemporaryDirectory() as t:
            Path(t, "q.svg").write_text(svg)
            subprocess.run(["magick", "-density", "300", f"{t}/q.svg", f"{t}/q.png"], check=True,
                           capture_output=True)
            out = subprocess.run(["zbarimg", "-q", "--raw", f"{t}/q.png"], capture_output=True, text=True,
                                 check=False)
        self.assertEqual(out.stdout.strip(), text)


if __name__ == "__main__":
    unittest.main()
