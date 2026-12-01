# SPDX-License-Identifier: GPL-3.0-or-later
"""Big ForlinxOS Home - the TV / controller-first launcher."""
from __future__ import annotations

import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QCoreApplication,
    QEvent,
    QFileSystemWatcher,
    QObject,
    QProcess,
    QProcessEnvironment,
    Qt,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QGuiApplication, QKeyEvent
from PySide6.QtQml import QQmlApplicationEngine

from . import (
    __version__,
    browser,
    covers,
    emuconfig,
    library,
    organizer,
    reasons,
    remote,
    repair,
    splash,
    store,
    systems,
)
from .controllers import ControllerSetup
from .datetime_settings import DateTimeSettings
from .firstrun import FirstRun
from .gamepad import GamepadInput
from .media import MEDIA_ROOT, MediaMonitor
from .network import NetworkSettings
from .remoteplay import RemotePlay
from .runner import Runner
from .settings import Settings
from .share import ConsoleShare
from .storage import StorageCenter
from .stream_stats import StreamStats
from .system import SystemMonitor

HERE = Path(__file__).resolve().parent

# Streaming profiles (docs/09-BIG-REMOTE-PLAY.md). Starting points, tuned by
# measurements on the RK3576; the user can change them in Settings.
STREAM_PROFILES = {
    "economy":     {"w": 1280, "h": 720,  "fps": 30, "kbps": 5000},
    "balanced":    {"w": 1280, "h": 720,  "fps": 60, "kbps": 10000},
    "recommended": {"w": 1920, "h": 1080, "fps": 60, "kbps": 20000},
    "high":        {"w": 1920, "h": 1080, "fps": 60, "kbps": 40000},
    "ultra":       {"w": 2560, "h": 1440, "fps": 60, "kbps": 50000},
    "cinema":      {"w": 3840, "h": 2160, "fps": 60, "kbps": 80000},
}

# Applications reachable from the home screen. 'cmd' is checked at runtime:
# a tile whose program is not installed says which package provides it.
APPS = [
    {"id": "remoteplay", "cmd": ["big-remote-play"], "alt": ["moonlight"], "package": "big-remote-play / moonlight-qt"},
    {"id": "moonlight", "cmd": ["moonlight-bf"], "alt": ["moonlight"], "package": "bigforlinx-moonlight / moonlight-qt"},
    {"id": "retroarch", "cmd": ["retroarch", "--fullscreen"], "package": "retroarch"},
    {"id": "ppsspp", "cmd": ["PPSSPPSDL", "--fullscreen"], "package": "ppsspp"},
    {"id": "scummvm", "cmd": ["scummvm", "--fullscreen"], "package": "scummvm"},
    {"id": "media", "cmd": ["bigforlinx-media"], "package": "bigforlinx-home"},
    {"id": "terminal", "cmd": ["foot"], "alt": ["xterm"], "package": "foot"},
]


