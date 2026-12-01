# SPDX-License-Identifier: GPL-3.0-or-later
"""The Store (games for Linux) and Games > Linux.

The catalog is Pamac's "Home > Games" category: AppStream components whose
categories include "Game" (libpamac maps its Games category to AppStream's
Game), from the distribution's AppStream data (archlinux-appstream-data),
kept only when the package exists in this board's repositories. Pamac
itself is not packaged for aarch64 (Arch Linux ARM), so packages are
installed with pacman through a narrow root helper (store-helper, allowed by
PolicyKit for the console user only), and downloaded to the storage device
the player chooses (pacman --cachedir): never to the internal memory.
Emulators are left out: the launcher has its own.

Games > Linux lists the installed .desktop entries of category Game (not
emulators, not the console's own programs), whoever installed them.
"""
from __future__ import annotations

import gzip
import json
import os
import re
import shlex
import shutil
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QCoreApplication,
    QObject,
    QProcess,
    QTimer,
    Signal,
    Slot,
)

from . import media

HELPER = "/usr/lib/bigforlinx/store-helper"
INSTALLED_LIST = Path("/var/lib/bigforlinx/store-installed")
CATALOG_PACKAGE = "archlinux-appstream-data"
CATALOG_DIRS = (Path("/usr/share/swcatalog/xml"), Path("/usr/share/app-info/xmls"))
ICON_DIRS = (Path("/usr/share/swcatalog/icons"), Path("/usr/share/app-info/icons"))
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "bigforlinx" / "store.json"
DOWNLOAD_FOLDER = "BigForlinxOS/Loja"          # on the chosen device: the downloaded packages
ROOT_MARGIN = 300 * 1024 * 1024                 # free space left on the internal memory after an install
PKG_NAME = re.compile(r"^[a-z0-9@_+][a-z0-9@._+-]{0,127}$")
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"

# AppStream's game sub-categories (the Store's sections)
SECTIONS = ("ActionGame", "AdventureGame", "ArcadeGame", "BoardGame", "BlocksGame", "CardGame",
            "KidsGame", "LogicGame", "RolePlaying", "Shooter", "Simulation", "SportsGame", "StrategyGame")

# .desktop ids that are not games to play here: emulators and front-ends the
# launcher runs itself, streaming, and this console's own programs
NOT_GAMES = {
    "retroarch", "com.libretro.retroarch", "ppsspp", "ppssppsdl", "ppssppqt", "org.ppsspp.ppsspp",
    "scummvm", "org.scummvm.scummvm", "dolphin-emu", "org.dolphin_emu.dolphin-emu", "armsx2",
    "stella", "hatari", "fs-uae", "fs-uae-launcher", "x64sc", "vice", "dosbox", "dosbox-staging",
    "mame", "mednafen", "dosbox-x", "moonlight", "com.moonlight_stream.moonlight", "sunshine",
    "dev.lizardbyte.app.sunshine", "big-remote-play", "steam", "lutris", "heroic", "mangohud",
    "bigforlinx-home", "bigforlinx-gaming-mode", "bigforlinx-media",
}


def tr(text: str) -> str:
    return QCoreApplication.translate("Store", text)


def lang_keys() -> list[str]:
    """The user's language as AppStream/.desktop tags: pt_BR, pt."""
    lang = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "").split(".")[0]
    if not lang or lang in ("C", "POSIX"):
        return []
    return [lang] + ([lang.split("_")[0]] if "_" in lang else [])


# ---- Games > Linux: installed .desktop entries --------------------------------------
def application_dirs() -> list[Path]:
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    dirs = [home] + [Path(d) for d in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if d]
    out, seen = [], set()
    for d in dirs:
        a = d / "applications"
        if a not in seen:
            seen.add(a)
            out.append(a)
    return out


