import { useEffect, useRef, useState } from "react";
import { T } from "./i18n";

// Silvester-Feuerwerk: nur vom 31.12. bis einschließlich 01.01. (Uhrzeit des Geräts, das die Seite zeigt),
// ab dem 02.01. verschwindet es von selbst. Leicht gehalten: ein Canvas, wenige Funken, ~30 Bilder/s,
// pausiert im Hintergrund-Tab, klickt nichts weg und lässt sich mit einem Knopf ausschalten.
// Zum Ansehen außerhalb der Zeit: ?feuerwerk=1 an die Adresse hängen.

const OFF_KEY = "cnos-fireworks-off";

export function fireworksActive(now = new Date()): boolean {
  if (new URLSearchParams(location.search).has("feuerwerk")) return true;
  const m = now.getMonth(), d = now.getDate();
  return (m === 11 && d === 31) || (m === 0 && d === 1);
}

function season(now = new Date()): string {
  return String(now.getMonth() === 0 ? now.getFullYear() - 1 : now.getFullYear());
}

type P = { x: number; y: number; vx: number; vy: number; life: number; max: number; hue: number; rocket: boolean };

export function Fireworks() {
  const [on, setOn] = useState(() => {
    try {
      return fireworksActive() && localStorage.getItem(OFF_KEY) !== season();
    } catch {
      return fireworksActive();
    }
  });
  const ref = useRef<HTMLCanvasElement>(null);

  // Um Mitternacht des 02.01. von selbst aus, auch wenn die Seite offen bleibt.
  useEffect(() => {
    const t = window.setInterval(() => {
      if (!fireworksActive()) setOn(false);
    }, 60_000);
    return () => window.clearInterval(t);
  }, []);

  useEffect(() => {
    if (!on) return;
    const cv = ref.current;
    const ctx = cv?.getContext("2d");
    if (!cv || !ctx) return;
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    let w = 0, h = 0;
    const resize = () => {
      w = cv.width = window.innerWidth;
      h = cv.height = window.innerHeight;
    };
    resize();
    window.addEventListener("resize", resize);
    const ps: P[] = [];
    let last = 0, next = 0, raf = 0;

    const launch = () => {
      ps.push({ x: w * (0.15 + Math.random() * 0.7), y: h, vx: (Math.random() - 0.5) * 1.5, vy: -(h / 95 + Math.random() * 3), life: 0, max: 60, hue: Math.random() * 360, rocket: true });
    };
    const burst = (p: P) => {
      const n = 46 + Math.floor(Math.random() * 20);
      for (let i = 0; i < n; i++) {
        const a = (i / n) * Math.PI * 2, s = 1.5 + Math.random() * 3;
        ps.push({ x: p.x, y: p.y, vx: Math.cos(a) * s, vy: Math.sin(a) * s, life: 0, max: 45 + Math.random() * 25, hue: p.hue + (Math.random() - 0.5) * 40, rocket: false });
      }
    };

    const frame = (t: number) => {
      raf = requestAnimationFrame(frame);
      if (document.hidden || t - last < 33) return;   // ~30 Bilder pro Sekunde reichen
      last = t;
      if (t > next && ps.filter((p) => p.rocket).length < 3) {
        launch();
        next = t + 700 + Math.random() * 1600;
      }
      ctx.clearRect(0, 0, w, h);
      ctx.globalCompositeOperation = "lighter";
      for (let i = ps.length - 1; i >= 0; i--) {
        const p = ps[i];
        p.life++;
        p.x += p.vx;
        p.y += p.vy;
        p.vy += p.rocket ? 0.12 : 0.05;
        if (!p.rocket) {
          p.vx *= 0.985;
          p.vy *= 0.985;
        }
        if (p.rocket && (p.vy >= -1 || p.life > p.max)) {
          burst(p);
          ps.splice(i, 1);
          continue;
        }
        if (!p.rocket && p.life > p.max) {
          ps.splice(i, 1);
          continue;
        }
        const alpha = p.rocket ? 1 : 1 - p.life / p.max;
        ctx.fillStyle = `hsla(${p.hue}, 100%, ${p.rocket ? 80 : 65}%, ${alpha})`;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.rocket ? 2.6 : 2.4, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalCompositeOperation = "source-over";
    };
    if (!reduce) raf = requestAnimationFrame(frame);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
    };
  }, [on]);

  if (!on) return null;
  const newYear = new Date().getMonth() === 0;
  return (
    <>
      <canvas ref={ref} className="fireworks" aria-hidden="true" />
      <div className="fireworks-chip">
        <span>{newYear ? T("🎆 Frohes neues Jahr!", "🎆 Happy New Year!") : T("🎆 Guten Rutsch!", "🎆 Happy New Year's Eve!")}</span>
        <button
          type="button"
          className="btn small"
          onClick={() => {
            try {
              localStorage.setItem(OFF_KEY, season());
            } catch {
              /* egal */
            }
            setOn(false);
          }}
        >
          {T("Feuerwerk aus", "Fireworks off")}
        </button>
      </div>
    </>
  );
}