class Home(QObject):
    libraryChanged = Signal()
    hostsChanged = Signal()
    toast = Signal(str, str)        # kind (info|ok|warn|error), message
    gameRunningChanged = Signal()
    volumeChanged = Signal()
    repairNeeded = Signal("QVariantMap")   # a game did not start: why, and what can be done
    gameEnded = Signal(str)                # a game closed: the launcher shows it in Games

    def __init__(self, engine: QQmlApplicationEngine, settings: Settings, runner: Runner,
                 pad: GamepadInput, parent=None):
        super().__init__(parent)
        self.engine, self.settings, self.runner, self.pad = engine, settings, runner, pad
        library.ensure_layout()
        self.lib = library.Library(native=store.native_games)
        self.store: store.Store | None = None          # set by main(): Games > Linux uninstalls
        self._hosts: list[dict] = []
        self._game_started = 0.0
        self._game_emulator = ""               # the emulator the running game was started with
        # box art from the internet for games without a cover of their own
        self.covers = covers.CoverFetcher(self)
        online = lambda: bool(settings.get("onlineCovers")) and not os.environ.get("BIGFORLINX_SCREENSHOT")
        self.covers.set_enabled(online())
        settings.changed.connect(lambda: self.covers.set_enabled(online()))
        self._covers_later = QTimer(self, singleShot=True, interval=1500)   # one refresh per batch
        self._covers_later.timeout.connect(self.libraryChanged)
        # emitted on the download thread: queued, so the timer starts on this one
        self.covers.coverReady.connect(self._on_cover_ready, Qt.QueuedConnection)
        runner.finished.connect(self._on_app_finished)
        runner.failed.connect(self._on_app_failed)
        runner.runningChanged.connect(self._on_running_changed)
        pad.exitCombo.connect(runner.stop)
        QTimer.singleShot(50, self.rescan)
        QTimer.singleShot(80, self.refreshHosts)
        # rescan by itself when games arrive (bigforlinx-import-games, a card
        # being inserted, files copied over the network): one rescan per burst
        self._rescan_later = QTimer(self, singleShot=True, interval=1500)
        self._rescan_later.timeout.connect(self.rescan)
        self._watcher = QFileSystemWatcher(self)
        # /run/media/<user>: a card being mounted brings its linked games back
        media = Path("/run/media") / Path.home().name
        dirs = [str(library.GAMES_DIR), str(media)] + [str(library.GAMES_DIR / p.folders[0]) for p in systems.PLATFORMS]
        dirs += [str(d) for d in store.application_dirs()]     # Games > Linux: a game installed or removed
        self._watcher.addPaths([d for d in dirs if Path(d).is_dir()])
        self._watcher.directoryChanged.connect(lambda _: self._rescan_later.start())
        if os.environ.get("BIGFORLINX_REPAIR_PREVIEW") == "1":     # UI tests / screenshots
            QTimer.singleShot(400, lambda: self.repairNeeded.emit({
                "path": "/preview/Epic Mickey.rvz", "title": "Disney Epic Mickey", "platform": "GameCube / Wii",
                "reason": "core-files", "text": reasons.repair_text("core-files"),
                "detail": "Core file codehandler.bin missing!", "setup": True, "emulator": "Dolphin",
                "actions": ["fix", "retry", "details", "keep", "hide"],
                "log": "[INFO] Loading content\n[libretro ERROR] Core file codehandler.bin missing!"}))

    # -- info ----------------------------------------------------------------
    @Property(str, constant=True)
    def version(self) -> str:
        return __version__

    @Property(str, constant=True)
    def gamesDir(self) -> str:
        home = str(Path.home())
        d = str(library.GAMES_DIR)
        return "~" + d[len(home):] if d.startswith(home + "/") else d

    @Property(bool, constant=True)
    def mangohudAvailable(self) -> bool:
        return shutil.which("mangohud") is not None

    @Property(bool, notify=gameRunningChanged)
    def gameRunning(self) -> bool:
        return self.runner.running

    # -- library -------------------------------------------------------------
    @Slot(str)
    def _on_cover_ready(self, _path: str) -> None:
        self._covers_later.start()

    rescanRequested = Signal()                 # Settings > Rescan: the storage devices too (main())

    @Slot()
    def rescanAll(self) -> None:
        """Settings > Rescan game library: the library, and the connected
        storage devices for games put there since they were plugged in."""
        self._count_before = len(self.lib.visible())
        self.rescan()
        self.toast.emit("info", QCoreApplication.translate("Home", "Looking for new games…"))
        self.rescanRequested.emit()

    def devices_rescanned(self, searched: int) -> None:
        self.rescan()
        new = len(self.lib.visible()) - getattr(self, "_count_before", 0)
        if new > 0:
            self.toast.emit("ok", (QCoreApplication.translate("Home", "1 new game") if new == 1 else
                                   QCoreApplication.translate("Home", "%1 new games").replace("%1", str(new))))
        else:
            self.toast.emit("info", QCoreApplication.translate("Home", "No new games found"))

    @Slot()
    def rescan(self) -> None:
        n = self.lib.scan()
        print(f"[library] {n} games in {library.GAMES_DIR}", flush=True)
        self.libraryChanged.emit()
        if self.store is not None:
            self.store.refresh_desktops()
        for g in self.lib.visible():
            if g.platform != library.NATIVE and not library.cover_art(Path(g.path), g.platform):
                self.covers.want(g.path, g.platform, Path(g.path).stem, g.title)

    def _game_dict(self, g: library.Game, emu_cache: dict | None = None) -> dict:
        if g.platform == library.NATIVE:
            return self._native_dict(g)
        plat = systems.BY_ID.get(g.platform)
        cache = emu_cache if emu_cache is not None else {}
        if g.platform not in cache:            # one lookup per platform, not per game
            cache[g.platform] = plat.available_emulators() if plat else []
        emus = cache[g.platform]
        return {"path": g.path, "title": g.title, "platform": g.platform,
                "platformName": plat.name if plat else g.platform,
                "maker": plat.maker if plat else "",
                "color": plat.color if plat else "#444", "favorite": g.favorite,
                "playSeconds": int(g.play_seconds), "lastPlayed": g.last_played,
                "playCount": g.play_count, "size": g.size,
                "emulator": emus[0].name if emus else "",
                "art": library.cover_art(Path(g.path), g.platform),
                # Smart Game Repair: "" fine; otherwise why it did not start last time
                "problem": g.problem, "problemText": reasons.repair_text(g.problem) if g.problem else "",
                "untested": not g.worked}

    def _native_dict(self, g: library.Game) -> dict:
        """A Games > Linux entry: its icon instead of a cover, no emulator."""
        entry = store.parse_desktop(Path(g.path)) or {}
        return {"path": g.path, "title": g.title, "platform": library.NATIVE, "platformName": "Linux",
                "maker": "Linux", "color": NATIVE_COLOR, "favorite": g.favorite,
                "playSeconds": int(g.play_seconds), "lastPlayed": g.last_played, "playCount": g.play_count,
                "size": 0, "emulator": "", "art": "", "icon": _file_url(store.icon_file(entry.get("icon", ""))),
                "problem": "", "problemText": "", "untested": False,
                "removable": bool(self.store and self.store.removable(g.path))}

    @Property("QVariantList", notify=libraryChanged)
    def platforms(self):
        counts = {k: len(v) for k, v in self.lib.by_platform().items()}
        # Games > Linux first: the games installed from the Store (or by hand)
        out = [{"id": library.NATIVE, "name": "Linux", "maker": "Linux", "color": NATIVE_COLOR, "folder": "",
                "count": counts.get(library.NATIVE, 0), "emulators": ["Linux"], "ready": True,
                "packages": [], "expectation": "native"}]
        for p in systems.PLATFORMS:
            emus = p.available_emulators()
            out.append({"id": p.id, "name": p.name, "maker": p.maker, "color": p.color,
                        "folder": p.folders[0], "count": counts.get(p.id, 0),
                        "emulators": [e.name for e in emus], "ready": bool(emus),
                        "packages": sorted({e.package for e in p.emulators}),
                        "expectation": p.expectation})
        return out

    @Slot(str, result="QVariantList")
    def games(self, platform: str):
        cache: dict = {}
        return [self._game_dict(g, cache) for g in self.lib.by_platform().get(platform, [])]

    @Property("QVariantList", notify=libraryChanged)
    def recent(self):
        cache: dict = {}
        return [self._game_dict(g, cache) for g in self.lib.recent()]

    @Property("QVariantList", notify=libraryChanged)
    def favorites(self):
        cache: dict = {}
        return [self._game_dict(g, cache) for g in self.lib.favorites()]

    @Property(int, notify=libraryChanged)
    def gameCount(self) -> int:
        return len(self.lib.visible())

    @Slot(str, result="QVariantList")
    def search(self, text: str):
        cache: dict = {}
        return [self._game_dict(g, cache) for g in self.lib.search(text)] if text.strip() else []

    @Slot(str)
    def toggleFavorite(self, path: str) -> None:
        if path in self.lib.games:
            fav = self.lib.toggle_favorite(path)
            self.toast.emit("ok", QCoreApplication.translate("Home", "Added to favorites") if fav
                            else QCoreApplication.translate("Home", "Removed from favorites"))
            self.libraryChanged.emit()

    @Property("QVariantList", notify=libraryChanged)
    def bios(self):
        return [vars(b) for b in library.check_bios()]

    @Slot(str)
    def launchGame(self, path: str) -> None:
        g = self.lib.games.get(path)
        if not g:
            return
        if g.platform == library.NATIVE:
            self._launch_native(g)
            return
        plat = systems.BY_ID[g.platform]
        if not os.path.exists(path):
            # a game on a device that is not connected (the link points nowhere)
            self.toast.emit("warn", QCoreApplication.translate("Home", "%1 is on a storage device that is not connected")
                            .replace("%1", g.title))
            return
        emus = plat.available_emulators()
        if g.emulator:
            emus = [e for e in emus if e.id == g.emulator] or emus
        if not emus:
            self.toast.emit("warn", QCoreApplication.translate("Home", "No emulator installed for %1. Install: %2")
                            .replace("%1", plat.name).replace("%2", ", ".join(sorted({e.package for e in plat.emulators}))))
            return
        try:
            argv = emus[0].build_command(Path(g.path))
        except FileNotFoundError:
            self.toast.emit("error", QCoreApplication.translate("Home", "Emulator files are missing"))
            return
        emuconfig.prepare(emus[0].id)          # e.g. leaving the game returns here
        if emus[0].core and "--appendconfig" in argv:
            # player 1 = the controller that started the game (RetroArch gives
            # it to whichever was connected first otherwise: a phone streaming
            # the console was player 2 behind a pad plugged into the board;
            # and Sunshine keeps a gone client's pad, same name as the live one)
            extra = emuconfig.retroarch_player1(self.pad.last_name if self.pad else "",
                                                self.pad.last_path if self.pad else "")
            if extra:
                i = argv.index("--appendconfig") + 1
                argv[i] = argv[i] + "|" + str(extra)
        env = _game_env(pointer=False)
        env.update(dict(emus[0].env))
        if self.settings.get("mangohud") and shutil.which("mangohud"):
            # the overlay for OpenGL/Vulkan games: FPS, frame time, CPU/GPU load
            argv = ["mangohud", *argv]
            env["MANGOHUD"] = "1"
        self._game_started = time.time()
        self._game_emulator = emus[0].id
        self.runner.run(argv, g.title, context=g.path, env=env)

    @Slot(str, result=str)
    def storeDesktop(self, pkg: str) -> str:
        """The Games > Linux entry of a package the Store installed ("" if none)."""
        if self.store is None:
            return ""
        return next((d for d in self.store.desktop_of(pkg) if d in self.lib.games), "")

    def _launch_native(self, g: library.Game) -> None:
        entry = store.parse_desktop(Path(g.path))
        argv = store.launch_argv(entry["exec"]) if entry else []
        if not argv or shutil.which(argv[0]) is None:
            self.toast.emit("warn", QCoreApplication.translate("Home", "%1 is not installed any more").replace("%1", g.title))
            return
        env = _game_env()
        if self.settings.get("mangohud") and shutil.which("mangohud"):
            argv = ["mangohud", *argv]
            env["MANGOHUD"] = "1"
        self._game_started = time.time()
        self._game_emulator = ""
        self.runner.run(argv, g.title, context=g.path, env=env)

    # -- remote play ----------------------------------------------------------
    @Slot()
    def refreshHosts(self) -> None:
        self._hosts = remote.paired_hosts()
        self.hostsChanged.emit()

    @Property("QVariantList", notify=hostsChanged)
    def hosts(self):
        return self._hosts

    @Property("QVariantList", constant=True)
    def streamProfiles(self):
        return [{"id": k, **v} for k, v in STREAM_PROFILES.items()]

    @Slot(str, str, result=str)
    def addHost(self, address: str, port: str) -> str:
        """Pair a computer typed by hand (IPv4, IPv6 or name, and its port):
        Moonlight shows the PIN to type on the PC (Sunshine's web page > PIN).
        Returns why the address was refused, "" when pairing started."""
        target, err = remote.parse_host(address, port)
        if err == "address":
            return QCoreApplication.translate("Home", "Type an IPv4 or IPv6 address, or the computer's name")
        if err == "port":
            return QCoreApplication.translate("Home", "The port is a number from 1 to 65535 (Sunshine uses 47989)")
        exe = next((x for x in ("moonlight-bf", "moonlight") if shutil.which(x)), None)
        if exe is None:
            return QCoreApplication.translate("Home", "Moonlight is not installed (package bigforlinx-moonlight)")
        pin = f"{secrets.randbelow(10000):04d}"
        if not self.runner.run([exe, "pair", target, "--pin", pin], target, env=_game_env()):
            return QCoreApplication.translate("Home", "Another application is already running")
        print(f"[remote] pairing {target}", flush=True)
        return ""

    @Slot(str)
    def streamHost(self, address: str) -> None:
        self.streamApp(address, "Desktop")

    @Slot(str, str)
    def streamApp(self, address: str, app: str) -> None:
        """Stream one game the PC shares (Moonlight's app name) with the chosen profile."""
        prof = STREAM_PROFILES.get(self.settings.streamProfile, STREAM_PROFILES["recommended"])
        # moonlight-bf: built against FFmpeg with the V4L2 Request hwaccel, so
        # the stream is decoded by the RK3576 VPU (zero-copy DRM PRIME)
        exe = "moonlight-bf" if shutil.which("moonlight-bf") else "moonlight"
        # the home address does not answer away from home: try Tailscale too
        address = remote.reachable_address(address)
        argv = [exe, "stream", address, app or "Desktop",
                "--resolution", f"{prof['w']}x{prof['h']}", "--fps", str(prof["fps"]),
                "--bitrate", str(prof["kbps"]), "--display-mode", "fullscreen",
                "--video-decoder", "hardware", "--video-codec", "HEVC", "--frame-pacing"]
        self.runner.run(argv, address, env=_game_env())

    # -- browser -----------------------------------------------------------------
    @Property(bool, constant=True)
    def browserAvailable(self) -> bool:
        return browser.executable() is not None

    @Slot(str)
    def openBrowser(self, volume: str) -> None:
        """Firefox with the controller as mouse and keyboard; downloads to
        <volume>/Downloads ("" = no storage device: downloads are refused)."""
        exe = browser.executable()
        if exe is None:
            self.toast.emit("warn", QCoreApplication.translate("Home", "Not installed. Package: %1").replace("%1", "firefox"))
            return
        screen = QGuiApplication.primaryScreen()
        height = screen.size().height() * screen.devicePixelRatio() if screen else 1080
        try:
            target = browser.prepare(volume or None, int(height))
        except OSError as e:
            self.toast.emit("error", QCoreApplication.translate("Home", "Cannot write to the device: %1").replace("%1", str(e)))
            return
        print(f"[browser] downloads: {target}", flush=True)
        self._start_companion("browser")
        env = _game_env()
        env.update({"MOZ_ENABLE_WAYLAND": "1", "GDK_BACKEND": "wayland,x11"})
        if not self.runner.run(browser.command(exe), "browser", env=env):
            self._stop_companion()

    # the controller as mouse and keyboard while an application needs one
    _companion: QProcess | None = None

    def _start_companion(self, profile: str) -> None:
        self._stop_companion()
        proc = QProcess(self)
        proc.setProgram(sys.executable)
        code = ("import sys; sys.path.insert(0, sys.argv[1]); "
                "from bigforlinx_home.padmouse import main; sys.exit(main(sys.argv[2:]))")
        proc.setArguments(["-I", "-c", code, str(HERE.parent), "--profile", profile])
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedChannels)
        penv = QProcessEnvironment.systemEnvironment()
        for k, v in _game_env().items():
            penv.insert(k, v)
        proc.setProcessEnvironment(penv)
        proc.start()
        self._companion = proc

    def _stop_companion(self) -> None:
        proc, self._companion = self._companion, None
        if proc is not None:
            proc.terminate()
            if not proc.waitForFinished(1500):
                proc.kill()
                proc.waitForFinished(500)
            proc.deleteLater()

    # -- media -----------------------------------------------------------------
    @Slot(str, result="QVariantList")
    def mediaFiles(self, kind: str):
        """Video/music files from the user's XDG folders (newest first)."""
        exts = MEDIA_EXT.get(kind)
        if not exts:
            return []
        out = []
        budget = [MEDIA_SCAN_LIMIT]               # entries visited, shared by every folder
        for d, recursive in _media_dirs(kind):
            for p in _walk_files(d, recursive, budget):
                if p.suffix.lower() in exts:
                    try:
                        st = p.stat()
                    except OSError:
                        continue
                    out.append({"path": str(p), "title": p.stem, "folder": p.parent.name,
                                "size": st.st_size, "mtime": st.st_mtime})
        out.sort(key=lambda x: x["mtime"], reverse=True)
        return out[:500]

    @Slot(str)
    def playMedia(self, path: str) -> None:
        if not Path(path).is_file():
            return
        # mpv: hardware decoding (V4L2 request / DRM-PRIME) when available,
        # falling back to software automatically for unsupported codecs.
        argv = ["mpv", "--fs", "--hwdec=auto-safe", "--hwdec-codecs=all", "--osd-level=1",
                "--keep-open=no", path]
        self.runner.run(argv, Path(path).stem)

    # -- apps / session / power ----------------------------------------------
    @Slot(str, result=bool)
    def appAvailable(self, app_id: str) -> bool:
        a = next((a for a in APPS if a["id"] == app_id), None)
        return bool(a and (shutil.which(a["cmd"][0]) or any(shutil.which(x) for x in a.get("alt", []))))

    @Slot(str)
    def openApp(self, app_id: str) -> None:
        a = next((a for a in APPS if a["id"] == app_id), None)
        if not a:
            return
        argv = a["cmd"] if shutil.which(a["cmd"][0]) else next(([x] for x in a.get("alt", []) if shutil.which(x)), None)
        if not argv:
            self.toast.emit("warn", QCoreApplication.translate("Home", "Not installed. Package: %1").replace("%1", a["package"]))
            return
        self.runner.run(argv, app_id)

    @Property(bool, constant=True)
    def desktopAvailable(self) -> bool:
        """The desktop session is an optional profile (Xorg + Window Maker)."""
        return bool(shutil.which("startx") and shutil.which("wmaker"))

    @Slot(str)
    def switchSession(self, mode: str) -> None:
        if mode not in ("gaming", "desktop"):
            return
        if mode == "desktop" and not self.desktopAvailable:
            self.toast.emit("warn", QCoreApplication.translate(
                "Home", "Desktop mode is not installed. Profile: desktop (Xorg + Window Maker)"))
            return
        cfg = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "bigforlinx"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "next-session").write_text(mode + "\n")
        QGuiApplication.quit()

    @Slot(str)
    def power(self, action: str) -> None:
        cmds = {"poweroff": ["systemctl", "poweroff"], "reboot": ["systemctl", "reboot"],
                "suspend": ["systemctl", "suspend"]}
        if action in cmds:
            subprocess.Popen(cmds[action])

    # -- audio (control center) -----------------------------------------------
    # PipeWire's default output through wpctl; -1 when there is none.
    _volume = -1

    @Property(int, notify=volumeChanged)
    def volume(self) -> int:
        return self._volume

    @Slot()
    def refreshVolume(self) -> None:
        self._volume = read_volume()
        self.volumeChanged.emit()

    @Slot(int)
    def setVolume(self, percent: int) -> None:
        percent = max(0, min(100, int(percent)))
        if shutil.which("wpctl") is None or self._volume < 0:
            return
        try:
            subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{percent}%"],
                           timeout=2, check=False, capture_output=True)
        except (OSError, subprocess.TimeoutExpired):
            return
        self._volume = percent
        self.volumeChanged.emit()

    # -- runner callbacks ------------------------------------------------------
    def _on_running_changed(self) -> None:
        self.pad.game_running = self.runner.running
        self.covers.set_paused(self.runner.running)    # never download during a game
        self.gameRunningChanged.emit()

    def _on_app_finished(self, label: str, code: int, secs: float) -> None:
        self._stop_companion()
        ctx = self.runner.context
        if ctx and ctx in self.lib.games and self._game_started:
            self._game_started = 0.0
            # straight back to Games, on this game: never the emulator's own menu
            self.gameEnded.emit(ctx)
            if self._diagnose(ctx, code, secs):
                return                         # the repair prompt tells what happened
            self.lib.record_session(ctx, time.time() - secs)
            self.libraryChanged.emit()
            self.refreshHosts()
            return
        if code not in (0, 15, -15) and secs < 5:
            self.toast.emit("error", QCoreApplication.translate("Home", "%1 closed unexpectedly (code %2)")
                            .replace("%1", label).replace("%2", str(code)))
        self.refreshHosts()

    # -- Smart Game Repair -------------------------------------------------------
    def _diagnose(self, path: str, code: int, secs: float) -> bool:
        """True when the game did not start (the repair prompt was asked)."""
        g = self.lib.games[path]
        if g.platform == library.NATIVE:            # no emulator to diagnose
            if code not in (0, 15, -15) and secs < 5 and not self.runner.user_quit:
                self.toast.emit("error", QCoreApplication.translate("Home", "%1 closed unexpectedly (code %2)")
                                .replace("%1", g.title).replace("%2", str(code)))
            return False
        plat = systems.BY_ID[g.platform]
        d = repair.diagnose(path, g.platform, code, secs, self.runner.user_quit, self.runner.log_tail(),
                            len(plat.available_emulators()))
        if d is None:
            if secs >= 20:
                self.lib.record_worked(path)
            return False
        emu = next((e for e in plat.emulators if e.id == self._game_emulator), None)
        self.lib.record_problem(path, d.reason, self._game_emulator, _emulator_stamp(emu))
        self.libraryChanged.emit()
        self.repairNeeded.emit({"path": path, "title": g.title, "platform": plat.name, "reason": d.reason,
                                "text": reasons.repair_text(d.reason), "detail": d.detail, "setup": d.setup,
                                "actions": d.actions, "log": "\n".join(self.runner.log_tail()[-40:]),
                                "emulator": emu.name if emu else ""})
        return True

    @Slot(str, str)
    def repairAction(self, path: str, action: str) -> None:
        g = self.lib.games.get(path)
        if g is None or g.platform == library.NATIVE:      # Linux games: uninstalled by the Store
            return
        plat = systems.BY_ID[g.platform]
        if action == "retry":
            self.launchGame(path)
        elif action == "fix":
            missing = []
            for emu in plat.available_emulators():
                if emu.core:
                    missing += repair.prepare_core_files(emu.core)
            if missing:
                self.toast.emit("warn", QCoreApplication.translate("Home", "Install: %1").replace("%1", ", ".join(sorted(set(missing)))))
                return
            self.launchGame(path)
        elif action == "other":
            nxt = repair.other_emulator(g.platform, g.problem_emulator or self._game_emulator)
            if nxt is None:
                return
            g.emulator = nxt.id
            self.lib.save()
            self.toast.emit("info", QCoreApplication.translate("Home", "Trying %1").replace("%1", nxt.name))
            self.launchGame(path)
        elif action == "hide":
            self.lib.set_hidden(path, True)
            self.toast.emit("ok", QCoreApplication.translate("Home", "Hidden from the library: %1").replace("%1", g.title))
            self.libraryChanged.emit()
        elif action in ("trash", "delete"):
            ok, err = remove_game(Path(path), g, permanent=action == "delete")
            if ok:
                self.toast.emit("ok", (QCoreApplication.translate("Home", "Moved to the trash: %1") if action == "trash"
                                       else QCoreApplication.translate("Home", "Deleted: %1")).replace("%1", g.title))
                self.rescan()
            else:
                self.toast.emit("error", err)

    @Slot(str, bool)
    def removeGame(self, path: str, permanent: bool) -> None:
        """Games > SELECT > move to the trash / delete permanently."""
        if path in self.lib.games:
            self.repairAction(path, "delete" if permanent else "trash")

    @Slot(str)
    def unhideGame(self, path: str) -> None:
        self.lib.set_hidden(path, False)
        self.libraryChanged.emit()

    def _on_app_failed(self, label: str, reason: str) -> None:
        msg = {"busy": QCoreApplication.translate("Home", "Another application is already running"),
               "missing": QCoreApplication.translate("Home", "Program not installed"),
               "failed-to-start": QCoreApplication.translate("Home", "Could not start the program")}.get(reason, reason)
        self.toast.emit("error", msg)


