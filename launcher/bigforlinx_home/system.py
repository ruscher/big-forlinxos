# SPDX-License-Identifier: GPL-3.0-or-later
"""Real-time system information read from /proc and /sys (no fake data).

Every value is optional: when a source does not exist on the running
hardware/kernel the property is empty and the UI says so.
"""
from __future__ import annotations

import os
import socket
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

SYS = Path("/sys")


def _read(path: Path | str, default: str = "") -> str:
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def _cpu_times() -> list[tuple[int, int]]:
    """(busy, total) jiffies per CPU, index 0 = aggregate."""
    out = []
    for line in _read("/proc/stat").splitlines():
        if not line.startswith("cpu"):
            break
        v = [int(x) for x in line.split()[1:]]
        idle = v[3] + (v[4] if len(v) > 4 else 0)
        total = sum(v[:8])
        out.append((total - idle, total))
    return out


def meminfo() -> dict[str, int]:
    info = {}
    for line in _read("/proc/meminfo").splitlines():
        k, _, rest = line.partition(":")
        try:
            info[k] = int(rest.split()[0]) * 1024
        except (IndexError, ValueError):
            pass
    return info


def thermal_zones() -> list[tuple[str, float]]:
    zones = []
    for z in sorted(SYS.glob("class/thermal/thermal_zone*")):
        t = _read(z / "temp")
        if t.lstrip("-").isdigit():
            zones.append((_read(z / "type", z.name), int(t) / 1000.0))
    return zones


def devfreq(match: str) -> tuple[int, int] | None:
    """(cur, max) Hz of the first devfreq device whose name contains `match`."""
    for d in sorted(SYS.glob("class/devfreq/*")):
        if match in d.name:
            cur, mx = _read(d / "cur_freq"), _read(d / "max_freq")
            if cur.isdigit():
                return int(cur), int(mx) if mx.isdigit() else 0
    return None


def runtime_status(dev_glob: str) -> str:
    """'active' / 'suspended' for a platform device (driver power state)."""
    for d in SYS.glob(f"devices/platform/{dev_glob}"):
        s = _read(d / "power/runtime_status")
        if s:
            return s
    return ""


def ipv4_addresses() -> list[tuple[str, str]]:
    """[(iface, address)] for interfaces with a global IPv4 address."""
    out = []
    try:
        import fcntl
        import struct
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        for _, name in socket.if_nameindex():
            if name == "lo":
                continue
            try:
                packed = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", name[:15].encode()))
                out.append((name, socket.inet_ntoa(packed[20:24])))
            except OSError:
                continue
        s.close()
    except OSError:
        pass
    return out


class SystemMonitor(QObject):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._prev = _cpu_times()
        self._cpu = 0.0
        self._cores: list[float] = []
        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self.refresh)
        self.refresh()

    # -- control -----------------------------------------------------------
    @Slot(bool)
    def setActive(self, active: bool) -> None:
        """Poll only while the launcher is visible (no background cost)."""
        if active and not self._timer.isActive():
            self.refresh()
            self._timer.start()
        elif not active:
            self._timer.stop()

    @Slot()
    def refresh(self) -> None:
        cur = _cpu_times()
        loads = []
        for (b0, t0), (b1, t1) in zip(self._prev, cur):
            dt = t1 - t0
            loads.append(100.0 * (b1 - b0) / dt if dt > 0 else 0.0)
        self._prev = cur
        if loads:
            self._cpu, self._cores = loads[0], loads[1:]
        self.changed.emit()

    # -- properties --------------------------------------------------------
    @Property(float, notify=changed)
    def cpu(self) -> float:
        return round(self._cpu, 1)

    @Property("QVariantList", notify=changed)
    def cores(self):
        out = []
        for i, load in enumerate(self._cores):
            f = _read(f"/sys/devices/system/cpu/cpu{i}/cpufreq/scaling_cur_freq")
            out.append({"id": i, "load": round(load, 1),
                        "mhz": int(f) // 1000 if f.isdigit() else 0,
                        "kind": _core_kind(i)})
        return out

    @Property("QVariantMap", notify=changed)
    def memory(self):
        m = meminfo()
        total, avail = m.get("MemTotal", 0), m.get("MemAvailable", 0)
        swap_t, swap_f = m.get("SwapTotal", 0), m.get("SwapFree", 0)
        return {"total": total, "used": total - avail, "available": avail,
                "swapTotal": swap_t, "swapUsed": swap_t - swap_f,
                "zram": Path("/sys/block/zram0").exists(),
                "percent": round(100.0 * (total - avail) / total, 1) if total else 0.0}

    @Property("QVariantList", notify=changed)
    def temperatures(self):
        return [{"zone": z.replace("-thermal", "").replace("_thermal", ""), "celsius": round(t, 1)}
                for z, t in thermal_zones()]

    @Property(float, notify=changed)
    def maxTemperature(self) -> float:
        zones = thermal_zones()
        return round(max((t for _, t in zones), default=0.0), 1)

    @Property("QVariantMap", notify=changed)
    def gpu(self):
        f = devfreq("gpu")
        return {"present": f is not None, "mhz": f[0] // 1_000_000 if f else 0,
                "maxMhz": f[1] // 1_000_000 if f else 0,
                "driver": _gpu_driver()}

    @Property("QVariantMap", notify=changed)
    def vpu(self):
        # mainline rkvdec on the RK3576 lives at 27b00000
        status = runtime_status("27b00000.video-codec")
        return {"present": bool(status), "active": status == "active", "status": status or "unavailable"}

    @Property("QVariantList", notify=changed)
    def network(self):
        out = []
        for iface, addr in ipv4_addresses():
            speed = _read(f"/sys/class/net/{iface}/speed")
            out.append({"iface": iface, "address": addr,
                        "speed": int(speed) if speed.lstrip("-").isdigit() and int(speed) > 0 else 0,
                        "wireless": (SYS / f"class/net/{iface}/wireless").exists()})
        return out

    @Property(str, constant=True)
    def hostname(self) -> str:
        return socket.gethostname()

    @Property(str, constant=True)
    def kernel(self) -> str:
        return os.uname().release

    @Property(str, constant=True)
    def model(self) -> str:
        return _read("/proc/device-tree/model").rstrip("\x00") or os.uname().machine

    @Property(str, notify=changed)
    def uptime(self) -> str:
        try:
            secs = int(float(_read("/proc/uptime").split()[0]))
        except (IndexError, ValueError):
            return ""
        h, m = divmod(secs // 60, 60)
        return f"{h}h {m:02d}min" if h else f"{m} min"

    @Property(float, notify=changed)
    def timestamp(self) -> float:
        return time.time()


_CORE_NAMES = {0xd03: "A53", 0xd04: "A35", 0xd05: "A55", 0xd07: "A57", 0xd08: "A72",
               0xd09: "A73", 0xd0a: "A75", 0xd0b: "A76", 0xd0d: "A77", 0xd41: "A78"}


def _core_kind(cpu: int) -> str:
    """ARM core name from MIDR_EL1 (part number bits 15:4); 'CPU' elsewhere."""
    midr = _read(f"/sys/devices/system/cpu/cpu{cpu}/regs/identification/midr_el1")
    try:
        return _CORE_NAMES.get((int(midr, 16) >> 4) & 0xFFF, "CPU")
    except ValueError:
        return "CPU"


def _gpu_driver() -> str:
    for d in SYS.glob("class/drm/card*/device/driver"):
        try:
            name = os.path.basename(os.readlink(d))
        except OSError:
            continue
        if name in ("panfrost", "panthor", "mali"):
            return name
    return ""
