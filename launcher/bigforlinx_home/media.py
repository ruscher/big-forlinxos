# SPDX-License-Identifier: GPL-3.0-or-later
"""Storage devices plugged in by the user (USB drives, HDDs/SSDs, SD cards).

media-mount (root, started by udev) only mounts them at /run/media/<user>/<name>.
Nothing is searched automatically: MediaMonitor notices the new volume and the
interface asks whether to look for games on it. Only a "yes" runs
bigforlinx-import-games, as the user, in link mode (nothing is copied).
"""
from __future__ import annotations

import getpass
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QCoreApplication,
    QFileSystemWatcher,
    QObject,
    QProcess,
    QTimer,
    Signal,
    Slot,
)

from . import mamedb, systems

# BIGFORLINX_MEDIA_ROOT: tests point it at a sandbox (never the host mounts)
MEDIA_ROOT = Path(os.environ.get("BIGFORLINX_MEDIA_ROOT") or Path("/run/media") / getpass.getuser())
IMPORTER = "bigforlinx-import-games"
PLATFORM_NAMES = {p.id: p.name for p in systems.PLATFORMS}


def tr(text: str) -> str:
    return QCoreApplication.translate("Media", text)


@dataclass
class Volume:
    path: str
    name: str          # what the user reads: "SanDisk Cruzer (16 GB)"
    size: int
    device: str

    def as_map(self) -> dict:
        return {"path": self.path, "name": self.name, "size": human_size(self.size), "device": self.device}


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") or n >= 10 else f"{n:.1f} {unit}"
        n /= 1000
    return ""


def _unescape(field: str) -> str:
    """Mount points in /proc/self/mountinfo escape spaces as \\040."""
    return field.encode().decode("unicode_escape") if "\\" in field else field


def _device_label(device: str) -> str:
    """'SanDisk Cruzer Blade' for /dev/sda1, 'SD SC64G' for an SD card."""
    disk = Path("/sys/class/block") / Path(device).name
    if (disk / "partition").exists():
        disk = disk.resolve().parent
    dev = disk / "device"
    parts = []
    for f in ("vendor", "model", "name"):
        try:
            v = (dev / f).read_text().strip()
        except OSError:
            continue
        if v and v.lower() not in ("generic", "usb", "ata") and v not in parts:
            parts.append(v)
    return " ".join(parts)


def volumes(root: Path = MEDIA_ROOT) -> list[Volume]:
    found = []
    try:
        lines = Path("/proc/self/mountinfo").read_text().splitlines()
    except OSError:
        return found
    for line in lines:
        f = line.split()
        sep = f.index("-")
        mp, device = _unescape(f[4]), f[sep + 2]
        if not mp.startswith(str(root) + "/"):
            continue
        try:
            st = os.statvfs(mp)
            size = st.f_blocks * st.f_frsize
        except OSError:
            continue
        label = Path(mp).name
        model = _device_label(device)
        name = f"{model} ({label})" if model and model != label else label
        found.append(Volume(mp, name, size, device))
    return found


def search_roots(path: str) -> tuple[list[str], bool]:
    """Games/ or ROMs/ at the top of the volume when present (organised by the
    user: every heuristic allowed); otherwise the whole volume, strict."""
    try:
        top = [e for e in os.scandir(path) if e.is_dir(follow_symlinks=False)]
    except OSError:
        return [path], True
    chosen = [e.path for e in top if e.name.lower() in ("games", "roms", "jogos")]
    return (sorted(chosen), False) if chosen else ([path], True)


def summarize(report: dict) -> dict:
    counts: dict[str, int] = {}
    for g in report.get("games", []):
        counts[g["platform"]] = counts.get(g["platform"], 0) + 1
    per = sorted(({"name": PLATFORM_NAMES.get(k, k), "count": v} for k, v in counts.items()),
                 key=lambda x: (-x["count"], x["name"]))
    unsupported = [{"title": u.get("title") or Path(u["source"]).stem, "reason": mamedb.reason_text(u["reason"])}
                   for u in report.get("unsupported", [])]
    missing = sorted({g["note"].split(":", 1)[1] for g in report.get("games", [])
                      if g.get("note", "").startswith("needs-parent:")})
    return {"total": sum(counts.values()), "platforms": per, "unknown": len(report.get("unknown", [])),
            "unsupported": unsupported, "missingParents": missing}


