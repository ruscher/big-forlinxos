# SPDX-License-Identifier: GPL-3.0-or-later
"""First-run wizard and password changes.

The first password and the device name are set through
/usr/lib/bigforlinx/firstboot-helper (sudo without a password, only while the
first run is pending and no password exists). Changing the password later is
a normal "sudo" with the current password: nothing here can raise privileges
without it. Passwords travel on stdin, never on a command line.
"""
from __future__ import annotations

import getpass
import os
import re
import socket
import subprocess
from pathlib import Path

from PySide6.QtCore import Property, QCoreApplication, QObject, Signal, Slot

FLAG = Path("/var/lib/bigforlinx/firstboot")
HELPER = "/usr/lib/bigforlinx/firstboot-helper"
UNIX_CHKPWD = "/usr/bin/unix_chkpwd"
HOSTNAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
MIN_LEN, MAX_LEN = 8, 128


def tr(text: str) -> str:
    # pyside6-lupdate files module-level tr("...") calls under the empty context
    return QCoreApplication.translate("", text)


def password_problem(pw: str, confirm: str) -> str:
    """Return a user-facing problem with a new password, or '' when valid."""
    if len(pw) < MIN_LEN:
        return tr("Use at least 8 characters.")
    if len(pw) > MAX_LEN:
        return tr("Use at most 128 characters.")
    if any(ord(c) < 32 or ord(c) == 127 for c in pw):
        return tr("The password has an invalid character.")
    if pw != confirm:
        return tr("The passwords do not match.")
    return ""


def hostname_problem(name: str) -> str:
    if not HOSTNAME_RE.match(name):
        return tr("Use lowercase letters, digits and hyphens (up to 63), not starting or ending with a hyphen.")
    return ""


class FirstRun(QObject):
    changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        # BIGFORLINX_FIRSTRUN=1 shows the wizard without the flag (UI tests)
        self._preview = os.environ.get("BIGFORLINX_FIRSTRUN") == "1"
        self._done = False

    @Property(bool, notify=changed)
    def pending(self) -> bool:
        return not self._done and (self._preview or FLAG.exists())

    @Property(str, constant=True)
    def hostname(self) -> str:
        return socket.gethostname()

    @Property(int, constant=True)
    def minLength(self) -> int:
        return MIN_LEN

    def _helper(self, *args: str, stdin: str = "") -> str:
        if self._preview:
            return ""
        try:
            r = subprocess.run(["sudo", "-n", HELPER, *args], input=stdin, capture_output=True,
                               text=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired) as e:
            return str(e)
        return "" if r.returncode == 0 else (r.stderr.strip().removeprefix("firstboot-helper: ") or tr("Failed."))

    @Slot(str, str, result=str)
    def setPassword(self, pw: str, confirm: str) -> str:
        return password_problem(pw, confirm) or self._helper("set-password", stdin=pw + "\n")

    @Slot(str, result=str)
    def setHostname(self, name: str) -> str:
        name = name.strip().lower()
        if name == self.hostname:
            return ""
        return hostname_problem(name) or self._helper("set-hostname", name)

    @Slot(result=str)
    def finish(self) -> str:
        err = self._helper("finish")
        if not err:
            self._done = True
            self.changed.emit()
        return err

    @Slot(str, str, str, result=str)
    def changePassword(self, current: str, pw: str, confirm: str) -> str:
        """Change the password with the current one (sudo authenticates it)."""
        problem = password_problem(pw, confirm)
        if problem:
            return problem
        if pw == current:
            return tr("The new password must be different.")
        if self._preview:
            return ""
        user = getpass.getuser()
        try:
            # 1. Verify the current password with pam_unix's own helper. It only
            #    checks the caller's account and does not depend on sudoers: a
            #    NOPASSWD rule (development images) must never skip this check.
            r = subprocess.run([UNIX_CHKPWD, user, "nullok"], input=(current + "\0").encode(),
                               capture_output=True, timeout=30, check=False)
            if r.returncode != 0:
                return tr("The current password is wrong.")
            # 2. Authenticate sudo with it (-k: never a cached authentication;
            #    a no-op where sudo needs no password), 3. then change it.
            #    Separate calls: with NOPASSWD sudo would not consume the first
            #    stdin line and chpasswd would read the current password.
            r = subprocess.run(["sudo", "-S", "-k", "-p", "", "-v"], input=current + "\n",
                               capture_output=True, text=True, timeout=30, check=False)
            if r.returncode != 0:
                return tr("The current password is wrong.")
            r = subprocess.run(["sudo", "-n", "chpasswd"], input=f"{user}:{pw}\n",
                               capture_output=True, text=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired) as e:
            return str(e)
        return "" if r.returncode == 0 else (r.stderr.strip() or tr("Failed."))
