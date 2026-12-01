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
    # extra environment for this emulator only, e.g. (("VAR", "value"),)
    env: tuple[tuple[str, str], ...] = ()
    # something it cannot start without: "ps2-bios" (a BIOS dumped by the user)
    requires: str = ""

    def available(self) -> bool:
        if self.requires == "ps2-bios":
            from .emuconfig import ps2_bios
            if not ps2_bios():
                return False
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
            seed_core_options(self.core)
            # data files the core needs (Dolphin's Sys...) linked into place first
            from .repair import prepare_core_files
            prepare_core_files(self.core)
            # --verbose: the cores' own error messages reach the log, which the
            # diagnosis reads ("codehandler.bin missing", "BIOS not found"...)
            cmd = ["retroarch", "--verbose", "--fullscreen", "-L", str(path)]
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
    bios: tuple[tuple[str, str], ...] = field(default_factory=tuple)  # (file, md5; "" = any)
    # folder created on a storage device for it (Jogos/<device_folder>/):
    # readable, valid on FAT/exFAT/NTFS, and recognised again by the importer
    device_folder: str = ""

    def available_emulators(self) -> list[Emulator]:
        return [e for e in self.emulators if e.available()]


# Cartridge systems whose libretro cores get zipped ROMs from RetroArch
# (it extracts archives itself). Disc systems are not included.
ARCHIVE_EXTENSIONS = (".zip", ".7z")
ARCHIVE_PLATFORMS = frozenset({"nes", "snes", "gb", "gbc", "gba", "n64", "megadrive",
                               "mastersystem", "gamegear", "pce", "atari2600"})


# Extensions that ordinary files also use (Visual Basic sources, certificates,
# scripts, config files, archives...): on a whole-drive search they never
# decide alone; inside a console's folder they do.
WEAK_EXTENSIONS = frozenset({".vb", ".crt", ".conf", ".bat", ".com", ".exe", ".int", ".min", ".col",
                             ".st", ".lha", ".prg", ".ws", ".sna", ".dsk", ".tap", ".bin", ".o2", ".dosz",
                             ".lst"})                  # .lst: any file list; Naomi only in its folder


def accepts(platform: Platform, ext: str) -> bool:
    """Whether the library shows a file with this extension for the platform."""
    return ext in platform.extensions or (ext in ARCHIVE_EXTENSIONS and platform.id in ARCHIVE_PLATFORMS)


# Core options a controller-only setup needs: (RetroArch's name for the core,
# {option: value}). RetroArch keeps them per core in
# ~/.config/retroarch/config/<name>/<name>.opt; a missing option is added
# there, a value the user chose in RetroArch's menu is never changed.
CORE_OPTION_DEFAULTS: dict[str, tuple[str, dict[str, str]]] = {
    # DS games need the touch screen: right stick moves the stylus, R3 touches
    "melonds_libretro.so": ("melonDS", {"melonds_touch_mode": "Joystick"}),
    # PlayStation: the ARM64 dynarec and GPU commands on their own thread
    # (bigforlinx-libretro-pcsx); a real BIOS from ~/Jogos/bios when there is one
    "pcsx_rearmed_libretro.so": ("PCSX-ReARMed", {"pcsx_rearmed_drc": "enabled",
                                                  "pcsx_rearmed_gpu_thread_rendering": "auto",
                                                  "pcsx_rearmed_bios": "auto"}),
}
RETROARCH_CONFIG = Path.home() / ".config/retroarch"