def parse_desktop(path: Path, langs: list[str] | None = None) -> dict | None:
    """The [Desktop Entry] of a .desktop file: name (translated), exec, icon,
    categories, flags. None when unreadable or not an application."""
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return None
    entry: dict[str, str] = {}
    section = ""
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            section = line
            continue
        if section != "[Desktop Entry]" or "=" not in line:
            continue
        k, _, v = line.partition("=")
        entry.setdefault(k.strip(), v.strip())
    if entry.get("Type", "Application") != "Application" or not entry.get("Exec"):
        return None
    name = entry.get("Name", "")
    for lang in langs if langs is not None else lang_keys():
        if entry.get(f"Name[{lang}]"):
            name = entry[f"Name[{lang}]"]
            break
    return {"name": name or path.stem, "exec": entry["Exec"], "icon": entry.get("Icon", ""),
            "categories": [c for c in entry.get("Categories", "").split(";") if c],
            "hidden": entry.get("NoDisplay", "").lower() == "true" or entry.get("Hidden", "").lower() == "true",
            "terminal": entry.get("Terminal", "").lower() == "true", "tryexec": entry.get("TryExec", ""),
            "id": path.name.removesuffix(".desktop")}


# launchers, stores and streaming clients call themselves games too
NOT_GAMES_RE = re.compile(r"launcher|remote.?play|game.?mode|\bsteam\b|lutris|heroic|bottles|minigalaxy|"
                          r"\bitch\b|itch\.io|moonlight|sunshine|retroarch|emulat|playonlinux|gamehub|"
                          r"\bcartridges\b|\bdosbox", re.IGNORECASE)


def is_native_game(d: dict) -> bool:
    cats = set(d["categories"])
    return ("Game" in cats and "Emulator" not in cats and "PackageManager" not in cats
            and not d["hidden"] and not d["terminal"] and d["id"].lower() not in NOT_GAMES
            and not NOT_GAMES_RE.search(d["id"]) and not NOT_GAMES_RE.search(d["name"]))


def native_games(dirs: list[Path] | None = None) -> list[tuple[str, str]]:
    """(.desktop path, title) of the installed Linux games. A user's own file
    hides the system's file of the same id, as in every menu."""
    out, seen = [], set()
    langs = lang_keys()
    for d in dirs if dirs is not None else application_dirs():
        try:
            files = sorted(d.glob("*.desktop"))
        except OSError:
            continue
        for f in files:
            if f.name in seen:
                continue
            seen.add(f.name)
            entry = parse_desktop(f, langs)
            if entry is None or not is_native_game(entry):
                continue
            if entry["tryexec"] and not shutil.which(entry["tryexec"]):
                continue
            out.append((str(f), entry["name"]))
    return out


FIELD_CODES = re.compile(r"%[fFuUdDnNickvm]")


def launch_argv(exec_line: str) -> list[str]:
    """The command of a .desktop Exec= line, without its field codes
    (%f %U ...: nothing is opened with it) and with %% unescaped."""
    try:
        parts = shlex.split(exec_line)
    except ValueError:
        return []
    out = []
    for p in parts:
        if FIELD_CODES.fullmatch(p):
            continue
        out.append(FIELD_CODES.sub("", p).replace("%%", "%"))
    return [p for p in out if p]


def icon_file(name: str, extra: tuple[Path, ...] = ()) -> str:
    """A file for an icon name (hicolor, Papirus, pixmaps), largest first;
    "" when none. An absolute path is used as it is."""
    if not name:
        return ""
    if name.startswith("/"):
        return name if Path(name).is_file() else ""
    sizes = ("512x512", "256x256", "scalable", "192x192", "128x128", "96x96", "64x64", "48x48")
    roots = [Path("/usr/share/icons/hicolor"), Path.home() / ".local/share/icons/hicolor",
             Path("/usr/share/icons/Papirus")]
    for root in roots:
        for size in sizes:
            for ext in (".png", ".svg"):
                p = root / size / "apps" / f"{name}{ext}"
                if p.is_file():
                    return str(p)
    for d in (Path("/usr/share/pixmaps"), *extra):
        for ext in (".png", ".svg"):
            p = d / f"{name}{ext}"
            if p.is_file():
                return str(p)
    return ""


# ---- the catalog --------------------------------------------------------------------------
def catalog_files(dirs: tuple[Path, ...] = CATALOG_DIRS) -> list[Path]:
    out = []
    for d in dirs:
        try:
            out += sorted(p for p in d.glob("*.xml*") if p.is_file())
        except OSError:
            continue
    return out


