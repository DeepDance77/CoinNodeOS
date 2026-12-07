// Zugriff auf die API von coinnoded. Änderungen schicken den Kopf X-CNOS mit (Schutz gegen fremde Webseiten).

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(method === "GET" ? {} : { "X-CNOS": "1" }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await res.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  if (!res.ok) {
    const msg = typeof data?.detail === "string" ? data.detail : `Fehler ${res.status}`;
    if (res.status === 401) window.dispatchEvent(new Event("cnos-logout"));
    throw new ApiError(res.status, msg);
  }
  return data as T;
}

export const get = <T,>(p: string) => call<T>("GET", p);
export const post = <T,>(p: string, b: unknown = {}) => call<T>("POST", p, b);
export const del = <T,>(p: string) => call<T>("DELETE", p);

export type Disk = { path: string; total: number; used: number; free: number };
export type SystemInfo = {
  hostname: string;
  model: string;
  version: string;
  uptime_s: number | null;
  cpu: { total: number | null; cores: number[]; count: number };
  memory: { total: number; used: number; available: number };
  temperature_c: number | null;
  fan_percent: number | null;
  throttled: { raw: string | null; now?: boolean; flags: string[] } | null;
  disks: Disk[];
  network: { rx_bps: number; tx_bps: number; ips: string[] };
};
export type InstalledApp = {
  id: string;
  name: string;
  version: string;
  port: number | null;
  ports: number[];
  has_icon: boolean;
  status: "running" | "starting" | "partial" | "restarting" | "stopped" | "unknown" | "drive_missing";
  data_dir?: string;
  mem: number | null;
  cpu: number | null;
};
export type CatalogApp = {
  id: string;
  store: string;
  store_name: string;
  name: string;
  version: string;
  tagline: string;
  description: string;
  port: number | null;
  ports: number[];
  has_icon: boolean;
  installed: boolean;
  installed_version: string | null;
};
export type Store = { id: string | null; name: string; url: string; loaded: boolean; apps: number };
export type Job = { id: string; kind: string; target: string; state: "running" | "done" | "failed"; log: string[]; error: string | null };
export type Tailscale = { installed: boolean; state?: string; auth_url?: string | null; name?: string; ips?: string[]; tailnet?: string; peers?: number; error?: string };

export const fmtBytes = (n: number | null | undefined) => {
  if (n == null) return "–";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  let v = n;
  while (v >= 1000 && i < u.length - 1) {
    v /= 1000;
    i++;
  }
  return `${v.toLocaleString("de-DE", { maximumFractionDigits: v < 10 && i > 0 ? 1 : 0 })} ${u[i]}`;
};

export const fmtUptime = (s: number | null) => {
  if (s == null) return "–";
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  if (d > 0) return `${d} ${d === 1 ? "Tag" : "Tagen"}`;
  if (h > 0) return `${h} Std.`;
  return `${Math.max(1, Math.floor(s / 60))} Min.`;
};
