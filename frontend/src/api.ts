// Zugriff auf die API von coinnoded. Änderungen schicken den Kopf X-CNOS mit (Schutz gegen fremde Webseiten).
import { getLang, locale, T } from "./i18n";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-Lang": getLang(), ...(method === "GET" ? {} : { "X-CNOS": "1" }) },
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
    const msg = typeof data?.detail === "string" ? data.detail : `${T("Fehler", "Error")} ${res.status}`;
    if (res.status === 401) window.dispatchEvent(new Event("cnos-logout"));
    throw new ApiError(res.status, msg);
  }
  return data as T;
}

export const get = <T,>(p: string) => call<T>("GET", p);
export const post = <T,>(p: string, b: unknown = {}) => call<T>("POST", p, b);
export const del = <T,>(p: string) => call<T>("DELETE", p);
export const put = <T,>(p: string, b: unknown = {}) => call<T>("PUT", p, b);

export type Disk = { path: string; total: number; used: number; free: number };
export type SystemInfo = {
  hostname: string;
  model: string;
  version: string;
  uptime_s: number | null;
  cpu: { total: number | null; cores: number[]; count: number; power_w?: number | null; cores_w?: number[]; board_w?: number | null };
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
export type Job = { id: string; kind: string; target: string; state: "running" | "done" | "failed"; log: string[]; progress: number | null; error: string | null; result?: unknown };
export type UpdateResult = { kind: "os" | "packages"; version: string; reboot: boolean; at: number; acked: boolean };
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
  return `${v.toLocaleString(locale(), { maximumFractionDigits: v < 10 && i > 0 ? 1 : 0 })} ${u[i]}`;
};

export const fmtUptime = (s: number | null) => {
  if (s == null) return "–";
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  if (d > 0) return `${d} ${d === 1 ? T("Tag", "day") : T("Tagen", "days")}`;
  if (h > 0) return `${h} ${T("Std.", "h")}`;
  return `${Math.max(1, Math.floor(s / 60))} min`;
};

export const fmtHash = (h: number | null | undefined) => {
  if (h == null) return "–";
  const u = ["H/s", "KH/s", "MH/s", "GH/s", "TH/s", "PH/s", "EH/s"];
  let i = 0;
  let v = h;
  while (v >= 1000 && i < u.length - 1) {
    v /= 1000;
    i++;
  }
  return `${v.toLocaleString(locale(), { maximumFractionDigits: v < 100 ? 2 : 1 })} ${u[i]}`;
};

export const fmtDiff = (d: number | string | null | undefined) => {
  if (d == null || d === "") return "–";
  if (typeof d === "string") return d;
  const u = ["", "K", "M", "G", "T", "P", "E"];
  let i = 0;
  let v = d;
  while (v >= 1000 && i < u.length - 1) {
    v /= 1000;
    i++;
  }
  return `${v.toLocaleString(locale(), { maximumFractionDigits: 2 })}${u[i]}`;
};

export const fmtAgo = (s: number | null | undefined) => {
  if (s == null) return "–";
  if (s < 90) return T(`vor ${Math.round(s)} s`, `${Math.round(s)} s ago`);
  if (s < 5400) return T(`vor ${Math.round(s / 60)} min`, `${Math.round(s / 60)} min ago`);
  return T(`vor ${Math.round(s / 3600)} Std.`, `${Math.round(s / 3600)} h ago`);
};

export type FleetMiner = {
  app: string;
  app_name: string;
  worker: string;
  ip: string | null;
  status: string;
  online: boolean;
  hashrate: number | null;
  hashrate_avg: number | null;
  accepted: number | null;
  rejected: number | null;
  best_share: number | null;
  last_share_ago: number | null;
  connected_for: number | null;
  blocks: number | null;
  user_agent: string;
  device: null | {
    model: string | null;
    asic: string | null;
    hostname: string | null;
    firmware: string | null;
    hashrate: number | null;
    temp: number | null;
    vr_temp: number | null;
    power: number | null;
    fan_rpm: number | null;
    fan_percent: number | null;
    best_diff: string | null;
    best_session_diff: string | null;
    uptime_s: number | null;
  };
};
export type Fleet = {
  updated: number;
  hashrate: number | null;
  hashrate_devices: number | null;
  power: number | null;
  workers_online: number;
  workers_total: number;
  pools: { app: string; name: string; reachable: boolean; hashrate: number | null; online: number }[];
  miners: FleetMiner[];
};
export type UpdateSummary = { os: { current: string; latest: string | null; update_available: boolean }; apps: { id: string; name: string; installed: string; available: string }[]; packages: number; count: number };