def _text(el, tag: str, langs: list[str]) -> str:
    """A translatable AppStream field in the user's language, else untranslated."""
    plain, best, rank = "", "", len(langs)
    for child in el.findall(tag):
        lang = child.get(XML_LANG)
        value = " ".join("".join(child.itertext()).split())
        if lang is None:
            plain = plain or value
        elif lang in langs and langs.index(lang) < rank:
            best, rank = value, langs.index(lang)
    return best or plain


def _description(el, langs: list[str]) -> str:
    """The description's paragraphs in the user's language, as plain text.
    Collections repeat <description> per language (xml:lang on it or on each
    paragraph); the untranslated one is the fallback."""
    by_lang: dict[str | None, list[str]] = {}
    for desc in el.findall("description"):
        dlang = desc.get(XML_LANG)
        for item in desc.iter():
            if item.tag in ("p", "li"):
                text = " ".join("".join(item.itertext()).split())
                if text:
                    by_lang.setdefault(item.get(XML_LANG, dlang), []).append(("• " if item.tag == "li" else "") + text)
    for lang in langs:
        if by_lang.get(lang):
            return "\n".join(by_lang[lang])
    return "\n".join(by_lang.get(None, []))


def parse_catalog(files: list[Path], langs: list[str] | None = None) -> dict[str, dict]:
    """package name -> {id, pkg, name, summary, description, icon, sections,
    homepage, screenshot, license} for every game in the AppStream files."""
    langs = lang_keys() if langs is None else langs
    games: dict[str, dict] = {}
    for f in files:
        origin = ""
        try:
            with (gzip.open(f) if f.suffix == ".gz" else f.open("rb")) as fh:
                for event, el in ET.iterparse(fh, events=("start", "end")):
                    if event == "start":
                        if el.tag == "components":
                            origin = el.get("origin", "")
                        continue
                    if el.tag != "component":
                        continue
                    try:
                        item = _component(el, langs, origin)
                    finally:
                        el.clear()
                    if item and item["pkg"] not in games:
                        games[item["pkg"]] = item
        except (OSError, ET.ParseError, EOFError) as e:
            print(f"[store] {f}: {e}", flush=True)
    return games


def _component(el, langs: list[str], origin: str) -> dict | None:
    if el.get("type") not in ("desktop-application", "desktop", None):
        return None
    cats = [c.text for c in el.findall("categories/category") if c.text]
    if "Game" not in cats or "Emulator" in cats:
        return None
    pkg = (el.findtext("pkgname") or "").strip()
    if not PKG_NAME.match(pkg):
        return None
    cid = (el.findtext("id") or "").strip()
    if pkg in NOT_GAMES or any(NOT_GAMES_RE.search(x) for x in (pkg, cid, el.findtext("name") or "")):
        return None                       # emulators, launchers, game clients
    icon = ""
    best = 0
    for ic in el.findall("icon"):
        if ic.get("type") == "cached" and ic.text:
            w = int(ic.get("width") or 64)
            if w > best:
                best, icon = w, f"{origin}/{w}x{w}/{ic.text.strip()}"
        elif ic.get("type") == "stock" and ic.text and not icon:
            icon = "stock:" + ic.text.strip()
    shot = ""
    for s in el.findall("screenshots/screenshot"):
        img = s.find("image[@type='source']")
        if img is None:
            img = s.find("image")
        if img is not None and img.text:
            shot = img.text.strip()
            if s.get("type") == "default":
                break
    return {"id": (el.findtext("id") or pkg).strip(), "pkg": pkg, "name": _text(el, "name", langs) or pkg,
            "summary": _text(el, "summary", langs), "description": _description(el, langs),
            "icon": icon, "sections": [c for c in cats if c in SECTIONS],
            "homepage": (el.findtext("url[@type='homepage']") or "").strip(),
            "screenshot": shot if shot.startswith("https://") else "",
            "license": (el.findtext("project_license") or "").strip()}


