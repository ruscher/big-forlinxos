# SPDX-License-Identifier: GPL-3.0-or-later
"""Storage devices plugged in by the user (USB drives, HDDs/SSDs, SD cards).

media-mount (root, started by udev) only mounts them at /run/media/<user>/<name>.
Nothing is searched automatically: MediaMonitor notices the new volume and the
interface asks whether to look for games on it. Only a "yes" runs
bigforlinx-import-games, as the user, in link mode (nothing is copied).
"""
from __future__ import annotations

import fcntl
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
    QLocale,
    QObject,
    QProcess,
    QTimer,
    Signal,
    Slot,
)

from . import importer, organizer, reasons, systems
from .library import GAMES_DIR
from .organizer import DEFAULT_ROOT, game_root

# BIGFORLINX_MEDIA_ROOT: tests point it at a sandbox (never the host mounts)
MEDIA_ROOT = Path(os.environ.get("BIGFORLINX_MEDIA_ROOT") or Path("/run/media") / getpass.getuser())
IMPORTER = "bigforlinx-import-games"
ORGANIZER = "bigforlinx-game-library"
# Which mounts were already offered to the user, shared by the game-mode
# launcher and the desktop prompt: a session switch restarts the launcher, and
# the same drive must not be asked about again (tmpfs: forgotten at boot).
RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "bigforlinx"
OFFERED_FILE = RUNTIME_DIR / "media-offered"
PLATFORM_NAMES = {p.id: p.name for p in systems.PLATFORMS}


def tr(text: str) -> str:
    # pyside6-lupdate files module-level tr("...") calls under the empty context
    return QCoreApplication.translate("", text)


@dataclass
class Volume:
    path: str
    name: str          # what the user reads: "SanDisk Cruzer (16 GB)"
    size: int
    device: str
    mount_id: str = ""  # the kernel's id of this mount: same in every process, new on every plug-in

    @property
    def offer_key(self) -> str:
        return f"{self.mount_id}|{self.device}|{self.path}"

    def as_map(self) -> dict:
        root, missing = folder_layout(self.path)
        return {"path": self.path, "name": self.name, "size": human_size(self.size), "device": self.device,
                "writable": os.access(self.path, os.W_OK), "folderRoot": root, "missingFolders": len(missing),
                # an organisation cut short (device pulled out, power cut): finish it
                "interrupted": [str(p) for p in organizer.interrupted(Path(self.path))]}


def human_size(n: int, decimal_point: str | None = None) -> str:
    """'16 GB', '1,2 GB' (decimal separator of the system language)."""
    if decimal_point is None:
        decimal_point = QLocale().decimalPoint() or "."
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            text = f"{n:.0f} {unit}" if unit in ("B", "KB") or n >= 10 else f"{n:.1f} {unit}"
            return text.replace(".", decimal_point)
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
        found.append(Volume(mp, name, size, device, f[0]))
    return found


def folder_layout(path: str) -> tuple[str, list[systems.Platform]]:
    """(the games folder on the device, or "Jogos" when there is none; the
    consoles that have no folder of their own in it yet)."""
    root = game_root(path)
    have: set[str] = set()
    if root:
        try:
            for e in os.scandir(Path(path, root)):
                if e.is_dir(follow_symlinks=False):
                    pid = importer.FOLDER_TO_PLATFORM.get(importer._norm(e.name))
                    if pid:
                        have.add(pid)
        except OSError:
            pass
    return root or DEFAULT_ROOT, [p for p in systems.PLATFORMS if p.id not in have]