def _emulator_stamp(emu: systems.Emulator | None) -> float:
    """When the emulator's file last changed: an update invalidates old diagnoses."""
    try:
        if emu and emu.core:
            core = systems.core_path(emu.core)
            return core.stat().st_mtime if core else 0.0
        if emu and emu.command:
            exe = shutil.which(emu.command[0])
            return Path(exe).stat().st_mtime if exe else 0.0
    except OSError:
        pass
    return 0.0


NATIVE_COLOR = "#f59e0b"


def _file_url(path: str) -> str:
    return QUrl.fromLocalFile(path).toString() if path else ""


def remove_game(path: Path, g: library.Game, permanent: bool = False) -> tuple[bool, str]:
    """A game the player gave up on: to the trash of the drive it is on (a
    storage device's own .Trash-UID; the internal memory's trash otherwise),
    or deleted for good. Every file of a multi-file game goes together; the
    library's link goes too."""
    files = [f for f in repair.game_files(path) if f.exists()]
    if not files:
        return False, QCoreApplication.translate("Home", "The game's files were not found")
    real = files[0]
    volume = None
    try:
        rel = real.relative_to(MEDIA_ROOT)
        volume = MEDIA_ROOT / rel.parts[0]
    except ValueError:
        pass
    try:
        if permanent:
            for f in files:
                f.unlink()
        else:
            meta = {"Title": g.title, "Platform": g.platform, "Reason": g.problem}
            if volume is not None:
                organizer.trash_game(volume, files, meta)
            else:
                organizer.trash_home(files, meta)
        if path.is_symlink() or path.exists():
            path.unlink(missing_ok=True)       # the library's link (or nothing left)
    except (OSError, ValueError) as e:
        return False, str(e)
    return True, ""


