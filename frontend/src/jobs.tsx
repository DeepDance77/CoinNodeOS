import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { get, post, Job } from "./api";
import { T } from "./i18n";

// Laufende Aufträge (Installieren, Stoppen, Store laden) für alle Seiten. Fragt alle 1,5 s nach, solange etwas läuft.

type Ctx = {
  jobs: Record<string, Job>;
  run: (path: string, body?: unknown) => Promise<Job | null>;
  busy: (target: string) => Job | undefined;
  lastError: string | null;
  clearError: () => void;
  tick: number;
};

const JobsCtx = createContext<Ctx>(null as unknown as Ctx);
export const useJobs = () => useContext(JobsCtx);

export function JobsProvider({ children }: { children: ReactNode }) {
  const [jobs, setJobs] = useState<Record<string, Job>>({});
  const [lastError, setLastError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const timer = useRef<number | null>(null);

  // Antwortet das Gerät kurz nicht (z. B. Neustart der Oberfläche nach einem Update), weiter warten statt Fehler melden
  const misses = useRef<Record<string, number>>({});
  const poll = useCallback(async () => {
    const running = Object.values(jobs).filter((j) => j.state === "running");
    if (!running.length) return;
    const updated = await Promise.all(
      running.map((j) =>
        get<Job>(`/api/jobs/${j.id}`)
          .then((x) => {
            delete misses.current[j.id];
            return x;
          })
          .catch(() => {
            const n = (misses.current[j.id] = (misses.current[j.id] || 0) + 1);
            // Das OS-Update startet die Oberfläche am Ende neu: dann ist der Auftrag erledigt
            if (j.kind === "os-update" && n >= 3) return { ...j, state: "done" as const, progress: 100 };
            return n < 80 ? j : { ...j, state: "failed" as const, error: T("Verbindung verloren", "Connection lost") };
          }),
      ),
    );
    setJobs((prev) => {
      const next = { ...prev };
      for (const j of updated) {
        next[j.id] = j;
        if (j.state === "failed" && prev[j.id]?.state === "running") setLastError(j.error || T("Fehlgeschlagen", "Failed"));
      }
      return next;
    });
    if (updated.some((j) => j.state !== "running")) setTick((t) => t + 1);
  }, [jobs]);

  useEffect(() => {
    get<Job[]>("/api/jobs").then((list) => setJobs(Object.fromEntries(list.map((j) => [j.id, j])))).catch(() => {});
  }, []);

  useEffect(() => {
    if (timer.current) window.clearInterval(timer.current);
    timer.current = window.setInterval(poll, 1500);
    return () => {
      if (timer.current) window.clearInterval(timer.current);
    };
  }, [poll]);

  const run = useCallback(async (path: string, body?: unknown) => {
    try {
      const j = await post<Job>(path, body ?? {});
      setJobs((prev) => ({ ...prev, [j.id]: j }));
      return j;
    } catch (e) {
      setLastError((e as Error).message);
      return null;
    }
  }, []);

  const busy = useCallback((target: string) => Object.values(jobs).find((j) => j.target === target && j.state === "running"), [jobs]);

  return (
    <JobsCtx.Provider value={{ jobs, run, busy, lastError, clearError: () => setLastError(null), tick }}>
      {lastError && (
        <div className="toast" role="alert">
          <span>{lastError}</span>
          <button type="button" onClick={() => setLastError(null)} aria-label={T("Meldung schließen", "Close message")}>
            ×
          </button>
        </div>
      )}
      {children}
    </JobsCtx.Provider>
  );
}