def create_folders(path: str) -> tuple[int, str]:
    """One folder per console in the device's games folder (created when
    missing), and a LEIA-ME.txt listing what goes in each. Nothing else on
    the device changes. Returns (folders created, error message)."""
    root_name, missing = folder_layout(path)
    root = Path(path, root_name)
    made = 0
    try:
        root.mkdir(exist_ok=True)
        for plat in missing:
            (root / plat.device_folder).mkdir(exist_ok=True)
            made += 1
        lines = [tr("Big ForlinxOS: put each game in its console's folder, then plug the device "
                    "into the board and choose “Look for games”."), "",
                 tr("Games in a folder that is not a console's are searched for too, but a console "
                    "folder is always right: its games are found even when their files carry no "
                    "signature."), ""]
        for plat in systems.PLATFORMS:
            exts = " ".join(sorted(set(plat.extensions) | ({".zip"} if plat.id in systems.ARCHIVE_PLATFORMS else set())))
            bios = ", ".join(n for n, _ in plat.bios)
            lines.append(f"{plat.device_folder}/  —  {plat.name}: {exts}"
                         + (f"   (BIOS: {bios})" if bios else ""))
        (root / tr("README.txt")).write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    except OSError as e:
        return made, tr("Could not create the folders: %1").replace("%1", e.strerror or str(e))
    return made, ""


def search_roots(path: str) -> tuple[list[str], bool]:
    """Always the whole volume, strict (signatures, no size guesses).

    Games are kept anywhere - Downloads/, Backup/, the top level - even when a
    Jogos/ folder exists, so it never narrows the search. A console folder on
    the way still decides for its files: the importer reads every file's own
    path, so Jogos/Atari 2600/River.bin is found by its folder as before."""
    return [path], True


def claim_offer(key: str, offered_file: Path | None = None) -> bool:
    """True the first time a mount is offered (this process gets to ask);
    False when another launcher or the desktop prompt already did."""
    f = offered_file or OFFERED_FILE
    try:
        f.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with f.open("a+") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            fh.seek(0)
            if key in fh.read().splitlines():
                return False
            fh.write(key + "\n")
            return True
    except OSError:
        return True                            # no runtime dir: asking twice beats never asking


def summarize(report: dict) -> dict:
    counts: dict[str, int] = {}
    for g in report.get("games", []):
        counts[g["platform"]] = counts.get(g["platform"], 0) + 1
    per = sorted(({"name": PLATFORM_NAMES.get(k, k), "count": v} for k, v in counts.items()),
                 key=lambda x: (-x["count"], x["name"]))
    unsupported = [{"title": u.get("title") or Path(u["source"]).stem,
                    "reason": reasons.reason_text(u["reason"], PLATFORM_NAMES),
                    "damaged": reasons.is_damaged(u["reason"])}
                   for u in report.get("unsupported", [])]
    # broken files first: they are the ones the user can act on
    unsupported.sort(key=lambda u: not u["damaged"])
    missing = sorted({g["note"].split(":", 1)[1] for g in report.get("games", [])
                      if g.get("note", "").startswith("needs-parent:")})
    total_bytes = int(report.get("bytes", 0))
    return {"total": sum(counts.values()), "platforms": per, "unknown": len(report.get("unknown", [])),
            "unsupported": unsupported, "damaged": sum(u["damaged"] for u in unsupported),
            "missingParents": missing,
            "bytes": total_bytes, "sizeText": human_size(total_bytes)}


def _json(out: str) -> dict:
    start = out.find("{")
    try:
        data = json.loads(out[start:out.rfind("}") + 1]) if start >= 0 else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def organize_summary(manifest: dict) -> dict:
    """What the interface shows of an organisation plan (every game, not the
    first few: the review lists them all)."""
    entries = []
    for e in manifest.get("entries", []):
        if e.get("action") not in ("move", "pack"):
            continue
        moves = e.get("moves") or [{}]
        entries.append({"id": e["id"], "title": e["title"], "platform": PLATFORM_NAMES.get(e["platform"], e["platform"]),
                        "from": moves[0].get("src", ""), "to": moves[0].get("dst", ""),
                        "selected": bool(e.get("selected")), "confidence": e.get("confidence", ""),
                        "action": e.get("action", "move"),
                        "size": human_size(int(e.get("size", 0)))})
    counts = manifest.get("counts", {})
    return {"plan": manifest.get("plan", ""), "entries": entries,
            "toMove": sum(e["selected"] for e in entries), "offered": len(entries),
            "organised": int(counts.get("organised", 0)), "duplicates": int(counts.get("duplicate", 0)),
            "problems": int(counts.get("incompatible", 0)) + int(counts.get("damaged", 0)),
            "unknown": int(counts.get("unknown", 0)), "root": manifest.get("root", DEFAULT_ROOT)}