MEDIA_EXT = {
    "video": {".mkv", ".mp4", ".webm", ".mov", ".avi", ".ts", ".m2ts", ".mpg", ".mpeg", ".wmv", ".flv", ".m4v"},
    "music": {".mp3", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".wav", ".wma"},
}


# The page lists files synchronously when it opens: a walk over a whole 2 TB
# disk froze the interface for minutes. Removable drives are searched only in
# their media folders (and their top level), and every walk has a budget.
MEDIA_SCAN_LIMIT = 20000
MEDIA_FOLDER_NAMES = {"video": ("Vídeos", "Videos", "Video", "Filmes", "Movies", "Séries", "Series"),
                      "music": ("Músicas", "Music", "Musica", "Música")}


def _media_dirs(kind: str) -> list[tuple[Path, bool]]:
    """(folder, recursive) to search: the user's XDG folders (localized names
    too), and on each removable drive its media folders plus its top level."""
    key = {"video": "VIDEOS", "music": "MUSIC"}[kind]
    found: list[tuple[Path, bool]] = []
    cfg = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "user-dirs.dirs"
    try:
        for line in cfg.read_text().splitlines():
            if line.startswith(f"XDG_{key}_DIR="):
                d = Path(line.split("=", 1)[1].strip('"').replace("$HOME", str(Path.home())))
                if d != Path.home():                # XDG points unset folders at $HOME
                    found.append((d, True))
    except OSError:
        pass
    found += [(Path.home() / n, True) for n in MEDIA_FOLDER_NAMES[kind]]
    try:                                        # BIGFORLINX_MEDIA_ROOT in tests
        drives = [p for p in MEDIA_ROOT.iterdir() if p.is_dir()]
    except OSError:
        drives = []
    wanted = {n.lower() for n in MEDIA_FOLDER_NAMES[kind]}
    for drive in drives:
        found.append((drive, False))
        try:
            found += [(e, True) for e in drive.iterdir() if e.is_dir() and e.name.lower() in wanted]
        except OSError:
            continue
    seen, out = set(), []
    for d, rec in found:
        if d not in seen:
            seen.add(d)
            out.append((d, rec))
    return out