class MediaMonitor(QObject):
    """Notices volumes mounted under MEDIA_ROOT and imports on request."""
    volumeAdded = Signal("QVariantMap")
    volumeRemoved = Signal(str)
    importFinished = Signal("QVariantMap")
    busyChanged = Signal()

    def __init__(self, parent: QObject | None = None, startup_delay_ms: int = 2500) -> None:
        super().__init__(parent)
        self._known: dict[str, Volume] = {}
        self._proc: QProcess | None = None
        self._busy_path = ""
        self._refresh_later = QTimer(self, singleShot=True, interval=1200)
        self._refresh_later.timeout.connect(self.refresh)
        self._watcher = QFileSystemWatcher(self)
        self._watcher.directoryChanged.connect(lambda _: self._refresh_later.start())
        # the directory is created at boot (tmpfiles.d); poll as a fallback
        self._poll = QTimer(self, interval=5000)
        self._poll.timeout.connect(self.refresh)
        self._poll.start()
        # volumes already present when the interface starts were plugged in too
        QTimer.singleShot(startup_delay_ms, self.refresh)
        if os.environ.get("BIGFORLINX_MEDIA_PREVIEW") == "1":   # UI tests / screenshots
            QTimer.singleShot(300, lambda: self.volumeAdded.emit(
                {"path": "/preview", "name": "SanDisk Cruzer Blade (DAC2-06CE)", "size": "16 GB", "device": ""}))

    @Property(bool, notify=busyChanged)
    def busy(self) -> bool:
        return self._proc is not None

    @Slot()
    def refresh(self) -> None:
        if MEDIA_ROOT.is_dir() and str(MEDIA_ROOT) not in self._watcher.directories():
            self._watcher.addPath(str(MEDIA_ROOT))
        current = {v.path: v for v in volumes()}
        for path in [p for p in self._known if p not in current]:
            del self._known[path]
            self.volumeRemoved.emit(path)
        for path, vol in current.items():
            if path not in self._known:
                self._known[path] = vol
                self.volumeAdded.emit(vol.as_map())

    @Slot(str)
    def importVolume(self, path: str) -> None:
        if self._proc is not None or shutil.which(IMPORTER) is None and not os.path.exists(f"/usr/bin/{IMPORTER}"):
            if self._proc is None:
                self.importFinished.emit({"path": path, "error": tr("The game import tool is not installed.")})
            return
        roots, strict = search_roots(path)
        args = ["--mode", "link", "--json", *(["--strict"] if strict else []), *roots]
        proc = QProcess(self)
        proc.setProgram(IMPORTER)
        proc.setArguments(args)
        proc.finished.connect(lambda code, _status, p=proc, vol=path: self._done(p, vol, code))
        self._proc, self._busy_path = proc, path
        self.busyChanged.emit()
        proc.start()

    def _done(self, proc: QProcess, path: str, code: int) -> None:
        out = bytes(proc.readAllStandardOutput()).decode("utf-8", "replace")
        err = bytes(proc.readAllStandardError()).decode("utf-8", "replace").strip()
        self._proc = None
        self.busyChanged.emit()
        result: dict = {"path": path, "name": self._known[path].name if path in self._known else Path(path).name}
        start = out.find("{")
        try:
            report = json.loads(out[start:out.rfind("}") + 1]) if start >= 0 else {}
        except ValueError:
            report = {}
        result.update(summarize(report))
        if code not in (0, 1) and not report:
            result["error"] = err.splitlines()[-1] if err else tr("The search failed.")
        self.importFinished.emit(result)
        proc.deleteLater()
