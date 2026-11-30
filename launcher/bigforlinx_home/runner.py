# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs games and applications on behalf of the launcher.

Only one foreground application runs at a time. While it runs the launcher
stops polling and rendering (the compositor shows the application on top),
and comes back when the application exits. Exit codes and run time are
recorded; a crashing app never takes the launcher down.
"""
from __future__ import annotations

import os
import shlex
import shutil
import signal
import sys
import time
from collections import deque

from PySide6.QtCore import (
    Property,
    QObject,
    QProcess,
    QProcessEnvironment,
    QTimer,
    Signal,
    Slot,
)

LOG_LINES = 300                       # the emulator output kept for the diagnosis
# set by /usr/bin/bigforlinx-home for the launcher process only
LAUNCHER_ONLY_ENV = ("MALLOC_ARENA_MAX", "QT_NO_XDG_DESKTOP_PORTAL")


class Runner(QObject):
    runningChanged = Signal()
    started = Signal(str)                 # label
    finished = Signal(str, int, float)    # label, exit code, seconds
    failed = Signal(str, str)             # label, reason

    def __init__(self, parent=None):
        super().__init__(parent)
        self._proc: QProcess | None = None
        self._label = ""
        self._context = ""
        self._t0 = 0.0
        self._quit_sent = False
        self._user_quit = False               # stop() was asked: the player left, not a failure
        self._log: deque[str] = deque(maxlen=LOG_LINES)
        self._partial = b""
        self._kill_timer = QTimer(self)
        self._kill_timer.setSingleShot(True)
        self._kill_timer.timeout.connect(self._force_kill)

    @Property(bool, notify=runningChanged)
    def running(self) -> bool:
        return self._proc is not None

    @Property(str, notify=runningChanged)
    def label(self) -> str:
        return self._label

    @property
    def context(self) -> str:
        return self._context

    @property
    def user_quit(self) -> bool:
        """The last program ended because the launcher asked it to (exit combo)."""
        return self._user_quit

    def log_tail(self) -> list[str]:
        """The last lines the last program printed (stdout and stderr)."""
        return list(self._log)

    @Slot(str, result=bool)
    def available(self, program: str) -> bool:
        return shutil.which(program) is not None

    def run(self, argv: list[str], label: str, context: str = "", env: dict[str, str] | None = None) -> bool:
        if self._proc is not None:
            self.failed.emit(label, "busy")
            return False
        if not argv or shutil.which(argv[0]) is None:
            self.failed.emit(label, "missing")
            return False
        proc = QProcess(self)
        penv = QProcessEnvironment.systemEnvironment()
        # launcher-only memory tuning (bigforlinx-home): games keep the defaults
        for k in LAUNCHER_ONLY_ENV:
            penv.remove(k)
        for k, v in (env or {}).items():
            penv.insert(k, v)
        proc.setProcessEnvironment(penv)
        proc.setProgram(argv[0])
        proc.setArguments(argv[1:])
        # kept for the diagnosis and still copied to the session log
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.readyReadStandardOutput.connect(self._on_output)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_error)
        self._proc, self._label, self._context, self._t0 = proc, label, context, time.time()
        self._quit_sent = False
        self._user_quit = False
        self._log.clear()
        self._partial = b""
        print(f"[runner] start: {shlex.join(argv)}", flush=True)
        proc.start()
        self.runningChanged.emit()
        self.started.emit(label)
        return True

    @Slot(str, str, result=bool)
    def runCommand(self, command: str, label: str) -> bool:
        return self.run(shlex.split(command), label)

    @Slot()
    def stop(self) -> None:
        """Ask the foreground app to quit, gently first.

        RetroArch ignores SIGTERM while a core runs; its stdin command QUIT
        (stdin_cmd_enable, /usr/share/bigforlinx/retroarch/bigforlinx.cfg)
        closes it cleanly in ~0.5 s, saving SRAM and memory cards. Others get
        SIGTERM. Whatever is still alive is killed 5 s later."""
        if self._proc is None:
            return
        self._user_quit = True
        if os.path.basename(self._proc.program()) == "retroarch" and not self._quit_sent:
            self._quit_sent = True
            self._proc.write(b"QUIT\n")
            QTimer.singleShot(3000, self._terminate)
            return
        self._terminate()

    def _terminate(self) -> None:
        if self._proc is None:
            return
        pid = self._proc.processId()
        if pid > 0:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        self._kill_timer.start(5000)

    def _force_kill(self) -> None:
        if self._proc is not None:
            self._proc.kill()

    def _on_error(self, err) -> None:
        if err == QProcess.ProcessError.FailedToStart and self._proc is not None:
            label = self._label
            self._cleanup()
            self.failed.emit(label, "failed-to-start")

    def _on_output(self) -> None:
        if self._proc is None:
            return
        data = self._partial + bytes(self._proc.readAllStandardOutput())
        *lines, self._partial = data.split(b"\n")
        if len(self._partial) > 8192:         # a line without end: keep it anyway
            lines.append(self._partial)
            self._partial = b""
        for raw in lines:
            line = raw.decode("utf-8", "replace").rstrip("\r")
            self._log.append(line)
            try:
                sys.stdout.write(line + "\n")
            except (OSError, ValueError):
                pass
        sys.stdout.flush()

    def _on_finished(self, code: int, status) -> None:
        self._on_output()
        label, secs = self._label, time.time() - self._t0
        crashed = status == QProcess.ExitStatus.CrashExit
        print(f"[runner] exit: {label} code={code} crashed={crashed} {secs:.0f}s", flush=True)
        self._cleanup()
        self.finished.emit(label, -1 if crashed else code, secs)

    def _cleanup(self) -> None:
        self._kill_timer.stop()
        if self._proc is not None:
            self._proc.deleteLater()
        self._proc = None
        self._label = ""
        self.runningChanged.emit()