def _walk_files(top: Path, recursive: bool, budget: list[int]):
    """Files under top (hidden entries and symlinked folders skipped), until
    the shared budget of visited entries runs out."""
    for dirpath, dirnames, filenames in os.walk(top, onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")] if recursive else []
        for f in filenames:
            budget[0] -= 1
            if budget[0] < 0:
                return
            if not f.startswith("."):
                yield Path(dirpath, f)


def read_volume() -> int:
    """Default output volume in percent (wpctl prints "Volume: 0.40 [MUTED]"), -1 if unknown."""
    if shutil.which("wpctl") is None:
        return -1
    try:
        out = subprocess.run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], timeout=2,
                             capture_output=True, text=True, check=False).stdout
        return round(float(out.split()[1]) * 100)
    except (OSError, subprocess.TimeoutExpired, IndexError, ValueError):
        return -1


HIDDEN_CURSORS = "bigforlinx-hidden"     # cage's theme (bigforlinx-session): no pointer in the middle of the TV


# "default" and the usual theme names, all pointing at bigforlinx-hidden:
# RetroArch loads the theme "default" whatever XCURSOR_THEME says, so only
# the search path can give it the invisible one
HIDDEN_CURSOR_PATH = Path("/usr/share/bigforlinx/cursors-hidden")


