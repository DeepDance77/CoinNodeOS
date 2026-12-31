"""Auslastung des Geräts: CPU, RAM, Temperatur, Drosselung, Speicher, Netzwerk.

Liest direkt aus /proc und /sys. Auf dem Raspberry Pi kommen Drosselung und Spannung von `vcgencmd`.
Ein Hintergrund-Thread misst CPU und Netzwerk alle 2 Sekunden, damit eine Abfrage sofort antworten kann.
"""
from __future__ import annotations

import json
import re
import os
import socket
import threading
import time
from pathlib import Path

from . import config
from .run import run

PROC = Path(os.environ.get("COINNODEOS_PROC", "/proc"))
SYS = Path(os.environ.get("COINNODEOS_SYS", "/sys"))

# Bits von `vcgencmd get_throttled` (Raspberry-Pi-Dokumentation)
THROTTLE_BITS = {
    0: "Unterspannung jetzt",
    1: "Takt begrenzt jetzt",
    2: "gedrosselt jetzt",
    3: "Temperaturgrenze jetzt",
    16: "Unterspannung seit dem Start",
    17: "Takt begrenzt seit dem Start",
    18: "gedrosselt seit dem Start",
    19: "Temperaturgrenze seit dem Start",
}


def _read(path: Path) -> str | None:
    try:
        return path.read_text()
    except OSError:
        return None


