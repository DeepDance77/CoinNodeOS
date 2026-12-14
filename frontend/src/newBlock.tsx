import { useEffect, useState } from "react";
import { get, post } from "./api";
import { locale, T } from "./i18n";

// Hinweis „Neuer Block gefunden“ oben in der Oberfläche. Kein Hintergrunddienst und keine Push-Nachricht:
// geprüft wird nur, solange CoinNodeOS offen ist. Wegklicken gilt für alle Geräte.

type Block = { height: number | null; found_at: number | null; reward: number | null; result: "good" | "bad" | "pending" };
type Coin = { symbol: string; name: string; blocks: Block[] };
type Data = { coins: Coin[]; seen_at: number };
type Hit = { coin: Coin; b: Block };

export function NewBlockBanner() {
  const [hits, setHits] = useState<Hit[]>([]);

  useEffect(() => {
    const load = () =>
      get<Data>("/api/blocks")
        .then((d) =>
          setHits(
            d.coins
              .flatMap((coin) => coin.blocks.map((b) => ({ coin, b })))
              .filter((h) => h.b.result !== "bad" && (h.b.found_at ?? 0) > d.seen_at)
              .sort((a, b) => (b.b.found_at ?? 0) - (a.b.found_at ?? 0)),
          ),
        )
        .catch(() => {});
    load();
    const t = window.setInterval(() => !document.hidden && load(), 5 * 60_000);
    return () => window.clearInterval(t);
  }, []);

  if (hits.length === 0) return null;
  const dismiss = () => {
    setHits([]);
    post("/api/blocks/seen").catch(() => {});
  };
  const amount = (h: Hit) => (h.b.reward != null ? ` · ${h.b.reward.toLocaleString(locale(), { maximumFractionDigits: 8 })} ${h.coin.symbol}` : "");

  return (
    <div className="banner block-found" role="status">
      <b>
        🎉 {hits.length === 1 ? T("Neuer Block gefunden!", "New block found!") : T(`${hits.length} neue Blöcke gefunden!`, `${hits.length} new blocks found!`)}
      </b>
      <ul>
        {hits.slice(0, 5).map((h, i) => (
          <li key={i}>
            {h.coin.name} ({h.coin.symbol}){h.b.height != null ? ` · ${T("Höhe", "height")} ${h.b.height.toLocaleString(locale())}` : ""}
            {amount(h)}
            {h.b.found_at ? ` · ${new Date(h.b.found_at * 1000).toLocaleString(locale(), { dateStyle: "short", timeStyle: "short" })}` : ""}
          </li>
        ))}
      </ul>
      <div className="row">
        <a className="btn" href="#/start" onClick={dismiss}>{T("Ansehen", "View")}</a>
        <button className="btn primary" onClick={dismiss}>OK</button>
      </div>
    </div>
  );
}
