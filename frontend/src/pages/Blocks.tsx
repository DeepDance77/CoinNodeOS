import { useEffect, useState } from "react";
import { fmtDiff, get } from "../api";
import { locale, T } from "../i18n";

// Blockfunde und Glück: kompakter Abschnitt auf der Startseite. Daten nur, solange die Seite offen ist.

type Block = { hash: string | null; height: number | null; found_at: number | null; worker: string | null; reward: number | null; status: string; result: "good" | "bad" | "pending"; blocks_to_maturity: number | null; reject_reason: string | null };
type Round = { since: number | null; best_difficulty: number | null; best_worker: string | null; prev_best_difficulty: number | null };
type Coin = { app: string; symbol: string; name: string; reachable: boolean; blocks: Block[]; total: number; round: Round | null; difficulty: number | null; effort: number | null; price: { eur: number | null; usd: number | null } };
type Data = { coins: Coin[]; now: number };

const SHOW = 5;

/** Dauer ohne „vor“: 40 Min., 5 Std., 3 Tage */
function span(sec: number) {
  if (sec < 5400) return T(`${Math.max(1, Math.round(sec / 60))} Min.`, `${Math.max(1, Math.round(sec / 60))} min`);
  if (sec < 172800) return T(`${Math.round(sec / 3600)} Std.`, `${Math.round(sec / 3600)} h`);
  return T(`${Math.round(sec / 86400)} Tagen`, `${Math.round(sec / 86400)} days`);
}

function eur(v: number | null) {
  return v == null ? "" : v.toLocaleString(locale(), { style: "currency", currency: "EUR", maximumFractionDigits: v < 1 ? 4 : 2 });
}

function status(b: Block) {
  if (b.result === "bad") return <span className="chip bad"><span className="dot" />{T("Abgelehnt", "Rejected")}</span>;
  if (b.status === "mature") return <span className="chip ok"><span className="dot" />{T("Ausgezahlt", "Paid out")}</span>;
  if (b.result === "good")
    return <span className="chip ok"><span className="dot" />{b.blocks_to_maturity ? T(`Reift (${b.blocks_to_maturity} Blöcke)`, `Maturing (${b.blocks_to_maturity} blocks)`) : T("Angenommen", "Accepted")}</span>;
  return <span className="chip warn"><span className="dot" />{T("Wird geprüft", "Pending")}</span>;
}

export function BlocksCard() {
  const [d, setD] = useState<Data | null>(null);
  const [all, setAll] = useState(false);

  useEffect(() => {
    const load = () => get<Data>("/api/blocks").then(setD).catch(() => {});
    load();
    const t = window.setInterval(() => !document.hidden && load(), 60_000);
    return () => window.clearInterval(t);
  }, []);

  if (!d || d.coins.length === 0) return null;

  const rows = d.coins
    .flatMap((c) => c.blocks.map((b) => ({ c, b })))
    .sort((a, b) => (b.b.found_at ?? 0) - (a.b.found_at ?? 0));
  const good = rows.filter((r) => r.b.result === "good");
  const value = good.reduce((s, r) => s + (r.b.reward != null && r.c.price.eur != null ? r.b.reward * r.c.price.eur : 0), 0);
  const last = good[0];

  return (
    <section className="card stack-sm" aria-label={T("Blöcke und Glück", "Blocks and luck")}>
      <div className="section-head">
        <h2>{T("Blöcke und Glück", "Blocks and luck")}</h2>
        <span className="muted small">
          {good.length} {T(good.length === 1 ? "Block" : "Blöcke", good.length === 1 ? "block" : "blocks")}
          {value > 0 && ` · ${T("heute wert", "worth today")} ${eur(value)}`}
          {last?.b.found_at && ` · ${T("letzter vor", "last")} ${span(d.now - last.b.found_at)}${T("", " ago")} (${last.c.symbol})`}
        </span>
      </div>

      <div className="luck">
        {d.coins.map((c) => {
          const e = c.effort;
          const bestPct = c.round?.best_difficulty && c.difficulty ? (100 * c.round.best_difficulty) / c.difficulty : null;
          return (
            <div key={c.app} className="luck-row">
              <strong>{c.symbol}</strong>
              <div className="luck-bar" title={T("Aufwand der laufenden Runde", "Effort of the current round")}>
                <div className={`bar${e != null && e > 100 ? " over" : ""}`}><span style={{ width: `${Math.min(100, e ?? 0)}%` }} /></div>
                <span className="small">
                  {e == null ? (c.reachable ? T("Aufwand unbekannt", "Effort unknown") : T("App nicht erreichbar", "App unreachable"))
                    : `${T("Aufwand", "Effort")} ${Math.round(e).toLocaleString(locale())} %${c.round?.since ? ` · ${T("seit", "for")} ${span(d.now - c.round.since)}` : ""}`}
                </span>
              </div>
              <span className="muted small luck-best">
                {T("Beste Share", "Best share")} {c.round?.best_difficulty ? fmtDiff(c.round.best_difficulty) : "–"}
                {bestPct != null && ` · ${bestPct.toLocaleString(locale(), { maximumSignificantDigits: 2 })} % ${T("vom Block", "of a block")}`}
              </span>
            </div>
          );
        })}
      </div>

      {rows.length === 0 ? (
        <p className="muted small">{T("Noch kein Block gefunden. Der Aufwand zeigt, wie weit die laufende Runde ist: 100 % ist die durchschnittliche Arbeit für einen Block.", "No block found yet. The effort shows how far the current round is: 100 % is the average work needed for one block.")}</p>
      ) : (
        <>
          <ul className="block-list">
            {(all ? rows : rows.slice(0, SHOW)).map(({ c, b }) => (
              <li key={`${c.app}-${b.hash}`}>
                <span className="mono">{c.symbol} #{b.height ?? "?"}</span>
                <span className="muted small">{b.found_at ? new Date(b.found_at * 1000).toLocaleString(locale(), { dateStyle: "short", timeStyle: "short" }) : ""}{b.worker ? ` · ${b.worker}` : ""}</span>
                <span className="small">{b.reward != null ? `${b.reward.toLocaleString(locale(), { maximumFractionDigits: 4 })} ${c.symbol}` : ""}{b.reward != null && c.price.eur != null && b.result !== "bad" ? ` · ${eur(b.reward * c.price.eur)}` : ""}</span>
                {status(b)}
              </li>
            ))}
          </ul>
          {rows.length > SHOW && (
            <button type="button" className="linkish" onClick={() => setAll(!all)}>
              {all ? T("Weniger anzeigen", "Show less") : T(`Alle ${rows.length} anzeigen`, `Show all ${rows.length}`)}
            </button>
          )}
        </>
      )}
    </section>
  );
}
