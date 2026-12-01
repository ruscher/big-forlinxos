# SPDX-License-Identifier: GPL-3.0-or-later
"""Home > Browser: Firefox on the TV, driven by the controller.

Firefox gets a profile of its own (not the desktop mode's), set again before
every start:
- downloads go straight to <device>/Downloads on the storage device the
  player chose (USB drive, HDD, SSD, SD card), with no file dialog; with no
  device connected they go to a folder nobody can write to, so a download
  fails instead of filling the internal memory;
- sized for a TV (the page zoom follows the screen's height), no first-run
  pages, no "restore session" page after the controller closed it.
The controller is a mouse and keyboard meanwhile (padmouse.py, profile
"browser"); holding START for 3 s closes the browser, as it ends a game.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "bigforlinx"
PROFILE = DATA / "browser"
NO_STORAGE = DATA / "browser-no-storage"     # read-only: downloads fail without a device
DOWNLOADS = "Downloads"
EXECUTABLES = ("firefox", "firefox-esr")


def executable() -> str | None:
    return next((x for x in EXECUTABLES if shutil.which(x)), None)


def _js(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def prefs(download_dir: str, zoom: float) -> dict:
    return {
        # downloads: always the chosen device, never a dialog, never "open with"
        "browser.download.folderList": 2,
        "browser.download.dir": download_dir,
        "browser.download.useDownloadDir": True,
        "browser.download.always_ask_before_handling_new_types": False,
        "browser.download.start_downloads_in_tmp_dir": False,
        "browser.download.forbid_open_with": True,
        "browser.download.manager.addToRecentDocs": False,
        # a TV, a controller
        "layout.css.devPixelsPerPx": f"{zoom:.2f}",
        "general.autoScroll": True,
        "general.smoothScroll": True,
        "browser.tabs.warnOnClose": False,
        "browser.sessionstore.resume_from_crash": False,
        "widget.use-xdg-desktop-portal.file-picker": 0,
        # no first-run and "make default" pages
        "browser.shell.checkDefaultBrowser": False,
        "browser.aboutwelcome.enabled": False,
        "browser.startup.homepage_override.mstone": "ignore",
        "startup.homepage_welcome_url": "",
        "startup.homepage_welcome_url.additional": "",
        "datareporting.policy.dataSubmissionPolicyBypassNotification": True,
        "toolkit.telemetry.reportingpolicy.firstRun": False,
        "trailhead.firstrun.didSeeAboutWelcome": True,
        # video decoded by the VPU when the codec allows
        "media.hardware-video-decoding.enabled": True,
    }


def zoom_for(screen_height: int) -> float:
    """Page zoom for a TV: 1.5 at 1080p (as a 10-foot interface), 1.0 at 720p."""
    return max(1.0, min(3.0, round(screen_height / 720, 2))) if screen_height > 0 else 1.5


def download_dir(volume: str | None) -> Path:
    """<device>/Downloads, or the read-only folder when there is no device."""
    if volume:
        return Path(volume) / DOWNLOADS
    return NO_STORAGE


def prepare(volume: str | None, screen_height: int, profile: Path = PROFILE) -> Path:
    """Write the profile's settings; returns the download folder used."""
    target = download_dir(volume)
    target.mkdir(parents=True, exist_ok=True)
    if not volume:
        target.chmod(0o500)                       # read-only: no download lands in the internal memory
    profile.mkdir(parents=True, exist_ok=True)
    lines = ["// Written by Big ForlinxOS before every start (browser.py): changes here are lost."]
    lines += [f"user_pref({_js(k)}, {_js(v)});" for k, v in prefs(str(target), zoom_for(screen_height)).items()]
    tmp = profile / ".user.js.tmp"
    tmp.write_text("\n".join(lines) + "\n")
    os.replace(tmp, profile / "user.js")
    return target


def command(exe: str, profile: Path = PROFILE) -> list[str]:
    return [exe, "--no-remote", "--profile", str(profile)]