def free_bytes(path: Path = GAMES_DIR) -> int:
    try:
        st = os.statvfs(path if path.exists() else path.parent)
        return st.f_bavail * st.f_frsize
    except OSError:
        return 0


def prune_links(games: Path = GAMES_DIR, media_root: Path = MEDIA_ROOT) -> int:
    """Delete library links into a storage device that is no longer there.
    Copied games (real files) are never touched. Returns how many went."""
    prefix = str(media_root) + "/"
    return importer.clean_library(games, lambda p, t: t.startswith(prefix) and not os.path.exists(p))


def linked_volumes(games: Path = GAMES_DIR, media_root: Path = MEDIA_ROOT) -> set[str]:
    """The storage devices whose games are in the library (as links into them)."""
    prefix = str(media_root) + "/"
    found: set[str] = set()
    if not games.is_dir():
        return found
    for dirpath, dirnames, filenames in os.walk(games):
        for name in filenames + dirnames:
            p = Path(dirpath, name)
            if p.is_symlink():
                target = os.readlink(p)
                if target.startswith(prefix):
                    found.add(prefix + target[len(prefix):].split("/", 1)[0])
    return found


class MediaMonitor(QObject):
    """Notices volumes mounted under MEDIA_ROOT, removes the library links of
    volumes that are gone, and on request scans a volume (read-only) and then
    files its games - as links, or as copies in the internal memory."""
    volumeAdded = Signal("QVariantMap")
    volumeRemoved = Signal(str)
    scanFinished = Signal("QVariantMap")      # what was found + free space
    importProgress = Signal(str, int)         # path, percent (copies)
    importFinished = Signal("QVariantMap")
    libraryPruned = Signal(int)
    foldersCreated = Signal("QVariantMap")    # path, created, root, error
    trashFinished = Signal("QVariantMap")     # path, trashed, error
    organizeProgress = Signal(str, int, int, str)   # path, done, total, current game
    organizeFinished = Signal("QVariantMap")  # path, done, skipped, failed, plan, error (+ library summary)
    undoFinished = Signal("QVariantMap")      # path, undone, kept, error
    devicesRescanned = Signal(int)            # Settings > Rescan: devices searched again
    busyChanged = Signal()

    def __init__(self, parent: QObject | None = None, startup_delay_ms: int = 2500) -> None:
        super().__init__(parent)
        self._known: dict[str, Volume] = {}
        self._plans: dict[str, str] = {}       # the last plan the user saw, per device
        self._rescan_queue: list[str] = []      # Settings > Rescan: devices still to search
        self._rescan_count = 0
        self._proc: QProcess | None = None
        self._first_refresh = True
        self._refresh_later = QTimer(self, singleShot=True, interval=1200)
        self._refresh_later.timeout.connect(self.refresh)
        self._watcher = QFileSystemWatcher(self)
        self._watcher.directoryChanged.connect(lambda _: self._refresh_later.start())
        # the directory is created at boot (tmpfiles.d); poll as a fallback
        self._poll = QTimer(self, interval=5000)
        self._poll.timeout.connect(self.refresh)
        self._poll.start()
        # volumes already present when the interface starts were plugged in
        # too; links into volumes removed while it was not running go away
        QTimer.singleShot(startup_delay_ms, self.refresh)
        if os.environ.get("BIGFORLINX_MEDIA_PREVIEW") == "1":   # UI tests / screenshots
            QTimer.singleShot(300, lambda: self.volumeAdded.emit(
                {"path": "/preview", "name": "SanDisk Cruzer Blade (DAC2-06CE)", "size": "16 GB", "device": "",
                 "writable": True, "folderRoot": DEFAULT_ROOT, "missingFolders": len(systems.PLATFORMS)}))

    @Property(bool, notify=busyChanged)
    def busy(self) -> bool:
        return self._proc is not None

    @Slot()
    def refresh(self) -> None:
        if MEDIA_ROOT.is_dir() and str(MEDIA_ROOT) not in self._watcher.directories():
            self._watcher.addPath(str(MEDIA_ROOT))
        current = {v.path: v for v in volumes()}
        gone = [p for p in self._known if p not in current]
        for path in gone:
            del self._known[path]
            self.volumeRemoved.emit(path)
        if gone or self._first_refresh:        # the first run catches removals while off
            self._first_refresh = False
            n = prune_links()
            if n:
                self.libraryPruned.emit(n)
        for path, vol in current.items():
            if path not in self._known:
                self._known[path] = vol
                if claim_offer(vol.offer_key):
                    self.volumeAdded.emit(vol.as_map())

    def _run(self, path: str, args: list[str], on_done, tool: str = IMPORTER) -> bool:
        if self._proc is not None:
            return False
        if shutil.which(tool) is None:
            on_done(path, -1, "", tr("The game import tool is not installed."))
            return False
        proc = QProcess(self)
        program, args = tool, list(args)
        # a search reads the whole drive: lowest CPU and disk priority, so a
        # game (or the menu) keeps its share while it runs
        if shutil.which("ionice"):
            program, args = "ionice", ["-c", "2", "-n", "7", "nice", "-n", "10", tool, *args]
        proc.setProgram(program)
        proc.setArguments(args)
        proc.readyReadStandardError.connect(lambda p=proc, v=path: self._stderr(p, v))
        proc.finished.connect(lambda code, _status, p=proc, v=path: self._finish(p, v, code, on_done))
        self._proc, self._stderr_text = proc, ""
        self.busyChanged.emit()
        proc.start()
        return True

    def _stderr(self, proc: QProcess, path: str) -> None:
        for line in bytes(proc.readAllStandardError()).decode("utf-8", "replace").splitlines():
            if line.startswith("PROGRESS "):
                # "PROGRESS done total" (copies) or "PROGRESS i total<TAB>title<TAB>platform" (organising)
                head, *extra = line.split("\t")
                try:
                    _, done, total = head.split()
                    done_n, total_n = int(done), int(total)
                except ValueError:
                    continue
                self.importProgress.emit(path, min(100, done_n * 100 // max(1, total_n)))
                if extra:
                    self.organizeProgress.emit(path, done_n, total_n, extra[0])
            elif line.strip():
                self._stderr_text = line.strip()

    def _finish(self, proc: QProcess, path: str, code: int, on_done) -> None:
        out = bytes(proc.readAllStandardOutput()).decode("utf-8", "replace")
        self._proc = None
        self.busyChanged.emit()
        proc.deleteLater()
        on_done(path, code, out, self._stderr_text)

    def _result(self, path: str, code: int, out: str, err: str) -> dict:
        result: dict = {"path": path, "name": self._known[path].name if path in self._known else Path(path).name}
        start = out.find("{")
        try:
            report = json.loads(out[start:out.rfind("}") + 1]) if start >= 0 else {}
        except ValueError:
            report = {}
        result.update(summarize(report))
        if code not in (0, 1) and not report:
            result["error"] = err or tr("The search failed.")
        return result

    @Slot(str)
    def scanVolume(self, path: str) -> None:
        """Step 1: find the games, change nothing."""
        if path == "/preview":                  # BIGFORLINX_MEDIA_PREVIEW (UI tests)
            QTimer.singleShot(200, lambda: self.scanFinished.emit({
                "path": path, "name": "SanDisk Cruzer Blade (DAC2-06CE)", "total": 2, "bytes": 1_200_000_000,
                "sizeText": "1.2 GB", "free": 5_400_000_000, "freeText": "5.4 GB", "canCopy": True,
                "platforms": [{"name": "MAME (Arcade)", "count": 2}], "unknown": 0, "missingParents": [],
                "damaged": 1, "organize": {
                    "plan": "/preview/.bigforlinx/operations/preview.json", "toMove": 2, "offered": 3,
                    "organised": 4, "duplicates": 0, "problems": 2, "unknown": 7, "root": DEFAULT_ROOT,
                    "entries": [
                        {"id": "e1", "title": "Sonic the Hedgehog", "platform": "Mega Drive / Genesis",
                         "from": "Downloads/Sonic.md", "to": "Jogos/Mega Drive/Sonic.md", "selected": True,
                         "confidence": "high", "size": "512 KB"},
                        {"id": "e2", "title": "Tekken 3", "platform": "PlayStation",
                         "from": "Backup/Tekken 3", "to": "Jogos/PlayStation/Tekken 3", "selected": True,
                         "confidence": "high", "size": "480 MB"},
                        {"id": "d0", "title": "Prince of Persia", "platform": "MS-DOS",
                         "from": "PRINCE", "to": "Jogos/MS-DOS/PRINCE", "selected": False,
                         "confidence": "medium", "size": "1.2 MB"}]},
                "unsupported": [
                    {"title": "F-Zero AX Monster Ride", "reason": reasons.reason_text("corrupt"), "damaged": True},
                    {"title": "World Poker Tour v14.00", "reason": reasons.reason_text("mechanical"), "damaged": False}]}))
            return
        roots, strict = search_roots(path)
        self._run(path, ["--dry-run", "--json", "--volume", path, *(["--strict"] if strict else []), *roots],
                  lambda p, c, o, e: self._scanned(p, c, o, e))

    def _scanned(self, path: str, code: int, out: str, err: str) -> None:
        res = self._result(path, code, out, err)
        free = free_bytes()
        res.update({"free": free, "freeText": human_size(free),
                    # keep a margin: never fill the system storage to the brim
                    "canCopy": res.get("total", 0) > 0 and res.get("bytes", 0) + 512 * 1024 ** 2 < free})
        if res.get("total") and os.access(path, os.W_OK) and shutil.which(ORGANIZER):
            # step 1b: the plan for organising them on the device itself
            self._run(path, ["scan", path], lambda p, c, o, e, r=res: self._planned(p, c, o, e, r), ORGANIZER)
            return
        self.scanFinished.emit(res)

    def _planned(self, path: str, code: int, out: str, err: str, res: dict) -> None:
        res["organize"] = organize_summary(_json(out)) if code == 0 else {}
        if res["organize"].get("plan"):
            self._plans[path] = res["organize"]["plan"]
        self.scanFinished.emit(res)

    @Slot(str, str, "QStringList")
    def organizeVolume(self, path: str, plan: str, ids: list) -> None:
        """Move the approved games into the device's console folders (exactly
        the plan the user saw), then add them to the library from there."""
        if path == "/preview":
            QTimer.singleShot(300, lambda: self.organizeFinished.emit({"path": path, "done": len(ids), "skipped": 0,
                                                                       "failed": 0, "plan": plan, "error": ""}))
            return
        # no ids: an interrupted plan resumes with the selection it was approved with
        args = ["--progress", "apply", path, plan, *(["--only", ",".join(ids)] if ids else [])]
        self._run(path, args, lambda p, c, o, e, pl=plan: self._organized(p, c, o, e, pl), ORGANIZER)

    def _organized(self, path: str, code: int, out: str, err: str, plan: str) -> None:
        stats = _json(out)
        res = {"path": path, "plan": plan, "done": int(stats.get("done", 0)), "skipped": int(stats.get("skipped", 0)),
               "failed": int(stats.get("failed", 0)), "error": "" if code == 0 else (err or tr("The search failed."))}
        # the moved games are linked into the library from their new place
        if not self._link_after(path, lambda link: self.organizeFinished.emit({**res, "library": link})):
            self.organizeFinished.emit(res)

    @Slot(str, str)
    def undoOrganize(self, path: str, plan: str) -> None:
        if path == "/preview":
            QTimer.singleShot(300, lambda: self.undoFinished.emit({"path": path, "undone": 1, "kept": 0, "error": ""}))
            return
        self._run(path, ["undo", path, plan], lambda p, c, o, e: self._undone(p, c, o, e), ORGANIZER)

    def _undone(self, path: str, code: int, out: str, err: str) -> None:
        stats = _json(out)
        res = {"path": path, "undone": int(stats.get("undone", 0)), "kept": int(stats.get("kept", 0)),
               "error": "" if code == 0 else (err or tr("The search failed."))}
        if not self._link_after(path, lambda _link: self.undoFinished.emit(res)):
            self.undoFinished.emit(res)

    @Slot()
    def rescanDevices(self) -> None:
        """Settings > Rescan game library: a device whose games are in the
        library is searched again (games copied there since it was plugged in
        - a download, a copy over the network - get their links); a device
        never imported is asked about again (the storage prompt), never
        imported unasked. devicesRescanned(searched) when done."""
        self.refresh()
        linked = linked_volumes()
        for path, vol in self._known.items():
            if path not in linked:
                self.volumeAdded.emit(vol.as_map())
        self._rescan_queue = [p for p in self._known if p in linked]
        self._rescan_count = len(self._rescan_queue)
        self._rescan_next()

    def _rescan_next(self) -> None:
        if not self._rescan_queue:
            self.devicesRescanned.emit(self._rescan_count)
            return
        path = self._rescan_queue[0]
        if self._link_after(path, lambda _res: (self._rescan_queue.pop(0), self._rescan_next())):
            return
        if self._proc is not None:               # another search is running: after it
            QTimer.singleShot(1500, self._rescan_next)
        else:                                    # the import tool is missing
            self._rescan_queue.clear()
            self.devicesRescanned.emit(0)

    @Slot(str)
    def relink(self, path: str) -> None:
        """Bring the library in line with the device (after a restore or an undo)."""
        if path in self._known and not self._link_after(path, lambda _link: None):
            QTimer.singleShot(1500, lambda: self.relink(path))   # a search was running: try again

    def _link_after(self, path: str, then) -> bool:
        roots, strict = search_roots(path)
        args = ["--mode", "link", "--json", "--volume", path, *(["--strict"] if strict else []), *roots]
        return self._run(path, args, lambda p, c, o, e: then(self._result(p, c, o, e)))

    @Slot(str, str)
    def importVolume(self, path: str, mode: str = "link") -> None:
        """Step 2: file the games - mode "link" (play from the device) or
        "copy" (into the internal memory; they stay when the device goes)."""
        if mode not in ("link", "copy"):
            return
        roots, strict = search_roots(path)
        args = ["--mode", mode, "--json", "--progress", "--volume", path, *(["--strict"] if strict else []), *roots]
        self._run(path, args, lambda p, c, o, e, m=mode: self._imported(p, c, o, e, m))

    def _imported(self, path: str, code: int, out: str, err: str, mode: str) -> None:
        res = self._result(path, code, out, err)
        res["mode"] = mode
        self.importFinished.emit(res)

    @Slot(str)
    def createFolders(self, path: str) -> None:
        """One folder per console on the device (asked by the user)."""
        root, _ = folder_layout(path)
        if path == "/preview":                  # UI tests: never write anywhere
            made, err = len(systems.PLATFORMS), ""
        else:
            made, err = create_folders(path)
        if path in self._known or path == "/preview":
            self.foldersCreated.emit({"path": path, "created": made, "root": root, "error": err})

    @Slot(str)
    def trashDamaged(self, path: str) -> None:
        """Move the damaged games found on the device to its own trash."""
        if path == "/preview":
            QTimer.singleShot(200, lambda: self.trashFinished.emit({"path": path, "trashed": 1, "error": ""}))
            return
        plan = self._plans.get(path)
        if plan and os.path.exists(plan) and shutil.which(ORGANIZER):
            # exactly the damaged games the user saw in that result, each game
            # (cue + tracks...) as one group in the device's trash
            self._run(path, ["trash-games", path, plan, "--damaged"],
                      lambda p, c, o, e: self._trashed(p, c, o, e), ORGANIZER)
            return
        roots, strict = search_roots(path)
        self._run(path, ["--trash-damaged", "--json", "--volume", path, *(["--strict"] if strict else []), *roots],
                  lambda p, c, o, e: self._trashed(p, c, o, e))

    def _trashed(self, path: str, code: int, out: str, err: str) -> None:
        try:
            report = json.loads(out[out.find("{"):out.rfind("}") + 1])
        except ValueError:
            report = {}
        error = "; ".join(report.get("errors", [])[:3]) if report else (err or tr("The search failed."))
        self.trashFinished.emit({"path": path, "trashed": int(report.get("trashed", 0)), "error": error})
