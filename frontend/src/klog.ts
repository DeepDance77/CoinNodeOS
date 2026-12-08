// Im Kiosk gibt es keine Entwicklerwerkzeuge: Meldungen der Seite gehen ins Systemprotokoll (und damit in die Diagnose).
export const isKiosk = new URLSearchParams(location.search).has("kiosk") || /\bWPE\b/.test(navigator.userAgent);

export function klog(msg: string) {
  if (!isKiosk) return;
  try {
    fetch("/api/kiosk/log", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CNOS": "1" },
      body: JSON.stringify({ msg }),
    }).catch(() => {});
  } catch {
    /* egal */
  }
}

function describe(t: EventTarget | null): string {
  const el = t as HTMLElement | null;
  if (!el || !el.tagName) return String(t);
  const text = (el.textContent || "").trim().slice(0, 24);
  return `${el.tagName.toLowerCase()}${el.id ? "#" + el.id : ""}${el.className && typeof el.className === "string" ? "." + el.className.split(" ")[0] : ""} "${text}"`;
}

export function installKioskLogging() {
  if (!isKiosk) return;
  klog(`Seite geladen: ${location.href} | ${navigator.userAgent} | Sprache ${navigator.language}`);
  window.addEventListener("error", (e) => klog(`Fehler: ${e.message} ${e.filename}:${e.lineno}`));
  window.addEventListener("unhandledrejection", (e) => klog(`Fehler (Promise): ${String(e.reason)}`));
  for (const type of ["pointerdown", "pointerup", "click"]) {
    document.addEventListener(type, (e) => klog(`${type} auf ${describe(e.target)}`), true);
  }
  installClickFallback();
}

// Der Kiosk-Browser meldet bei manchen Mäusen nur das Drücken, aber keinen Klick. Dann bleiben Knöpfe ohne
// Wirkung. Kommt nach dem Drücken kein Klick, löst die Seite ihn selbst aus.
const CLICKABLE = 'button, a[href], [role="button"], summary, label, input[type="checkbox"], input[type="radio"], input[type="submit"]';

function installClickFallback() {
  let pending: { el: HTMLElement; timer: number } | null = null;
  const cancel = () => {
    if (pending) window.clearTimeout(pending.timer);
    pending = null;
  };
  document.addEventListener(
    "pointerdown",
    (e) => {
      if (e.button !== 0) return;
      const el = (e.target as Element | null)?.closest?.(CLICKABLE) as HTMLElement | null;
      cancel();
      if (!el || (el as HTMLButtonElement).disabled) return;
      const timer = window.setTimeout(() => {
        if (pending?.el !== el) return;
        pending = null;
        klog(`Klick ersetzt auf ${describe(el)}`);
        el.click();
      }, 350);
      pending = { el, timer };
    },
    true,
  );
  document.addEventListener(
    "click",
    (e) => {
      if (pending && e.isTrusted && pending.el.contains(e.target as Node)) cancel();
    },
    true,
  );
}