def parse_cpu_times(stat_text: str) -> dict[str, tuple[int, int]]:
    """Gibt je CPU (cpu, cpu0, …) das Paar (aktiv, gesamt) zurück."""
    out = {}
    for line in stat_text.splitlines():
        if not line.startswith("cpu"):
            continue
        parts = line.split()
        vals = [int(v) for v in parts[1:]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        total = sum(vals[:8])
        out[parts[0]] = (total - idle, total)
    return out


def parse_meminfo(text: str) -> dict:
    kv = {}
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        num = rest.strip().split(" ")[0]
        if num.isdigit():
            kv[key] = int(num) * 1024
    total = kv.get("MemTotal", 0)
    avail = kv.get("MemAvailable", 0)
    return {"total": total, "available": avail, "used": total - avail,
            "swap_total": kv.get("SwapTotal", 0), "swap_used": kv.get("SwapTotal", 0) - kv.get("SwapFree", 0)}


def parse_net_dev(text: str) -> dict[str, tuple[int, int]]:
    out = {}
    for line in text.splitlines()[2:]:
        name, _, rest = line.partition(":")
        name = name.strip()
        if not name or name == "lo" or name.startswith(("veth", "docker", "br-")):
            continue
        f = rest.split()
        out[name] = (int(f[0]), int(f[8]))
    return out


def parse_throttled(text: str) -> dict:
    """`throttled=0x50005` → Wert und Klartext."""
    raw = text.strip().split("=")[-1]
    try:
        val = int(raw, 16)
    except ValueError:
        return {"raw": None, "flags": []}
    return {"raw": hex(val), "now": bool(val & 0xF), "flags": [t for b, t in THROTTLE_BITS.items() if val & (1 << b)]}


RAPL = Path("/sys/class/powercap/intel-rapl:0/energy_uj")       # PC (Intel und AMD): Energiezähler des CPU-Pakets
RAPL_MAX = Path("/sys/class/powercap/intel-rapl:0/max_energy_range_uj")
PMIC_RE = re.compile(r"^\s*([A-Z0-9_]+)_([AV])\s+\w+\(\d+\)=([\d.]+)[AV]\s*$")


def parse_pmic(text: str) -> dict:
    """`vcgencmd pmic_read_adc` (Raspberry Pi 5): Strom und Spannung je Leitung → Watt der CPU-Kerne (VDD_CORE) und gesamt."""
    amps: dict[str, float] = {}
    volts: dict[str, float] = {}
    for line in text.splitlines():
        m = PMIC_RE.match(line)
        if m:
            (amps if m.group(2) == "A" else volts)[m.group(1)] = float(m.group(3))
    watts = {k: amps[k] * volts[k] for k in amps if k in volts}
    if not watts:
        return {}
    return {"cpu_w": round(watts.get("VDD_CORE", 0.0), 2) if "VDD_CORE" in watts else None, "board_w": round(sum(watts.values()), 2)}


class Sampler:
    def __init__(self, interval: float = 2.0):
        self.interval = interval
        self.cpu: dict[str, float] = {}
        self.net = {"rx_bps": 0.0, "tx_bps": 0.0}
        self.power: dict = {}
        self._prev_rapl = None
        self._prev_cpu = None
        self._prev_net = None
        self._prev_t = None
        self._thread = None

    def sample(self) -> None:
        now = time.monotonic()
        stat = _read(PROC / "stat")
        if stat:
            cur = parse_cpu_times(stat)
            if self._prev_cpu:
                res = {}
                for k, (a, t) in cur.items():
                    pa, pt = self._prev_cpu.get(k, (a, t))
                    dt = t - pt
                    res[k] = round(100.0 * (a - pa) / dt, 1) if dt > 0 else 0.0
                self.cpu = res
            self._prev_cpu = cur
        dev = _read(PROC / "net/dev")
        if dev:
            cur_n = parse_net_dev(dev)
            rx = sum(v[0] for v in cur_n.values())
            tx = sum(v[1] for v in cur_n.values())
            if self._prev_net and self._prev_t:
                dt = now - self._prev_t
                if dt > 0:
                    self.net = {"rx_bps": max(0.0, (rx - self._prev_net[0]) / dt), "tx_bps": max(0.0, (tx - self._prev_net[1]) / dt)}
            self._prev_net = (rx, tx)
        self._sample_power(now)
        self._prev_t = now

    def _sample_power(self, now: float) -> None:
        """Stromverbrauch der CPU. PC: aus dem RAPL-Energiezähler, Pi 5: aus dem Strommesser (PMIC). Sonst nichts."""
        uj = _read(RAPL)
        if uj:
            e = int(uj)
            if self._prev_rapl:
                pe, pt = self._prev_rapl
                dt = now - pt
                de = e - pe
                if de < 0:                       # Zähler übergelaufen
                    de += int(_read(RAPL_MAX) or 0)
                if dt > 0 and de >= 0:
                    self.power = {"cpu_w": round(de / 1e6 / dt, 1), "source": "rapl"}
            self._prev_rapl = (e, now)
            return
        if is_raspberry_pi():
            r = run(["vcgencmd", "pmic_read_adc"], timeout=5)
            if r.ok:
                p = parse_pmic(r.out)
                if p.get("cpu_w") is not None:
                    self.power = {**p, "source": "pmic"}

    def start(self) -> None:
        if self._thread:
            return

        def loop():
            while True:
                try:
                    self.sample()
                except Exception:  # Messfehler dürfen den Dienst nie stoppen
                    pass
                time.sleep(self.interval)

        self._thread = threading.Thread(target=loop, name="sampler", daemon=True)
        self._thread.start()


SAMPLER = Sampler()


CPU_SENSORS = ("k10temp", "zenpower", "coretemp")   # Sensor im Prozessor: AMD, AMD (Zusatztreiber), Intel
CPU_LABELS = ("tdie", "package id 0", "tctl")       # bevorzugte Messwerte, der erste vorhandene gilt


def _millidegrees(path: Path) -> float | None:
    t = (_read(path) or "").strip()
    return int(t) / 1000 if t.lstrip("-").isdigit() else None


def _cpu_sensor() -> float | None:
    """Temperatur direkt aus dem Prozessor (PC). Viele Desktop-Mainboards melden keine thermal_zone, den Sensor gibt es trotzdem."""
    for hw in sorted((SYS / "class/hwmon").glob("hwmon*")):
        if (_read(hw / "name") or "").strip() not in CPU_SENSORS:
            continue
        labelled, values = {}, []
        for f in sorted(hw.glob("temp*_input")):
            c = _millidegrees(f)
            if c is None or not 0 < c < 150:
                continue
            values.append(c)
            label = (_read(f.with_name(f.name.replace("_input", "_label"))) or "").strip().lower()
            labelled[label] = c
        for name in CPU_LABELS:
            if name in labelled:
                return labelled[name]
        if values:
            return max(values)
    return None


def temperature() -> float | None:
    cpu = _cpu_sensor()
    if cpu is not None:
        return round(cpu, 1)
    zones = [_millidegrees(z / "temp") for z in (SYS / "class/thermal").glob("thermal_zone*")]
    zones = [z for z in zones if z is not None]
    return round(max(zones), 1) if zones else None


def fan_percent() -> int | None:
    for p in (SYS / "class/hwmon").glob("hwmon*/pwm1"):
        v = _read(p)
        if v and v.strip().isdigit():
            return round(int(v) * 100 / 255)
    return None


def model() -> str:
    m = _read(PROC / "device-tree/model")
    if m:
        return m.strip("\x00\n ")
    for f in ("product_name", "board_name"):
        v = _read(SYS / f"class/dmi/id/{f}")
        if v and v.strip():
            return v.strip()
    return "PC"


def is_raspberry_pi() -> bool:
    return "raspberry pi" in model().lower()


def disk(path: Path) -> dict | None:
    try:
        st = os.statvfs(path)
    except OSError:
        return None
    total = st.f_blocks * st.f_frsize
    free = st.f_bavail * st.f_frsize
    return {"path": str(path), "total": total, "used": total - free, "free": free}


def disks() -> list[dict]:
    """Systemlaufwerk und Datenordner, ohne doppelte Einträge, wenn beide auf demselben Laufwerk liegen."""
    seen, out = set(), []
    for p in (Path("/"), config.root()):
        try:
            dev = os.stat(p).st_dev
        except OSError:
            continue
        if dev in seen:
            continue
        seen.add(dev)
        d = disk(p)
        if d:
            out.append(d)
    return out


def ip_addresses() -> list[str]:
    r = run(["ip", "-j", "-4", "addr", "show", "scope", "global"], timeout=5)
    if not r.ok:
        return []
    try:
        data = json.loads(r.out)
    except ValueError:
        return []
    out = []
    for iface in data:
        name = iface.get("ifname", "")
        if name.startswith(("docker", "br-", "veth")):
            continue
        for a in iface.get("addr_info", []):
            out.append(a.get("local"))
    return [a for a in out if a]


def power_split(power: dict, cores: list[float]) -> dict:
    """Gemessen wird die ganze CPU. Auf die Kerne verteilt wird nach ihrer Auslastung, das ist eine Schätzung."""
    w = power.get("cpu_w")
    if w is None:
        return {"power_w": None, "cores_w": [], "board_w": None}
    total = sum(cores)
    cores_w = [round(w * c / total, 2) if total > 0 else round(w / len(cores), 2) for c in cores] if cores else []
    return {"power_w": w, "cores_w": cores_w, "board_w": power.get("board_w")}


def snapshot() -> dict:
    mem = parse_meminfo(_read(PROC / "meminfo") or "")
    up = _read(PROC / "uptime")
    load = _read(PROC / "loadavg")
    throttled = None
    if is_raspberry_pi():
        r = run(["vcgencmd", "get_throttled"], timeout=5)
        if r.ok:
            throttled = parse_throttled(r.out)
    cpu = SAMPLER.cpu
    cores = [v for k, v in sorted(cpu.items()) if k != "cpu"]
    return {
        "hostname": socket.gethostname(),
        "model": model(),
        "uptime_s": int(float(up.split()[0])) if up else None,
        "load": [float(x) for x in load.split()[:3]] if load else None,
        "cpu": {"total": cpu.get("cpu"), "cores": cores, "count": os.cpu_count(), **power_split(SAMPLER.power, cores)},
        "memory": mem,
        "temperature_c": temperature(),
        "fan_percent": fan_percent(),
        "throttled": throttled,
        "disks": disks(),
        "network": {**SAMPLER.net, "ips": ip_addresses()},
    }