def _game_env(pointer: bool = True) -> dict[str, str]:
    """Environment for games: Wayland first, SDL on Wayland, no compositor vsync doubling.

    pointer: the program needs the mouse pointer (browser, Linux games,
    Moonlight). Emulators do not: a mouse moved once (a phone streaming the
    board sends one) left RetroArch's pointer in the middle of the game for
    good, so they get the invisible theme."""
    env = {"SDL_VIDEODRIVER": "wayland,x11", "QT_QPA_PLATFORM": "wayland;xcb"}
    if os.environ.get("XCURSOR_THEME") == HIDDEN_CURSORS:
        if pointer:
            env["XCURSOR_THEME"] = "default"     # the system's theme (Adwaita): the browser needs a pointer
        elif HIDDEN_CURSOR_PATH.is_dir():
            env["XCURSOR_PATH"] = str(HIDDEN_CURSOR_PATH)   # SDL keeps XCURSOR_THEME=bigforlinx-hidden
    if shutil.which("gamemoderun"):
        env["LD_PRELOAD"] = ":".join(filter(None, [os.environ.get("LD_PRELOAD", ""), "libgamemodeauto.so.0"]))
    return env


class KeyForwarder(QObject):
    """Delivers controller 'keys' to the window as real key events."""

    def __init__(self, engine: QQmlApplicationEngine):
        super().__init__()
        self.engine = engine

    @Slot(int)
    def press(self, key: int) -> None:
        roots = self.engine.rootObjects()
        if not roots:
            return
        win = roots[0]
        for etype in (QKeyEvent.Type.KeyPress, QKeyEvent.Type.KeyRelease):
            QCoreApplication.postEvent(win, QKeyEvent(etype, key, Qt.KeyboardModifier.NoModifier))