def catalog_icon(ref: str) -> str:
    """The file of a catalog icon ("origin/64x64/name.png" or "stock:name")."""
    if not ref:
        return ""
    if ref.startswith("stock:"):
        return icon_file(ref[6:])
    for d in ICON_DIRS:
        p = d / ref
        if p.is_file():
            return str(p)
    return ""


def repo_packages(run=subprocess.run) -> tuple[dict[str, str], set[str]]:
    """({package: version} in the sync databases, installed package names)."""
    env = {**os.environ, "LC_ALL": "C"}
    try:
        sync = run(["pacman", "-Sl"], capture_output=True, text=True, timeout=60, check=False, env=env).stdout
        local = run(["pacman", "-Qq"], capture_output=True, text=True, timeout=60, check=False, env=env).stdout
    except (OSError, subprocess.SubprocessError):
        return {}, set()
    avail = {}
    for line in sync.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            avail.setdefault(parts[1], parts[2])
    return avail, set(local.split())


SIZE_UNITS = {"B": 1, "KiB": 1024, "MiB": 1024 ** 2, "GiB": 1024 ** 3}


def parse_sizes(text: str) -> dict[str, tuple[int, int]]:
    """{package: (download bytes, installed bytes)} from `LC_ALL=C pacman -Si`."""
    sizes: dict[str, tuple[int, int]] = {}
    name, dl = "", 0
    for line in text.splitlines():
        k, _, v = line.partition(":")
        k, v = k.strip(), v.strip()
        if k == "Name":
            name, dl = v, 0
        elif k in ("Download Size", "Installed Size"):
            num, _, unit = v.partition(" ")
            try:
                n = int(float(num) * SIZE_UNITS.get(unit, 1))
            except ValueError:
                n = 0
            if k == "Download Size":
                dl = n
            elif name and name not in sizes:
                sizes[name] = (dl, n)
    return sizes


def transaction_sizes(pkg: str, run=subprocess.run) -> tuple[int, int]:
    """(download, installed) bytes of installing a package with the
    dependencies not installed yet (pacman -Sp lists what it would fetch)."""
    env = {**os.environ, "LC_ALL": "C"}
    try:
        names = run(["pacman", "-Sp", "--print-format", "%n", "--", pkg], capture_output=True, text=True,
                    timeout=60, check=False, env=env).stdout.split() or [pkg]
        names = [n for n in names if PKG_NAME.match(n)] or [pkg]
        info = run(["pacman", "-Si", "--", *names], capture_output=True, text=True, timeout=120,
                   check=False, env=env).stdout
    except (OSError, subprocess.SubprocessError):
        return (0, 0)
    sizes = parse_sizes(info)
    return (sum(d for d, _ in sizes.values()), sum(i for _, i in sizes.values()))


def store_installed(path: Path = INSTALLED_LIST) -> set[str]:
    try:
        return {ln.strip() for ln in path.read_text().splitlines() if ln.strip()}
    except OSError:
        return set()


def package_desktops(pkgs: set[str], run=subprocess.run) -> dict[str, str]:
    """{.desktop path: package} for the files these packages installed."""
    if not pkgs:
        return {}
    try:
        out = run(["pacman", "-Ql", "--", *sorted(pkgs)], capture_output=True, text=True, timeout=30,
                  check=False, env={**os.environ, "LC_ALL": "C"}).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    found = {}
    for line in out.splitlines():
        pkg, _, f = line.partition(" ")
        if f.startswith("/usr/share/applications/") and f.endswith(".desktop"):
            found[f] = pkg
    return found


def readable_icon(path: str, formats: set[str] | None = None) -> str:
    """The icon if Qt can draw its format: Arch's catalog icons are JPEG XL,
    read only with kimageformats (and libjxl)."""
    if not path:
        return ""
    if formats is None:
        from PySide6.QtGui import QImageReader
        formats = {bytes(f).decode().lower() for f in QImageReader.supportedImageFormats()}
    return path if path.rsplit(".", 1)[-1].lower() in formats | {"svg"} else ""