def seed_core_options(core: str, config: Path | None = None) -> None:
    name, defaults = CORE_OPTION_DEFAULTS.get(core, ("", {}))
    if not defaults:
        return
    opt = (config or RETROARCH_CONFIG) / "config" / name / f"{name}.opt"
    try:
        text = opt.read_text() if opt.is_file() else ""
        have = {ln.split("=", 1)[0].strip() for ln in text.splitlines() if "=" in ln}
        missing = [f'{k} = "{v}"\n' for k, v in defaults.items() if k not in have]
        if missing:
            opt.parent.mkdir(parents=True, exist_ok=True)
            sep = "" if not text or text.endswith("\n") else "\n"
            opt.write_text(text + sep + "".join(missing))
    except OSError:
        pass                                   # the game still starts, with the core's defaults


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
              _ra("mesen_libretro.so", "Mesen", "libretro-mesen")), "#e4002b", device_folder="NES"),
    Platform("snes", "Super Nintendo", "Nintendo", ("snes", "sfc", "superfamicom"),
             (".sfc", ".smc", ".swc", ".fig", ".bs"),
             (_ra("snes9x_libretro.so", "Snes9x", "libretro-snes9x"),
              _ra("bsnes_libretro.so", "bsnes", "libretro-bsnes"),
              _ra("mesen-s_libretro.so", "Mesen-S", "libretro-mesen-s")), "#7b5ea7", device_folder="SNES"),
    Platform("gb", "Game Boy", "Nintendo", ("gb",), (".gb",),
             (_ra("gambatte_libretro.so", "Gambatte", "libretro-gambatte"),
              _ra("sameboy_libretro.so", "SameBoy", "libretro-sameboy"),
              _ra("mgba_libretro.so", "mGBA", "libretro-mgba")), "#8bac0f", device_folder="Game Boy"),
    Platform("gbc", "Game Boy Color", "Nintendo", ("gbc",), (".gbc",),
             (_ra("gambatte_libretro.so", "Gambatte", "libretro-gambatte"),
              _ra("sameboy_libretro.so", "SameBoy", "libretro-sameboy"),
              _ra("mgba_libretro.so", "mGBA", "libretro-mgba")), "#6a4c93", device_folder="Game Boy Color"),
    Platform("gba", "Game Boy Advance", "Nintendo", ("gba",), (".gba",),
             (_ra("mgba_libretro.so", "mGBA", "libretro-mgba"),), "#4b0082",
             bios=(("gba_bios.bin", "a860e8c0b6d573d191e4ec7db1b1e4f6"),), device_folder="Game Boy Advance"),
    Platform("n64", "Nintendo 64", "Nintendo", ("n64",), (".n64", ".z64", ".v64"),
             (_ra("mupen64plus_next_libretro.so", "Mupen64Plus-Next", "libretro-mupen64plus-next"),
              _ra("parallel_n64_libretro.so", "ParaLLEl N64", "libretro-parallel-n64")), "#009e60",
             device_folder="Nintendo 64"),
    Platform("nds", "Nintendo DS", "Nintendo", ("nds",), (".nds",),
             (_ra("melonds_libretro.so", "melonDS", "libretro-melonds"),
              _ra("desmume_libretro.so", "DeSmuME", "libretro-desmume")), "#5a5a5a", device_folder="Nintendo DS"),
    Platform("gc", "GameCube / Wii", "Nintendo", ("gc", "gamecube", "wii"),
             (".iso", ".gcm", ".rvz", ".wbfs", ".ciso", ".gcz", ".wia"),
             (_ra("dolphin_libretro.so", "Dolphin", "libretro-dolphin"),), "#6a5acd",
             expectation="experimental", device_folder="GameCube-Wii"),
    Platform("pokemini", "Pokémon Mini", "Nintendo", ("pokemini",), (".min",),
             (_ra("pokemini_libretro.so", "PokeMini", "bigforlinx-libretro-cores"),), "#f9a825",
             device_folder="Pokemon Mini"),
    Platform("virtualboy", "Virtual Boy", "Nintendo", ("virtualboy", "vb"), (".vb", ".vboy"),
             (_ra("mednafen_vb_libretro.so", "Beetle VB", "bigforlinx-libretro-cores"),), "#b71c1c",
             device_folder="Virtual Boy"),
    Platform("megadrive", "Mega Drive / Genesis", "Sega", ("megadrive", "genesis", "md"),
             (".md", ".gen", ".smd", ".bin"),
             (_ra("genesis_plus_gx_libretro.so", "Genesis Plus GX", "libretro-genesis-plus-gx"),
              _ra("picodrive_libretro.so", "PicoDrive", "libretro-picodrive"),
              _ra("blastem_libretro.so", "BlastEm", "libretro-blastem")), "#1f1f1f", device_folder="Mega Drive"),
    Platform("mastersystem", "Master System", "Sega", ("mastersystem", "sms"), (".sms",),
             (_ra("genesis_plus_gx_libretro.so", "Genesis Plus GX", "libretro-genesis-plus-gx"),
              _ra("picodrive_libretro.so", "PicoDrive", "libretro-picodrive")), "#d32f2f",
             device_folder="Master System"),
    Platform("gamegear", "Game Gear", "Sega", ("gamegear", "gg"), (".gg",),
             (_ra("genesis_plus_gx_libretro.so", "Genesis Plus GX", "libretro-genesis-plus-gx"),), "#37474f",
             device_folder="Game Gear"),
    Platform("segacd", "Sega CD / 32X", "Sega", ("segacd", "megacd", "sega32x", "32x"),
             (".chd", ".cue", ".m3u", ".32x"),
             (_ra("picodrive_libretro.so", "PicoDrive", "libretro-picodrive"),
              _ra("genesis_plus_gx_libretro.so", "Genesis Plus GX", "libretro-genesis-plus-gx")), "#263238",
             bios=(("bios_CD_U.bin", "2efd74e3232ff260e371b99f84024f7f"),), device_folder="Sega CD-32X"),
    Platform("saturn", "Sega Saturn", "Sega", ("saturn",), (".chd", ".cue", ".ccd", ".mds", ".m3u"),
             (_ra("yabause_libretro.so", "Yabause", "libretro-yabause"),
              _ra("kronos_libretro.so", "Kronos", "libretro-kronos")), "#455a64",
             expectation="experimental", device_folder="Saturn"),
    # Flycast boots games without the BIOS (its own HLE); .cue is the Redump format
    Platform("dreamcast", "Dreamcast / Naomi", "Sega", ("dreamcast", "dc", "naomi"),
             (".chd", ".cdi", ".gdi", ".cue", ".lst", ".m3u"),
             (_ra("flycast_libretro.so", "Flycast", "libretro-flycast"),), "#ff6f00", device_folder="Dreamcast"),
    Platform("psx", "PlayStation", "Sony", ("psx", "ps1", "playstation"),
             (".chd", ".cue", ".pbp", ".m3u", ".ccd", ".exe"),
             (_ra("pcsx_rearmed_libretro.so", "PCSX-ReARMed", "bigforlinx-libretro-pcsx"),
              _ra("duckstation_libretro.so", "DuckStation", "libretro-duckstation"),
              _ra("mednafen_psx_hw_libretro.so", "Beetle PSX HW", "libretro-beetle-psx-hw")), "#003087",
             bios=(("scph5501.bin", "490f666e1afb15b7362b406ed1cea246"),), device_folder="PlayStation"),
    # Play! needs no BIOS (its own HLE) but is single-threaded: 8 FPS in Black
    # on the RK3576. ARMSX2 (ARM64 recompilers, Vulkan through PanVK) needs the
    # user's own BIOS in ~/Jogos/bios; it becomes the default once measured.
    Platform("ps2", "PlayStation 2", "Sony", ("ps2",), (".iso", ".chd", ".cso", ".cue"),
             (_ra("play_libretro.so", "Play!", "libretro-play"),
              Emulator("armsx2", "ARMSX2", command=("armsx2", "{rom}"), package="armsx2",
                       env=(("PAN_I_WANT_A_BROKEN_VULKAN_DRIVER", "1"), ("SDL_VIDEO_DRIVER", "wayland")),
                       requires="ps2-bios")), "#00439c",
             expectation="experimental", device_folder="PlayStation 2"),
    Platform("psp", "PSP", "Sony", ("psp",), (".iso", ".cso", ".pbp", ".chd"),
             (Emulator("ppsspp", "PPSSPP", command=("PPSSPPSDL", "--fullscreen", "{rom}"), package="ppsspp"),),
             "#1a1a2e", device_folder="PSP"),
    Platform("pce", "PC Engine / TurboGrafx", "NEC", ("pce", "pcengine", "tg16", "pcecd"),
             (".pce", ".sgx", ".chd", ".cue", ".m3u"),
             (_ra("mednafen_pce_fast_libretro.so", "Beetle PCE Fast", "libretro-beetle-pce-fast"),
              _ra("mednafen_pce_libretro.so", "Beetle PCE", "libretro-beetle-pce"),
              _ra("mednafen_supergrafx_libretro.so", "Beetle SuperGrafx", "libretro-beetle-supergrafx")), "#ff8f00",
             device_folder="PC Engine"),
    Platform("ngp", "Neo Geo Pocket", "SNK", ("ngp", "ngpc", "neogeopocket"), (".ngp", ".ngc"),
             (_ra("mednafen_ngp_libretro.so", "Beetle NeoPop", "bigforlinx-libretro-cores"),), "#00838f",
             device_folder="Neo Geo Pocket"),
    Platform("wonderswan", "WonderSwan", "Bandai", ("wonderswan", "ws", "wsc"), (".ws", ".wsc", ".pc2"),
             (_ra("mednafen_wswan_libretro.so", "Beetle Cygne", "bigforlinx-libretro-cores"),), "#5e35b1",
             device_folder="WonderSwan"),
    # Arcade = MAME (the only arcade emulator packaged for aarch64; FBNeo is
    # not). Sets are identified by MAME's own list (mamedb, data/mame.json.gz).
    Platform("arcade", "MAME (Arcade)", "Arcade", ("mame", "arcade", "neogeo", "fbneo"),
             (".zip", ".7z"),
             (_ra("mame_libretro.so", "MAME", "libretro-mame"),), "#c62828", device_folder="MAME"),
    Platform("atari2600", "Atari 2600", "Atari", ("atari2600", "a26"), (".a26", ".bin"),
             (_ra("stella2023_libretro.so", "Stella", "bigforlinx-libretro-cores"),
              Emulator("stella", "Stella", command=("stella", "-fullscreen", "1", "{rom}"), package="stella")),
             "#8d6e63", device_folder="Atari 2600"),
    Platform("atari5200", "Atari 5200", "Atari", ("atari5200", "a52"), (".a52",),
             (_ra("atari800_libretro.so", "Atari800", "bigforlinx-libretro-cores"),), "#795548",
             bios=(("5200.rom", "281f20ea4320404ec820fb7ec0693b38"),), device_folder="Atari 5200"),
    Platform("atari7800", "Atari 7800", "Atari", ("atari7800", "a78"), (".a78",),
             (_ra("prosystem_libretro.so", "ProSystem", "bigforlinx-libretro-cores"),), "#6d4c41",
             device_folder="Atari 7800"),
    Platform("lynx", "Atari Lynx", "Atari", ("atarilynx", "lynx"), (".lnx",),
             (_ra("mednafen_lynx_libretro.so", "Beetle Lynx", "bigforlinx-libretro-cores"),), "#ef6c00",
             bios=(("lynxboot.img", "fcd403db69f54290b51035d82f835e7b"),), device_folder="Atari Lynx"),
    Platform("jaguar", "Atari Jaguar", "Atari", ("atarijaguar", "jaguar"), (".j64", ".jag"),
             (_ra("virtualjaguar_libretro.so", "Virtual Jaguar", "bigforlinx-libretro-cores"),), "#c62828",
             expectation="experimental", device_folder="Atari Jaguar"),
    Platform("atarist", "Atari ST", "Atari", ("atarist", "st"), (".st", ".msa", ".stx"),
             (Emulator("hatari", "Hatari", command=("hatari", "--fullscreen", "{rom}"), package="hatari"),),
             "#4e342e", bios=(("tos.img", ""),), device_folder="Atari ST"),
    Platform("colecovision", "ColecoVision", "Coleco", ("colecovision", "coleco"), (".col",),
             (_ra("gearcoleco_libretro.so", "Gearcoleco", "bigforlinx-libretro-cores"),), "#1565c0",
             bios=(("colecovision.rom", "2c66f5911e5b42b8ebe113403548eee7"),), device_folder="ColecoVision"),
    Platform("intellivision", "Intellivision", "Mattel", ("intellivision", "intv"), (".int",),
             (_ra("freeintv_libretro.so", "FreeIntv", "bigforlinx-libretro-cores"),), "#827717",
             bios=(("exec.bin", "62e761035cb657903761800f4437b8af"), ("grom.bin", "0cd5946c6473e42e8e4c2137785e427f")),
             device_folder="Intellivision"),
    Platform("odyssey2", "Odyssey² / Videopac", "Magnavox", ("odyssey2", "videopac", "o2"), (".o2",),
             (_ra("o2em_libretro.so", "O2EM", "bigforlinx-libretro-cores"),), "#2e7d32",
             bios=(("o2rom.bin", "562d5ebf9e030a40d6fabfc2f33139fd"),), device_folder="Odyssey2"),
    Platform("c64", "Commodore 64", "Commodore", ("c64",), (".d64", ".t64", ".prg", ".crt", ".tap"),
             (_ra("vice_x64sc_libretro.so", "VICE", "bigforlinx-libretro-cores"),
              Emulator("vice", "VICE", command=("x64sc", "-fullscreen", "-autostart", "{rom}"), package="vice")),
             "#5d4037", device_folder="Commodore 64"),
    # PUAE runs many games without a Kickstart ROM (built-in AROS)
    Platform("amiga", "Amiga", "Commodore", ("amiga",), (".adf", ".ipf", ".lha", ".hdf"),
             (_ra("puae_libretro.so", "PUAE", "bigforlinx-libretro-cores"),
              Emulator("fs-uae", "FS-UAE", command=("fs-uae", "--fullscreen", "{rom}"), package="fs-uae")),
             "#e53935", device_folder="Amiga"),
    Platform("zxspectrum", "ZX Spectrum", "Sinclair", ("zxspectrum", "spectrum", "zx"),
             (".tzx", ".tap", ".z80", ".sna", ".szx"),
             (_ra("fuse_libretro.so", "Fuse", "bigforlinx-libretro-cores"),), "#212121",
             device_folder="ZX Spectrum"),
    Platform("amstradcpc", "Amstrad CPC", "Amstrad", ("amstradcpc", "cpc", "amstrad"), (".dsk", ".sna", ".cdt"),
             (_ra("cap32_libretro.so", "Caprice32", "bigforlinx-libretro-cores"),), "#00695c",
             device_folder="Amstrad CPC"),
    # DOSBox Pure: games in a .zip or a folder, controller mapped to the keys
    Platform("dos", "MS-DOS", "PC", ("dos", "pc"), (".exe", ".com", ".bat", ".zip", ".dosz", ".conf"),
             (_ra("dosbox_pure_libretro.so", "DOSBox Pure", "bigforlinx-libretro-cores"),
              Emulator("dosbox", "DOSBox", command=("dosbox", "-fullscreen", "{rom}"), package="dosbox")),
             "#424242", device_folder="MS-DOS"),
    Platform("scummvm", "ScummVM (aventuras)", "PC", ("scummvm",), (".scummvm", ".svm"),
             (_ra("scummvm_libretro.so", "ScummVM", "libretro-scummvm"),
              Emulator("scummvm-sa", "ScummVM", command=("scummvm", "--fullscreen", "--path={rom}", "--auto-detect"),
                       package="scummvm")), "#2e7d32", device_folder="ScummVM"),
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