def _setup_screenshot(engine: QQmlApplicationEngine, fwd: KeyForwarder) -> None:
    """Test hook: BIGFORLINX_SCREENSHOT=out.png [BIGFORLINX_KEYS="Right,Return"].

    Sends the keys (one every 400 ms), saves a screenshot and quits. Used by
    tests/ui and the documentation; inactive unless the variable is set.
    """
    out = os.environ.get("BIGFORLINX_SCREENSHOT")
    if not out:
        return
    keys = [k for k in os.environ.get("BIGFORLINX_KEYS", "").split(",") if k]
    step = 400
    for i, name in enumerate(keys):
        code = getattr(Qt.Key, f"Key_{name}")
        QTimer.singleShot(1200 + i * step, lambda c=code: fwd.press(c))

    win = engine.rootObjects()[0]
    size = os.environ.get("BIGFORLINX_SIZE", "")
    if "x" in size:
        w, h = (int(v) for v in size.split("x"))
        win.resize(w, h)

    def grab() -> None:
        ok = win.screen().grabWindow(win.winId()).save(out)
        print(f"[screenshot] {out} saved={ok}", flush=True)
        QGuiApplication.quit()

    QTimer.singleShot(1200 + len(keys) * step + 900, grab)


class FrameStats:
    """BIGFORLINX_FPS=1: interval between presented frames, summarised on
    exit (docs/ux/20-BENCHMARKS.md). Qt only draws when something changes, so
    intervals over 100 ms are idle gaps, not slow frames."""

    def __init__(self, win) -> None:
        self.t: list[float] = []
        self.start = time.perf_counter()
        win.frameSwapped.connect(lambda: self.t.append(time.perf_counter()))
        QCoreApplication.instance().aboutToQuit.connect(self.report)

    def report(self) -> None:
        gaps = [(b - a) * 1000 for a, b in zip(self.t, self.t[1:])]
        busy = sorted(g for g in gaps if g < 100)
        if not busy:
            print("[fps] no animated frames", flush=True)
            return
        med = busy[len(busy) // 2]
        p95 = busy[min(len(busy) - 1, int(len(busy) * 0.95))]
        slow = sum(1 for g in busy if g > 33.4)
        print(f"[fps] frames={len(self.t)} animated={len(busy)} median={med:.1f}ms ({1000 / med:.0f} fps) "
              f"p95={p95:.1f}ms worst={busy[-1]:.1f}ms over33ms={slow}", flush=True)
        if os.environ.get("BIGFORLINX_FPS_TRACE") == "1":    # when the slow frames happened
            t0 = self.start
            for a, b in zip(self.t, self.t[1:]):
                if 50 < (b - a) * 1000 < 100:
                    print(f"[fps] slow frame {(b - a) * 1000:.0f} ms at t={(b - t0) * 1000:.0f} ms", flush=True)


def main() -> int:
    app = splash.application()             # identity and translation; maybe made by splash.early()
    # the boot splash goes on while the rest loads (never in screenshots/windowed)
    boot_splash = splash.current or (splash.BootSplash() if splash.wanted() else None)

    engine = QQmlApplicationEngine()
    settings = Settings()
    monitor = SystemMonitor()
    runner = Runner()
    pad = GamepadInput()
    first_run = FirstRun()
    media = MediaMonitor()
    home = Home(engine, settings, runner, pad)
    fwd = KeyForwarder(engine)
    pad.key.connect(fwd.press)
    # the hint bar's buttons are clickable: a click sends the controller's key
    engine.rootContext().setContextProperty("controllerKeys", fwd)

    ctx = engine.rootContext()
    for name, obj in (("home", home), ("settings", settings), ("system", monitor), ("runner", runner)):
        ctx.setContextProperty(name, obj)
    ctx.setContextProperty("gamepads", pad)
    ctx.setContextProperty("firstRun", first_run)
    ctx.setContextProperty("media", media)
    stream_stats = StreamStats()
    ctx.setContextProperty("streamStats", stream_stats)
    date_time = DateTimeSettings()
    date_time.message.connect(home.toast)
    ctx.setContextProperty("datetime", date_time)
    home.rescanRequested.connect(media.rescanDevices)
    media.devicesRescanned.connect(home.devices_rescanned)
    storage = StorageCenter(media, home)
    storage.message.connect(home.toast)
    ctx.setContextProperty("storage", storage)
    # Big Remote Play (private networks, QR codes); inert without its package
    remote_play = RemotePlay()
    remote_play.message.connect(home.toast)
    ctx.setContextProperty("remoteplay", remote_play)
    # Share this console (Sunshine on the board); started only on request
    share = ConsoleShare()
    share.message.connect(home.toast)
    ctx.setContextProperty("share", share)
    share.resumeTv()                            # 720p again if a device is watching
    share.wanted.connect(lambda on: settings.set("sharing", bool(on)))
    if share.available and not os.environ.get("BIGFORLINX_SCREENSHOT"):
        if settings.get("sharing"):
            # it was on before the board restarted (or the session crashed)
            QTimer.singleShot(3000, lambda: share.setSharing(True))
        else:
            # already running (started before this launcher): it is then on,
            # and is remembered so for the next boot
            QTimer.singleShot(3000, share.refresh)
    # the Store: games for Linux, downloaded to a storage device
    game_store = store.Store()
    game_store.message.connect(home.toast)
    game_store.installedGame.connect(home.rescan)
    home.store = game_store
    game_store.refresh_desktops()
    ctx.setContextProperty("store", game_store)
    # Settings > Network and Wi-Fi (NetworkManager)
    net = NetworkSettings()
    net.notice.connect(home.toast)
    ctx.setContextProperty("network", net)
    # Settings > Controllers; the mappings are applied by bigforlinx-padmap
    controllers = ControllerSetup(pad, share=share)
    controllers.notice.connect(home.toast)
    ctx.setContextProperty("controllers", controllers)
    if not os.environ.get("BIGFORLINX_SCREENSHOT"):
        subprocess.Popen(["systemctl", "--user", "start", "--no-block", "bigforlinx-padmap.service"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # the welcome screen waits for a button: screenshot runs skip it unless asked
    ctx.setContextProperty("welcomeAllowed", not os.environ.get("BIGFORLINX_SCREENSHOT")
                           or os.environ.get("BIGFORLINX_WELCOME") == "1")
    engine.load(QUrl.fromLocalFile(str(HERE / "qml" / "Main.qml")))
    if boot_splash:
        boot_splash.close_after_first_frame(engine.rootObjects()[0] if engine.rootObjects() else None)
    if not engine.rootObjects():
        return 1
    if os.environ.get("BIGFORLINX_FPS") == "1":
        stats = FrameStats(engine.rootObjects()[0])  # noqa: F841 (kept alive until exit)
    _setup_screenshot(engine, fwd)
    code = app.exec()
    home._stop_companion()                      # the controller is a controller again
    share.stop()                                # the server itself outlives the session
    controllers.shutdown()                      # never leave a controller paused
    pad.shutdown()
    # Teardown order: the window (and its bindings) first, while the context
    # objects still exist; then the engine; then the Python objects. Deleting
    # the engine first cleared the context while bindings were still alive
    # ("Cannot read property ... of null" at every exit).
    for root in engine.rootObjects():
        root.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    del engine
    return code
