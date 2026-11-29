# SPDX-License-Identifier: GPL-3.0-or-later
"""Game platforms known to Big ForlinxOS.

Each platform lists the ROM folder names it accepts, the file extensions,
and the emulators that can run it, in order of preference for the RK3576
(Mali-G52, 2 GiB RAM). Only emulators packaged for Arch Linux ARM aarch64
are referenced; availability is checked at runtime, never assumed.
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

LIBRETRO_DIRS = (Path("/usr/lib/libretro"), Path.home() / ".config/retroarch/cores")
RETROARCH_OVERRIDES = Path("/usr/share/bigforlinx/retroarch/bigforlinx.cfg")


@dataclass(frozen=True)
class Emulator:
    id: str
    name: str
    # libretro core file name (without directory) or a standalone command
    core: str | None = None
    command: tuple[str, ...] | None = None
    package: str = ""

    def available(self) -> bool:
        if self.core:
            return core_path(self.core) is not None and shutil.which("retroarch") is not None
        if self.command:
            return shutil.which(self.command[0]) is not None
        return False

    def build_command(self, rom: Path) -> list[str]:
        if self.core:
            path = core_path(self.core)
            if path is None:
                raise FileNotFoundError(self.core)
            cmd = ["retroarch", "--fullscreen", "-L", str(path)]
            if RETROARCH_OVERRIDES.is_file():           # controllers, input, menu combo
                cmd += ["--appendconfig", str(RETROARCH_OVERRIDES)]
            return cmd + [str(rom)]
        assert self.command is not None
        return [part.replace("{rom}", str(rom)) for part in self.command]


@dataclass(frozen=True)
class Platform:
    id: str
    name: str
    maker: str
    folders: tuple[str, ...]
    extensions: tuple[str, ...]
    emulators: tuple[Emulator, ...]
    color: str
    # Expectation on the RK3576, from the compatibility matrix
    # (docs/25-COMPATIBILITY-MATRIX.md); "untested" until measured.
    expectation: str = "untested"
    bios: tuple[tuple[str, str], ...] = field(default_factory=tuple)  # (file, md5)

    def available_emulators(self) -> list[Emulator]:
        return [e for e in self.emulators if e.available()]


# Cartridge systems whose libretro cores get zipped ROMs from RetroArch
# (it extracts archives itself). Disc systems are not included.
ARCHIVE_EXTENSIONS = (".zip", ".7z")
ARCHIVE_PLATFORMS = frozenset({"nes", "snes", "gb", "gbc", "gba", "n64", "megadrive",
                               "mastersystem", "gamegear", "pce", "atari2600"})


def accepts(platform: Platform, ext: str) -> bool:
    """Whether the library shows a file with this extension for the platform."""
    return ext in platform.extensions or (ext in ARCHIVE_EXTENSIONS and platform.id in ARCHIVE_PLATFORMS)


def core_path(core: str) -> Path | None:
    for d in LIBRETRO_DIRS:
        p = d / core
        if p.is_file():
            return p
    return None


def _ra(core: str, name: str, package: str) -> Emulator:
    return Emulator(id=core.removesuffix("_libretro.so"), name=name, core=core, package=package)


PLATFORMS: tuple[Platform, ...] = (
    Platform("nes", "Nintendo (NES)", "Nintendo", ("nes", "famicom", "fds"),
             (".nes", ".fds", ".unf", ".unif"),
             (_ra("nestopia_libretro.so", "Nestopia", "libretro-nestopia"),
              _ra("mesen_libretro.so", "Mesen", "libretro-mesen")), "#e4002b"),
    Platform("snes", "Super Nintendo", "Nintendo", ("snes", "sfc", "superfamicom"),
             (".sfc", ".smc", ".swc", ".fig", ".bs"),
             (_ra("snes9x_libretro.so", "Snes9x", "libretro-snes9x"),
              _ra("bsnes_libretro.so", "bsnes", "libretro-bsnes"),
              _ra("mesen-s_libretro.so", "Mesen-S", "libretro-mesen-s")), "#7b5ea7"),
    Platform("gb", "Game Boy", "Nintendo", ("gb",), (".gb",),
             (_ra("gambatte_libretro.so", "Gambatte", "libretro-gambatte"),
              _ra("sameboy_libretro.so", "SameBoy", "libretro-sameboy"),
              _ra("mgba_libretro.so", "mGBA", "libretro-mgba")), "#8bac0f"),
    Platform("gbc", "Game Boy Color", "Nintendo", ("gbc",), (".gbc",),
             (_ra("gambatte_libretro.so", "Gambatte", "libretro-gambatte"),
              _ra("sameboy_libretro.so", "SameBoy", "libretro-sameboy"),
              _ra("mgba_libretro.so", "mGBA", "libretro-mgba")), "#6a4c93"),
    Platform("gba", "Game Boy Advance", "Nintendo", ("gba",), (".gba",),
             (_ra("mgba_libretro.so", "mGBA", "libretro-mgba"),), "#4b0082",
             bios=(("gba_bios.bin", "a860e8c0b6d573d191e4ec7db1b1e4f6"),)),
    Platform("n64", "Nintendo 64", "Nintendo", ("n64",), (".n64", ".z64", ".v64"),
             (_ra("mupen64plus_next_libretro.so", "Mupen64Plus-Next", "libretro-mupen64plus-next"),
              _ra("parallel_n64_libretro.so", "ParaLLEl N64", "libretro-parallel-n64")), "#009e60"),
    Platform("nds", "Nintendo DS", "Nintendo", ("nds",), (".nds",),
             (_ra("melonds_libretro.so", "melonDS", "libretro-melonds"),
              _ra("desmume_libretro.so", "DeSmuME", "libretro-desmume")), "#5a5a5a"),
    Platform("gc", "GameCube / Wii", "Nintendo", ("gc", "gamecube", "wii"),
             (".iso", ".gcm", ".rvz", ".wbfs", ".ciso", ".gcz"),
             (_ra("dolphin_libretro.so", "Dolphin", "libretro-dolphin"),), "#6a5acd"),
    Platform("megadrive", "Mega Drive / Genesis", "Sega", ("megadrive", "genesis", "md"),
             (".md", ".gen", ".smd", ".bin"),
             (_ra("genesis_plus_gx_libretro.so", "Genesis Plus GX", "libretro-genesis-plus-gx"),
              _ra("picodrive_libretro.so", "PicoDrive", "libretro-picodrive"),
              _ra("blastem_libretro.so", "BlastEm", "libretro-blastem")), "#1f1f1f"),
    Platform("mastersystem", "Master System", "Sega", ("mastersystem", "sms"), (".sms",),
             (_ra("genesis_plus_gx_libretro.so", "Genesis Plus GX", "libretro-genesis-plus-gx"),
              _ra("picodrive_libretro.so", "PicoDrive", "libretro-picodrive")), "#d32f2f"),
    Platform("gamegear", "Game Gear", "Sega", ("gamegear", "gg"), (".gg",),
             (_ra("genesis_plus_gx_libretro.so", "Genesis Plus GX", "libretro-genesis-plus-gx"),), "#37474f"),
    Platform("segacd", "Sega CD / 32X", "Sega", ("segacd", "megacd", "sega32x", "32x"),
             (".chd", ".cue", ".m3u", ".32x"),
             (_ra("picodrive_libretro.so", "PicoDrive", "libretro-picodrive"),
              _ra("genesis_plus_gx_libretro.so", "Genesis Plus GX", "libretro-genesis-plus-gx")), "#263238"),
    Platform("saturn", "Sega Saturn", "Sega", ("saturn",), (".chd", ".cue", ".ccd", ".mds", ".m3u"),
             (_ra("yabause_libretro.so", "Yabause", "libretro-yabause"),
              _ra("kronos_libretro.so", "Kronos", "libretro-kronos")), "#455a64"),
    Platform("dreamcast", "Dreamcast / Naomi", "Sega", ("dreamcast", "dc", "naomi"),
             (".chd", ".cdi", ".gdi", ".lst", ".m3u"),
             (_ra("flycast_libretro.so", "Flycast", "libretro-flycast"),), "#ff6f00"),
    Platform("psx", "PlayStation", "Sony", ("psx", "ps1", "playstation"),
             (".chd", ".cue", ".pbp", ".m3u", ".ccd", ".exe"),
             (_ra("pcsx_rearmed_libretro.so", "PCSX-ReARMed", "libretro-pcsx-rearmed"),
              _ra("duckstation_libretro.so", "DuckStation", "libretro-duckstation"),
              _ra("mednafen_psx_hw_libretro.so", "Beetle PSX HW", "libretro-beetle-psx-hw")), "#003087",
             bios=(("scph5501.bin", "490f666e1afb15b7362b406ed1cea246"),)),
    Platform("ps2", "PlayStation 2", "Sony", ("ps2",), (".iso", ".chd", ".cso"),
             (_ra("play_libretro.so", "Play!", "libretro-play"),), "#00439c",
             expectation="experimental"),
    Platform("psp", "PSP", "Sony", ("psp",), (".iso", ".cso", ".pbp", ".chd"),
             (Emulator("ppsspp", "PPSSPP", command=("PPSSPPSDL", "--fullscreen", "{rom}"), package="ppsspp"),),
             "#1a1a2e"),
    Platform("pce", "PC Engine / TurboGrafx", "NEC", ("pce", "pcengine", "tg16", "pcecd"),
             (".pce", ".sgx", ".chd", ".cue", ".m3u"),
             (_ra("mednafen_pce_fast_libretro.so", "Beetle PCE Fast", "libretro-beetle-pce-fast"),
              _ra("mednafen_pce_libretro.so", "Beetle PCE", "libretro-beetle-pce")), "#ff8f00"),
    # Arcade = MAME (the only arcade emulator packaged for aarch64; FBNeo is
    # not). Sets are identified by MAME's own list (mamedb, data/mame.json.gz).
    Platform("arcade", "MAME (Arcade)", "Arcade", ("mame", "arcade", "neogeo", "fbneo"),
             (".zip", ".7z"),
             (_ra("mame_libretro.so", "MAME", "libretro-mame"),), "#c62828"),
    Platform("scummvm", "ScummVM (aventuras)", "PC", ("scummvm",), (".scummvm", ".svm"),
             (_ra("scummvm_libretro.so", "ScummVM", "libretro-scummvm"),
              Emulator("scummvm-sa", "ScummVM", command=("scummvm", "--fullscreen", "--path={rom}", "--auto-detect"),
                       package="scummvm")), "#2e7d32"),
    Platform("dos", "MS-DOS", "PC", ("dos", "pc"), (".exe", ".com", ".bat", ".conf"),
             (Emulator("dosbox", "DOSBox", command=("dosbox", "-fullscreen", "{rom}"), package="dosbox"),),
             "#424242"),
    Platform("atari2600", "Atari 2600", "Atari", ("atari2600", "a26"), (".a26", ".bin"),
             (Emulator("stella", "Stella", command=("stella", "-fullscreen", "1", "{rom}"), package="stella"),),
             "#8d6e63"),
    Platform("atarist", "Atari ST", "Atari", ("atarist", "st"), (".st", ".msa", ".stx"),
             (Emulator("hatari", "Hatari", command=("hatari", "--fullscreen", "{rom}"), package="hatari"),),
             "#6d4c41"),
    Platform("c64", "Commodore 64", "Commodore", ("c64",), (".d64", ".t64", ".prg", ".crt", ".tap"),
             (Emulator("vice", "VICE", command=("x64sc", "-fullscreen", "-autostart", "{rom}"), package="vice"),),
             "#5d4037"),
    Platform("amiga", "Amiga", "Commodore", ("amiga",), (".adf", ".ipf", ".lha", ".hdf"),
             (Emulator("fs-uae", "FS-UAE", command=("fs-uae", "--fullscreen", "{rom}"), package="fs-uae"),),
             "#e53935"),
)

BY_ID = {p.id: p for p in PLATFORMS}


def platform_for(path: Path) -> Platform | None:
    """Identify the platform of a ROM from its parent folder, then extension."""
    parents = [p.name.lower() for p in path.parents][:3]
    for folder in parents:
        for plat in PLATFORMS:
            if folder in plat.folders:
                return plat if path.suffix.lower() in plat.extensions or path.is_dir() else None
    ext = path.suffix.lower()
    # Unambiguous extensions only (e.g. .bin/.iso/.chd/.zip need a folder)
    candidates = [p for p in PLATFORMS if ext in p.extensions]
    return candidates[0] if len(candidates) == 1 else None
