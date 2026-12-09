"""Externe Laufwerke: erkennen, einbinden, auswerfen, formatieren.

Eingebundene Laufwerke landen unter /mnt/coinnodeos/<UUID> und bekommen einen Eintrag in /etc/fstab
(mit nofail, damit der Start nicht hängt, wenn ein Laufwerk fehlt).

Schutz für App-Daten: Ist ein Laufwerk nicht eingebunden, ist sein leerer Einhängepunkt unveränderbar (chattr +i).
Docker kann dort dann keine Ordner anlegen, und eine Node startet nicht versehentlich leer auf der SD-Karte.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from . import config
from .i18n import L
from .run import run

MOUNT_BASE = Path(os.environ.get("COINNODEOS_MOUNTS", "/mnt/coinnodeos"))
FSTAB = Path(os.environ.get("COINNODEOS_FSTAB", "/etc/fstab"))
BEGIN, END = "# coinnodeos-drives-begin", "# coinnodeos-drives-end"
UUID_RE = re.compile(r"^[A-Za-z0-9-]{4,64}$")
DEV_RE = re.compile(r"^/dev/[a-z0-9]+$")
LABEL_RE = re.compile(r"^[A-Za-z0-9_-]{1,16}$")
SUPPORTED = {"ext4", "ext3", "ext2", "xfs", "btrfs", "exfat", "vfat", "ntfs", "ntfs3"}
POSIX_FS = {"ext4", "ext3", "ext2", "xfs", "btrfs"}   # nur hier dürfen App-Daten liegen (Rechte, Links)


class StorageError(Exception):
    pass


def _lsblk() -> list[dict]:
    r = run(["lsblk", "-J", "-b", "-o", "NAME,PATH,PKNAME,SIZE,TYPE,FSTYPE,LABEL,UUID,MOUNTPOINT,TRAN,MODEL,VENDOR,RM,RO"], timeout=15)
    if not r.ok:
        raise StorageError(L("Laufwerke lassen sich nicht auflisten: ", "Cannot list drives: ") + r.err.strip()[:200])
    return json.loads(r.out).get("blockdevices", [])


def _flatten(devs: list[dict], parent: dict | None = None) -> list[dict]:
    out = []
    for d in devs:
        d = dict(d)
        d["_disk"] = parent or d
        out.append(d)
        out.extend(_flatten(d.get("children") or [], parent or d))
    return out


def _system_disks(flat: list[dict]) -> set[str]:
    """Laufwerke, auf denen das System läuft (/, /boot, /boot/firmware, /boot/efi)."""
    sys = set()
    for d in flat:
        if d.get("mountpoint") in ("/", "/boot", "/boot/firmware", "/boot/efi"):
            sys.add(d["_disk"]["path"])
    return sys


def _usage(path: str) -> dict | None:
    try:
        st = os.statvfs(path)
    except OSError:
        return None
    total = st.f_blocks * st.f_frsize
    free = st.f_bavail * st.f_frsize
    return {"total": total, "used": total - free, "free": free}


def mount_point(uuid: str) -> Path:
    if not UUID_RE.match(uuid):
        raise StorageError(L("Ungültige Kennung.", "Invalid ID."))
    return MOUNT_BASE / uuid


def drives() -> list[dict]:
    """Alle Laufwerke mit ihren Partitionen. Systemlaufwerke werden markiert und sind nicht änderbar."""
    flat = _flatten(_lsblk())
    system = _system_disks(flat)
    known = config.load().get("drives", {})
    out = []
    for disk in [d for d in flat if d.get("type") == "disk" and d is d["_disk"]]:
        name = disk.get("name", "")
        if name.startswith(("loop", "zram", "ram", "sr")) or not int(disk.get("size") or 0):
            continue
        parts = []
        children = [c for c in flat if c["_disk"] is disk and c is not disk and c.get("type") in ("part", "crypt", "lvm")]
        for p in children or ([disk] if disk.get("fstype") else []):
            uuid = p.get("uuid")
            mp = p.get("mountpoint")
            parts.append({
                "path": p["path"], "size": int(p.get("size") or 0), "fstype": p.get("fstype"), "label": p.get("label"),
                "uuid": uuid, "mountpoint": mp, "usage": _usage(mp) if mp else None,
                "managed": bool(uuid and uuid in known), "auto_mount": bool(uuid and known.get(uuid, {}).get("auto_mount")),
                "supported": (p.get("fstype") or "") in SUPPORTED, "posix": (p.get("fstype") or "") in POSIX_FS,
                "apps": apps_on(uuid) if uuid and UUID_RE.match(uuid) else [],
            })
        out.append({
            "path": disk["path"], "size": int(disk.get("size") or 0),
            "model": " ".join(x for x in ((disk.get("vendor") or "").strip(), (disk.get("model") or "").strip()) if x),
            "tran": disk.get("tran"), "removable": str(disk.get("rm")) in ("1", "True", "true"),
            "system": disk["path"] in system, "partitions": parts,
        })
    return out


def find_partition(uuid: str) -> tuple[dict, dict]:
    for disk in drives():
        for p in disk["partitions"]:
            if p["uuid"] == uuid:
                return disk, p
    raise StorageError(L("Laufwerk nicht gefunden. Ist es angeschlossen?", "Drive not found. Is it connected?"))


def _fs_options(fstype: str) -> tuple[str, str]:
    if fstype in ("vfat", "exfat"):
        return fstype, "defaults,nofail,noatime,uid=1000,gid=1000,umask=0002,x-systemd.device-timeout=10s"
    if fstype in ("ntfs", "ntfs3"):
        return "ntfs3", "defaults,nofail,noatime,uid=1000,gid=1000,umask=0002,x-systemd.device-timeout=10s"
    return fstype, "defaults,nofail,noatime,x-systemd.device-timeout=10s"


def _write_fstab() -> None:
    known = config.load().get("drives", {})
    lines = [BEGIN]
    for uuid, d in sorted(known.items()):
        if d.get("auto_mount") and d.get("fstype") in SUPPORTED:
            fstype, opts = _fs_options(d["fstype"])
            lines.append(f"UUID={uuid} {mount_point(uuid)} {fstype} {opts} 0 2")
    lines.append(END)
    text = FSTAB.read_text(encoding="utf-8") if FSTAB.exists() else ""
    if BEGIN in text and END in text:
        before = text[: text.index(BEGIN)]
        after = text[text.index(END) + len(END):].lstrip("\n")
    else:
        before, after = text if text.endswith("\n") or not text else text + "\n", ""
    new = before + "\n".join(lines) + "\n" + after
    tmp = FSTAB.with_name(FSTAB.name + ".coinnodeos-tmp")
    tmp.write_text(new, encoding="utf-8")
    os.replace(tmp, FSTAB)
    _write_docker_order(known)
    run(["systemctl", "daemon-reload"], timeout=30)


SYSTEMD_DIR = Path(os.environ.get("COINNODEOS_SYSTEMD_DIR", "/etc/systemd/system"))


def mount_unit(mp: Path) -> str:
    """Name der systemd-Einheit für einen Einhängepunkt (wie `systemd-escape --path --suffix=mount`)."""
    parts = [p for p in str(mp).split("/") if p]
    esc = []
    for part in parts:
        out = ""
        for i, ch in enumerate(part):
            if ch.isalnum() or ch in ":_" or (ch == "." and i > 0):
                out += ch
            else:
                out += "".join(f"\\x{b:02x}" for b in ch.encode())
        esc.append(out)
    return "-".join(esc) + ".mount"


def _write_docker_order(known: dict) -> None:
    """Docker startet erst, wenn die Laufwerke eingebunden sind (oder ihr Warten aufgegeben wurde).
    Sonst starten Apps vor ihrem Laufwerk und hängen."""
    units = [mount_unit(mount_point(u)) for u, d in sorted(known.items()) if d.get("auto_mount") and d.get("fstype") in SUPPORTED]
    drop = SYSTEMD_DIR / "docker.service.d" / "coinnodeos-drives.conf"
    try:
        if not units:
            drop.unlink(missing_ok=True)
            return
        drop.parent.mkdir(parents=True, exist_ok=True)
        drop.write_text("# Von CoinNodeOS geschrieben: erst Laufwerke einbinden, dann Docker starten\n[Unit]\nAfter=" + " ".join(units) + "\n")
    except OSError:
        pass


def _protect(mp: Path) -> None:
    """Leeren Einhängepunkt anlegen und unveränderbar machen (siehe oben)."""
    mp.mkdir(parents=True, exist_ok=True)
    if not os.path.ismount(mp):
        run(["chattr", "+i", str(mp)], timeout=10)


def is_mounted(uuid: str) -> bool:
    return os.path.ismount(mount_point(uuid))


def mount(uuid: str, auto_mount: bool = True) -> dict:
    disk, part = find_partition(uuid)
    if disk["system"]:
        raise StorageError(L("Das ist das Systemlaufwerk.", "That is the system drive."))
    fstype = part["fstype"] or ""
    if fstype not in SUPPORTED:
        raise StorageError(L(f"Das Dateisystem „{fstype or 'unbekannt'}“ wird nicht unterstützt. Formatiere das Laufwerk zuerst.", f"The file system \"{fstype or 'unknown'}\" is not supported. Format the drive first."))
    if part["mountpoint"] and part["mountpoint"] != str(mount_point(uuid)):
        run(["umount", part["path"]], timeout=60)
    mp = mount_point(uuid)

    def rec(d):
        d.setdefault("drives", {})[uuid] = {"label": part["label"] or "", "fstype": fstype, "auto_mount": auto_mount,
                                            "model": disk["model"], "size": part["size"]}
    config.update(rec)
    _write_fstab()
    _protect(mp)
    if not os.path.ismount(mp):
        fs, opts = _fs_options(fstype)
        r = run(["mount", "-t", fs, "-o", opts.replace("nofail,", "").replace(",x-systemd.device-timeout=10s", ""), f"UUID={uuid}", str(mp)], timeout=120)
        if not r.ok:
            raise StorageError(L("Einbinden fehlgeschlagen: ", "Mounting failed: ") + (r.err or r.out).strip()[:300])
    if fstype in POSIX_FS:
        run(["chown", "1000:1000", str(mp)], timeout=10)
    return {"uuid": uuid, "mountpoint": str(mp)}


def apps_on(uuid: str) -> list[str]:
    prefix = str(mount_point(uuid)) + "/"
    return [a for a, rec in config.load()["installed"].items() if str(rec.get("data_dir", "")).startswith(prefix)]


def unmount(uuid: str, forget: bool = False) -> None:
    using = apps_on(uuid)
    if using:
        raise StorageError(L("Auf diesem Laufwerk liegen Daten von ", "This drive holds data of ") + ", ".join(using) + L(". Verschiebe oder entferne diese Apps zuerst.", ". Move or remove these apps first."))
    mp = mount_point(uuid)
    run(["sync"], timeout=300)
    if os.path.ismount(mp):
        r = run(["umount", str(mp)], timeout=120)
        if not r.ok:
            raise StorageError(L("Auswerfen fehlgeschlagen, das Laufwerk wird noch benutzt: ", "Eject failed, the drive is still in use: ") + (r.err or r.out).strip()[:200])

    def rec(d):
        drv = d.setdefault("drives", {})
        if forget:
            drv.pop(uuid, None)
        elif uuid in drv:
            drv[uuid]["auto_mount"] = False
    config.update(rec)
    _write_fstab()
    if forget:
        run(["chattr", "-i", str(mp)], timeout=10)
        try:
            mp.rmdir()
        except OSError:
            pass


def format_disk(path: str, label: str, confirm: str, log=print) -> dict:
    """Löscht ein ganzes Laufwerk und legt eine ext4-Partition an. confirm muss der Gerätename sein."""
    if not DEV_RE.match(path) or confirm != path:
        raise StorageError(L("Zur Bestätigung muss der Gerätename genau eingegeben werden.", "To confirm, type the device name exactly."))
    if not LABEL_RE.match(label):
        raise StorageError(L("Name: 1 bis 16 Zeichen, nur Buchstaben, Ziffern, - und _.", "Name: 1 to 16 characters, only letters, digits, - and _."))
    disk = next((d for d in drives() if d["path"] == path), None)
    if not disk:
        raise StorageError(L("Laufwerk nicht gefunden.", "Drive not found."))
    if disk["system"]:
        raise StorageError(L("Das Systemlaufwerk kann nicht formatiert werden.", "The system drive cannot be formatted."))
    for p in disk["partitions"]:
        if p["uuid"] and apps_on(p["uuid"]):
            raise StorageError(L("Auf diesem Laufwerk liegen noch App-Daten.", "This drive still holds app data."))
    for p in disk["partitions"]:
        if p["mountpoint"]:
            r = run(["umount", p["path"]], timeout=120)
            if not r.ok:
                raise StorageError(L(f"{p['path']} lässt sich nicht aushängen.", f"{p['path']} cannot be unmounted."))
        if p["uuid"]:
            config.update(lambda d, u=p["uuid"]: d.setdefault("drives", {}).pop(u, None))
    log(L(f"Lösche {path}", f"Wiping {path}"))
    steps = [
        ["wipefs", "-a", path],
        ["sgdisk", "--zap-all", path],
        ["sgdisk", "-n", "1:0:0", "-t", "1:8300", "-c", f"1:{label}", path],
        ["partprobe", path],
        ["udevadm", "settle"],
    ]
    for cmd in steps:
        r = run(cmd, timeout=120)
        if not r.ok and cmd[0] not in ("partprobe", "udevadm"):
            raise StorageError(L(f"{cmd[0]} ist fehlgeschlagen: ", f"{cmd[0]} failed: ") + (r.err or r.out).strip()[:200])
    part = f"{path}p1" if path[-1].isdigit() else f"{path}1"
    log(L(f"Lege Dateisystem auf {part} an", f"Creating file system on {part}"))
    r = run(["mkfs.ext4", "-F", "-L", label, part], timeout=1800)
    if not r.ok:
        raise StorageError(L("Formatieren fehlgeschlagen: ", "Formatting failed: ") + (r.err or r.out).strip()[-300:])
    run(["udevadm", "settle"], timeout=60)
    r = run(["blkid", "-s", "UUID", "-o", "value", part], timeout=20)
    uuid = r.out.strip()
    if not uuid:
        raise StorageError(L("Das neue Dateisystem wurde nicht gefunden.", "The new file system was not found."))
    log(L("Binde das Laufwerk ein", "Mounting the drive"))
    _write_fstab()
    return mount(uuid)


def mount_known(log=print) -> None:
    """Beim Start: bekannte Laufwerke einbinden, falls systemd das noch nicht getan hat, und Einhängepunkte schützen."""
    MOUNT_BASE.mkdir(parents=True, exist_ok=True)
    _write_docker_order(config.load().get("drives", {}))
    for uuid, d in config.load().get("drives", {}).items():
        mp = mount_point(uuid)
        _protect(mp)
        if d.get("auto_mount") and not os.path.ismount(mp):
            r = run(["mount", str(mp)], timeout=60)
            log(f"{uuid}: {'eingebunden' if r.ok else 'fehlt'}")
