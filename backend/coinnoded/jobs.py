"""Lange Aufgaben (App installieren, Store laden) laufen im Hintergrund. Die Oberfläche fragt den Stand ab."""
from __future__ import annotations

import threading
import time
import uuid

from .i18n import LANG, L

_jobs: dict[str, dict] = {}
_busy: set[str] = set()
_lock = threading.Lock()
MAX_JOBS = 50


class Busy(Exception):
    pass


def start(kind: str, target: str, fn) -> dict:
    """fn(log) erledigt die Arbeit; log(text) hängt eine Zeile an. Pro Ziel läuft nur eine Aufgabe."""
    with _lock:
        if target in _busy:
            raise Busy(L(f"Für {target} läuft schon eine Aufgabe.", f"A task is already running for {target}."))
        _busy.add(target)
        job = {"id": uuid.uuid4().hex[:12], "kind": kind, "target": target, "state": "running",
               "log": [], "progress": None, "error": None, "result": None, "started": time.time(), "finished": None}
        _jobs[job["id"]] = job
        if len(_jobs) > MAX_JOBS:
            for old in sorted(_jobs.values(), key=lambda j: j["started"])[: len(_jobs) - MAX_JOBS]:
                if old["state"] != "running":
                    _jobs.pop(old["id"], None)

    def log(text: str) -> None:
        with _lock:
            job["log"].extend(line for line in text.splitlines() if line.strip())
            del job["log"][:-200]

    def progress(p: float) -> None:
        with _lock:
            job["progress"] = max(0, min(100, int(p)))

    log.progress = progress  # Fortschritt in Prozent, wenn die Arbeit ihn kennt
    lang = LANG.get()

    def runner():
        LANG.set(lang)
        try:
            res = fn(log)
            state, err = "done", None
            if isinstance(res, dict):
                with _lock:
                    job["result"] = res
        except Exception as e:  # Fehler landen im Auftrag, nicht im Dienst
            state, err = "failed", str(e)
        with _lock:
            job["state"], job["error"], job["finished"] = state, err, time.time()
            if state == "done" and job["progress"] is not None:
                job["progress"] = 100
            _busy.discard(target)

    threading.Thread(target=runner, name=f"job-{job['id']}", daemon=True).start()
    return dict(job)


def get(job_id: str) -> dict | None:
    with _lock:
        j = _jobs.get(job_id)
        return {**j, "log": list(j["log"])} if j else None


def active() -> list[dict]:
    with _lock:
        return [{**j, "log": list(j["log"][-5:])} for j in _jobs.values() if j["state"] == "running"]


def last_finished(kind: str, max_age: float = 86400) -> dict | None:
    """Zuletzt beendeter Auftrag einer Art, z. B. damit „Backup fertig“ auch nach dem Neuladen der Seite sichtbar ist."""
    now = time.time()
    with _lock:
        done = [j for j in _jobs.values() if j["kind"] == kind and j["state"] != "running" and now - (j["finished"] or 0) < max_age]
        j = max(done, key=lambda x: x["finished"], default=None)
        return {**j, "log": list(j["log"][-5:])} if j else None


def wait(job_id: str, timeout: float = 10) -> dict | None:
    """Nur für Tests."""
    end = time.time() + timeout
    while time.time() < end:
        j = get(job_id)
        if j and j["state"] != "running":
            return j
        time.sleep(0.02)
    return get(job_id)