def build_catalog(files: list[Path] | None = None, run=subprocess.run) -> list[dict]:
    """The Store's list: catalog games available in this board's repositories."""
    files = catalog_files() if files is None else files
    games = parse_catalog(files)
    avail, installed = repo_packages(run)
    out = []
    for pkg, g in games.items():
        if pkg not in avail:
            continue
        out.append({**g, "version": avail[pkg], "installed": pkg in installed,
                    "iconFile": catalog_icon(g["icon"])})
    out.sort(key=lambda g: g["name"].lower())
    return out


def stamp(files: list[Path]) -> list:
    """What the cached catalog depends on: the AppStream files and the sync DBs."""
    deps = list(files) + sorted(Path("/var/lib/pacman/sync").glob("*.db"))
    out = []
    for p in deps:
        try:
            out.append([str(p), p.stat().st_mtime_ns])
        except OSError:
            continue
    return out


def download_dir(volume: str) -> Path:
    return Path(volume) / DOWNLOAD_FOLDER


def free_bytes(path: str) -> int:
    try:
        st = os.statvfs(path)
        return st.f_bavail * st.f_frsize
    except OSError:
        return 0


# ---- the interface's view ------------------------------------------------------------------------
class Store(QObject):
    changed = Signal()
    busyChanged = Signal()
    message = Signal(str, str)                   # kind, text (toast)
    installedGame = Signal()                     # a package came or went: Games > Linux rescans
    _loaded = Signal(list, str)                  # from the worker thread
    _sized = Signal(str, list)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._items: list[dict] = []
        self._loading = False
        self._error = ""
        self._proc: QProcess | None = None
        self._job: dict = {}
        self._progress = ""
        self._sizes: dict[str, list[int]] = {}
        self._desktops: dict[str, str] = {}
        self._loaded.connect(self._on_loaded)
        self._sized.connect(self._on_sized)
        if os.environ.get("BIGFORLINX_STORE_PREVIEW") == "1":     # UI tests / screenshots
            self._items = [
                {"pkg": "supertuxkart", "name": "SuperTuxKart", "summary": "Kart racing game with Tux",
                 "description": "Karts. Nitro. Action! SuperTuxKart is a 3D open-source arcade racer.",
                 "sections": ["ArcadeGame", "SportsGame"], "installed": True, "iconFile": "", "screenshot": "",
                 "version": "1.4-1", "homepage": "https://supertuxkart.net", "license": "GPL-3.0-or-later"},
                {"pkg": "0ad", "name": "0 A.D.", "summary": "Historical real-time strategy game",
                 "description": "A free, open-source game of ancient warfare.", "sections": ["StrategyGame"],
                 "installed": False, "iconFile": "", "screenshot": "", "version": "0.27-1", "homepage": "",
                 "license": "GPL-2.0-or-later"}]
            self._sizes = {"0ad": [1200 * 1024 ** 2, 3400 * 1024 ** 2]}

    # -- properties -----------------------------------------------------------------
    @Property("QVariantList", notify=changed)
    def items(self):
        return self._items

    @Property(bool, notify=changed)
    def loading(self) -> bool:
        return self._loading

    @Property(str, notify=changed)
    def error(self) -> str:
        """"" | "catalog" (no AppStream data) | "repos" (pacman gave nothing)."""
        return self._error

    @Property(bool, constant=True)
    def available(self) -> bool:
        return Path(HELPER).is_file() and shutil.which("pkexec") is not None

    @Property(bool, notify=busyChanged)
    def busy(self) -> bool:
        return self._proc is not None

    @Property(str, notify=busyChanged)
    def job(self) -> str:
        """The package being installed/removed ("" when idle)."""
        return self._job.get("pkg", "")

    @Property(str, notify=busyChanged)
    def progress(self) -> str:
        return self._progress

    @Property("QVariantList", constant=True)
    def sections(self):
        return list(SECTIONS)

    # -- catalog ----------------------------------------------------------------------------
    @Slot()
    def refresh(self) -> None:
        if self._loading or os.environ.get("BIGFORLINX_STORE_PREVIEW") == "1":
            return
        self._loading = True
        self.changed.emit()

        def work() -> None:
            files = catalog_files()
            if not files:
                self._loaded.emit([], "catalog")
                return
            st = stamp(files)
            try:
                cached = json.loads(CACHE.read_text())
                if cached.get("stamp") == st and cached.get("lang") == lang_keys():
                    avail, installed = repo_packages()
                    items = [{**g, "installed": g["pkg"] in installed} for g in cached["items"] if g["pkg"] in avail]
                    self._loaded.emit(items, "")
                    return
            except (OSError, ValueError, KeyError, TypeError):
                pass
            t0 = time.monotonic()
            items = build_catalog(files)
            print(f"[store] {len(items)} games in the catalog ({time.monotonic() - t0:.1f}s)", flush=True)
            try:
                CACHE.parent.mkdir(parents=True, exist_ok=True)
                CACHE.write_text(json.dumps({"stamp": st, "lang": lang_keys(), "items": items}, ensure_ascii=False))
            except OSError:
                pass
            self._loaded.emit(items, "" if items else "repos")
        threading.Thread(target=work, name="store-catalog", daemon=True).start()

    def _on_loaded(self, items: list, error: str) -> None:
        from PySide6.QtGui import QImageReader
        formats = {bytes(f).decode().lower() for f in QImageReader.supportedImageFormats()}
        for g in items:
            g["iconFile"] = readable_icon(g.get("iconFile", ""), formats)
        self._items, self._error, self._loading = items, error, False
        self.changed.emit()

    @Slot(str, result="QVariantList")
    def sizes(self, pkg: str):
        """[download, installed] bytes of a package ([] until known: asked
        once, in the background; sizeKnown follows)."""
        if pkg in self._sizes:
            return self._sizes[pkg]
        if PKG_NAME.match(pkg):
            self._sizes[pkg] = []
            threading.Thread(target=lambda: self._sized.emit(pkg, list(transaction_sizes(pkg))),
                             name="store-size", daemon=True).start()
        return []

    def _on_sized(self, pkg: str, value: list) -> None:
        self._sizes[pkg] = value
        self.changed.emit()

    @Slot(float, result=str)
    def humanSize(self, n: float) -> str:          # float: sizes pass 2 GiB (a Qt int would wrap)
        return media.human_size(int(n)) if n > 0 else ""

    # -- where downloads go ------------------------------------------------------------------
    @Slot(result="QVariantList")
    def devices(self):
        """Storage devices a download can go to: [{path, name, free, freeText}]."""
        if os.environ.get("BIGFORLINX_STORE_PREVIEW") == "1":
            return [{"path": "/preview", "name": "SanDisk (16 GB)", "free": 5 * 1024 ** 3, "freeText": "5 GB"}]
        out = []
        for v in media.volumes():
            if not os.access(v.path, os.W_OK):
                continue
            free = free_bytes(v.path)
            out.append({"path": v.path, "name": v.name, "free": free, "freeText": media.human_size(free)})
        return out

    # -- install / remove ---------------------------------------------------------------------
    @Slot(str, str)
    def install(self, pkg: str, volume: str) -> None:
        item = next((g for g in self._items if g["pkg"] == pkg), None)
        if item is None and pkg != CATALOG_PACKAGE:
            return
        if self._proc is not None:
            self.message.emit("warn", tr("Wait: another installation is running"))
            return
        if not self.available:
            self.message.emit("error", tr("The Store's helper is not installed (package bigforlinx-home)"))
            return
        if not volume or not Path(volume).is_dir() or not os.access(volume, os.W_OK):
            self.message.emit("warn", tr("Connect a USB drive, HDD, SSD or SD card: downloads go to a storage device"))
            return
        need = (self._sizes.get(pkg) or [0, 0])[1]
        if need and free_bytes("/") < need + ROOT_MARGIN:
            self.message.emit("error", tr("Not enough free space in the internal memory: %1 needed")
                              .replace("%1", media.human_size(need + ROOT_MARGIN)))
            return
        target = download_dir(volume)
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self.message.emit("error", tr("Cannot write to the device: %1").replace("%1", str(e)))
            return
        title = item["name"] if item else pkg
        self._start(["install", pkg, str(target)], {"pkg": pkg, "title": title, "action": "install",
                                                    "device": Path(volume).name})

    @Slot(str)
    def uninstall(self, what: str) -> None:
        """Remove a game the Store installed: its package name or one of its
        .desktop files (Games > Linux)."""
        pkg = self._desktops.get(what) or (what if PKG_NAME.match(what) else "")
        if not pkg or pkg not in store_installed():
            self.message.emit("warn", tr("Only games installed by the Store can be removed here"))
            return
        if self._proc is not None:
            self.message.emit("warn", tr("Wait: another installation is running"))
            return
        item = next((g for g in self._items if g["pkg"] == pkg), None)
        self._start(["remove", pkg], {"pkg": pkg, "title": item["name"] if item else pkg, "action": "remove"})

    @Slot(str, result=bool)
    def removable(self, desktop: str) -> bool:
        """A Games > Linux entry the Store installed (it can uninstall it)."""
        return desktop in self._desktops

    def desktop_of(self, pkg: str) -> list[str]:
        return sorted(d for d, p in self._desktops.items() if p == pkg)

    def refresh_desktops(self) -> None:
        self._desktops = package_desktops(store_installed())

    def _start(self, args: list[str], job: dict) -> None:
        proc = QProcess(self)
        proc.setProgram("pkexec")
        proc.setArguments([HELPER, *args])
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.readyReadStandardOutput.connect(self._on_output)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_error)
        self._proc, self._job = proc, job
        self._log: list[str] = []
        self._progress = (tr("Downloading to %1…").replace("%1", job.get("device", "")) if job["action"] == "install"
                          else tr("Removing…"))
        print(f"[store] {job['action']} {job['pkg']}", flush=True)
        proc.start()
        self.busyChanged.emit()

    def _on_output(self) -> None:
        if self._proc is None:
            return
        for line in bytes(self._proc.readAllStandardOutput()).decode("utf-8", "replace").splitlines():
            line = line.strip()
            if not line:
                continue
            self._log = (self._log + [line])[-40:]
            print(f"[store] {line}", flush=True)
            if line.startswith("STAGE "):
                self._progress = {"download": tr("Downloading to %1…").replace("%1", self._job.get("device", "")),
                                  "install": tr("Installing…"), "remove": tr("Removing…")}.get(line[6:], self._progress)
                self.busyChanged.emit()

    def _on_error(self, err) -> None:
        if err == QProcess.ProcessError.FailedToStart and self._proc is not None:
            self._finish(127)

    def _on_finished(self, code: int, _status) -> None:
        self._finish(code)

    def _finish(self, code: int) -> None:
        if self._proc is None:
            return
        self._proc.deleteLater()
        self._proc = None
        job, log = self._job, getattr(self, "_log", [])
        self._job, self._progress = {}, ""
        self.busyChanged.emit()
        title = job.get("title", "")
        if code == 0:
            if job["action"] == "install":
                self.message.emit("ok", tr("%1 installed: it is in Games › Linux").replace("%1", title))
            else:
                self.message.emit("ok", tr("%1 removed").replace("%1", title))
            for g in self._items:
                if g["pkg"] == job.get("pkg"):
                    g["installed"] = job["action"] == "install"
            self._items = list(self._items)
            self.changed.emit()
            self.refresh_desktops()
            QTimer.singleShot(0, self.installedGame.emit)
            if job.get("pkg") == CATALOG_PACKAGE:
                self.refresh()
            return
        why = next((ln[6:] for ln in reversed(log) if ln.startswith("ERROR ")), "")
        reason = {"lock": tr("the system is installing something else; try again in a moment"),
                  "space": tr("not enough free space in the internal memory"),
                  "download": tr("the download failed: check the internet, or update the system"),
                  "denied": tr("permission refused"),
                  "device": tr("this device cannot receive the download safely: use a pendrive or card in FAT/exFAT, "
                               "or a Linux file system"),
                  "depends": tr("other programs need it")}.get(why, "")
        if code in (126, 127):
            reason = reason or tr("permission refused")
        text = (tr("%1 was not installed") if job.get("action") == "install" else tr("%1 was not removed")).replace("%1", title)
        self.message.emit("error", text + (": " + reason if reason else ""))
