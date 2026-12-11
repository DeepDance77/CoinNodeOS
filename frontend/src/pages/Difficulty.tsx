import { useEffect, useMemo, useState } from "react";
import { fmtDiff, fmtHash, get, put } from "../api";
import { locale, T } from "../i18n";

// Vergleich der Coins aus den installierten Pool-Apps: Difficulty, Belohnung, Kurs und was das für die eigene
// Flotte bedeutet. Gerechnet wird, als würde die ganze Flotte nur diesen einen Coin minen.

type Node = { state: string | null; synced: boolean; height: number | null; difficulty: number | null; difficulty_source: string | null; reward: number | null; network_hashrate: number | null };
type Coin = { app: string; symbol: string; name: string; node: Node | null; price: { eur: number | null; usd: number | null; change_24h: number | null } };
type Energy = { price_kwh: number | null; currency: "eur" | "usd"; power_w: number | null; hashrate_ths: number | null };
type Data = { coins: Coin[]; prices_at: number | null; prices_error: string | null; source: string; fleet: { hashrate: number | null; power: number | null; workers_online: number }; energy: Energy };

const TWO32 = 2 ** 32;

function money(v: number | null | undefined, cur: string) {
  if (v == null || !isFinite(v)) return "–";
  const a = Math.abs(v);
  const digits = a === 0 ? 2 : a >= 1 ? 2 : Math.min(8, Math.max(2, 1 - Math.floor(Math.log10(a)) + 1));
  return v.toLocaleString(locale(), { style: "currency", currency: cur.toUpperCase(), minimumFractionDigits: Math.min(2, digits), maximumFractionDigits: digits });
}

function amount(v: number | null | undefined) {
  if (v == null) return "–";
  return v.toLocaleString(locale(), { maximumFractionDigits: v >= 100 ? 2 : 6 });
}

function duration(days: number) {
  if (!isFinite(days)) return "–";
  const h = days * 24;
  if (h < 1) return T(`${Math.max(1, Math.round(h * 60))} Min.`, `${Math.max(1, Math.round(h * 60))} min`);
  if (h < 48) return T(`${Math.round(h)} Std.`, `${Math.round(h)} h`);
  if (days < 60) return T(`${Math.round(days)} Tage`, `${Math.round(days)} days`);
  if (days < 730) return T(`${Math.round(days / 30.4)} Monate`, `${Math.round(days / 30.4)} months`);
  const y = days / 365;
  return T(`${y.toLocaleString(locale(), { maximumFractionDigits: y < 100 ? 1 : 0 })} Jahre`, `${y.toLocaleString(locale(), { maximumFractionDigits: y < 100 ? 1 : 0 })} years`);
}

function pct(p: number) {
  if (p >= 0.995) return "> 99 %";
  const v = p * 100;
  return `${v.toLocaleString(locale(), { maximumSignificantDigits: v < 1 ? 2 : 3 })} %`;
}

export function Difficulty() {
  const [d, setD] = useState<Data | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [form, setForm] = useState({ price: "", power: "", hashrate: "" });
  const [cur, setCur] = useState<"eur" | "usd">("eur");
  const [saved, setSaved] = useState(false);

  const load = (refresh = false) =>
    get<Data>(`/api/coins${refresh ? "?refresh=true" : ""}`)
      .then((x) => {
        setD(x);
        setErr(null);
        return x;
      })
      .catch((e) => setErr(e.message));

  useEffect(() => {
    load().then((x) => {
      if (!x) return;
      const e = x.energy;
      setCur(e.currency);
      setForm({ price: e.price_kwh == null ? "" : String(e.price_kwh).replace(".", T(",", ".")), power: e.power_w == null ? "" : String(e.power_w), hashrate: e.hashrate_ths == null ? "" : String(e.hashrate_ths).replace(".", T(",", ".")) });
    });
    const t = window.setInterval(() => !document.hidden && load(), 60_000);
    return () => window.clearInterval(t);
  }, []);

  const num = (s: string) => {
    const v = parseFloat(s.replace(",", "."));
    return isFinite(v) && v >= 0 ? v : null;
  };
  const priceKwh = num(form.price);
  const hashrate = num(form.hashrate) != null ? num(form.hashrate)! * 1e12 : d?.fleet.hashrate ?? null;
  const power = num(form.power) ?? d?.fleet.power ?? null;
  const costDay = priceKwh != null && power != null ? (power / 1000) * 24 * priceKwh : null;

  async function save() {
    await put("/api/coins/energy", { price_kwh: priceKwh, currency: cur, power_w: num(form.power), hashrate_ths: num(form.hashrate) }).catch((e) => setErr(e.message));
    setSaved(true);
    window.setTimeout(() => setSaved(false), 2000);
  }

  const rows = useMemo(() => {
    if (!d) return [];
    return d.coins
      .map((c) => {
        const n = c.node;
        const price = c.price[cur];
        const blocksDay = n?.difficulty && hashrate ? (hashrate * 86400) / (n.difficulty * TWO32) : null;
        const blockValue = n?.reward != null && price != null ? n.reward * price : null;
        const incomeDay = blocksDay != null && blockValue != null ? blocksDay * blockValue : null;
        const net = incomeDay != null && costDay != null ? incomeDay - costDay : null;
        return { c, n, price, blocksDay, blockValue, incomeDay, net };
      })
      .sort((a, b) => (b.net ?? b.incomeDay ?? -Infinity) - (a.net ?? a.incomeDay ?? -Infinity));
  }, [d, cur, hashrate, costDay]);

  const best = rows.find((r) => r.incomeDay != null);

  return (
    <div className="stack">
      <section className="hero">
        <div>
          <h1>Difficulty</h1>
          <p className="muted">
            {T(
              "Welcher Coin lohnt sich gerade für deine Miner? Gerechnet, als würde deine ganze Flotte nur diesen einen Coin minen.",
              "Which coin pays off for your miners right now? Calculated as if your whole fleet mined only this one coin.",
            )}
          </p>
        </div>
        <div className="lang" role="group" aria-label={T("Währung", "Currency")}>
          {(["eur", "usd"] as const).map((c) => (
            <button key={c} type="button" aria-pressed={cur === c} onClick={() => setCur(c)}>
              {c.toUpperCase()}
            </button>
          ))}
        </div>
      </section>

      {err && <p className="error">{err}</p>}

      <section className="card stack-sm">
        <h2>{T("Deine Werte", "Your values")}</h2>
        <div className="energy-form">
          <label>
            <span>{T(`Strompreis pro kWh (${cur.toUpperCase()})`, `Electricity price per kWh (${cur.toUpperCase()})`)}</span>
            <input inputMode="decimal" placeholder={T("z. B. 0,32", "e.g. 0.32")} value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })} />
          </label>
          <label>
            <span>{T("Leistung der Miner (Watt)", "Miner power (watts)")}</span>
            <input inputMode="decimal" placeholder={d?.fleet.power ? `${Math.round(d.fleet.power)} (${T("gemessen", "measured")})` : T("z. B. 120", "e.g. 120")} value={form.power} onChange={(e) => setForm({ ...form, power: e.target.value })} />
          </label>
          <label>
            <span>{T("Hashrate (TH/s)", "Hashrate (TH/s)")}</span>
            <input inputMode="decimal" placeholder={d?.fleet.hashrate ? `${(d.fleet.hashrate / 1e12).toLocaleString(locale(), { maximumFractionDigits: 2 })} (${T("Flotte", "fleet")})` : T("z. B. 1,2", "e.g. 1.2")} value={form.hashrate} onChange={(e) => setForm({ ...form, hashrate: e.target.value })} />
          </label>
        </div>
        <div className="row">
          <button type="button" className="btn primary" onClick={save}>{saved ? T("Gespeichert", "Saved") : T("Speichern", "Save")}</button>
          <span className="muted small">
            {T("Leer lassen = Werte deiner Miner verwenden.", "Leave empty to use your miners' values.")}{" "}
            {hashrate ? `${T("Gerechnet mit", "Using")} ${fmtHash(hashrate)}` : T("Keine Hashrate bekannt.", "No hashrate known.")}
            {costDay != null && ` · ${T("Strom", "Power")} ${money(costDay, cur)} ${T("pro Tag", "per day")}`}
          </span>
        </div>
      </section>

      {d && d.coins.length === 0 && (
        <p className="empty">{T("Noch keine Pool-App installiert. Installiere im App Store eine Pool-App, dann erscheint ihr Coin hier.", "No pool app installed yet. Install a pool app from the App Store and its coin shows up here.")}</p>
      )}

      <div className="coins">
        {rows.map(({ c, n, price, blocksDay, blockValue, incomeDay, net }) => (
          <article key={c.app} className={`card coin${best && best.c.app === c.app ? " best" : ""}`}>
            <header className="coin-head">
              <div>
                <h2>{c.name} <span className="muted">{c.symbol}</span></h2>
                {best && best.c.app === c.app && <span className="chip ok"><span className="dot" />{T("Lohnt sich gerade am meisten", "Best right now")}</span>}
              </div>
              <div className="coin-price">
                <strong>{price != null ? money(price, cur) : T("kein Kurs", "no price")}</strong>
                {c.price.change_24h != null && (
                  <small className={c.price.change_24h >= 0 ? "up" : "down"}>
                    {c.price.change_24h >= 0 ? "▲" : "▼"} {Math.abs(c.price.change_24h).toLocaleString(locale(), { maximumFractionDigits: 1 })} % 24h
                  </small>
                )}
              </div>
            </header>
            {!n || n.difficulty == null ? (
              <p className="muted">{T("Keine Daten von der Node. Läuft die App?", "No data from the node. Is the app running?")}</p>
            ) : (
              <>
                {!n.synced && <p className="hint">{T("Node synchronisiert noch, die Werte sind vorläufig.", "Node is still syncing, values are preliminary.")}</p>}
                <dl className="facts">
                  <dt>Difficulty</dt>
                  <dd>{fmtDiff(n.difficulty)}</dd>
                  <dt>{T("Belohnung pro Block", "Reward per block")}</dt>
                  <dd>
                    {n.reward != null ? `${amount(n.reward)} ${c.symbol}` : "–"}
                    {blockValue != null && <> = <strong>{money(blockValue, cur)}</strong></>}
                  </dd>
                  <dt>{T("Ø Zeit bis zu einem Block", "Avg. time to a block")}</dt>
                  <dd>{blocksDay ? duration(1 / blocksDay) : "–"}</dd>
                  <dt>{T("Chance auf einen Block heute", "Chance of a block today")}</dt>
                  <dd>{blocksDay ? pct(1 - Math.exp(-blocksDay)) : "–"}</dd>
                  <dt>{T("Ø Ertrag pro Tag", "Avg. income per day")}</dt>
                  <dd>{money(incomeDay, cur)}{incomeDay != null && <span className="muted"> · {money(incomeDay * 30, cur)} {T("pro Monat", "per month")}</span>}</dd>
                  {costDay != null && (
                    <>
                      <dt>{T("Nach Stromkosten pro Tag", "After power cost per day")}</dt>
                      <dd className={net != null && net < 0 ? "down" : "up"}>{money(net, cur)}</dd>
                    </>
                  )}
                </dl>
              </>
            )}
          </article>
        ))}
      </div>

      {d && d.coins.length > 0 && (
        <p className="muted small">
          {T(
            "Solo-Mining ist Glückssache: Die Zahlen sind Durchschnittswerte über lange Zeit. Ein Block kann morgen kommen oder erst viel später. Difficulty und Belohnung kommen aus deinen eigenen Nodes, die Kurse von ",
            "Solo mining is luck: the numbers are long-term averages. A block can come tomorrow or much later. Difficulty and reward come from your own nodes, prices from ",
          )}
          {d.source}
          {d.prices_at ? ` (${T("Stand", "as of")} ${new Date(d.prices_at * 1000).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" })})` : ""}.
          {d.prices_error && ` ${T("Kurse gerade nicht abrufbar.", "Prices currently unavailable.")}`}{" "}
          <button type="button" className="linkish" onClick={() => load(true)}>{T("Jetzt aktualisieren", "Refresh now")}</button>
        </p>
      )}
    </div>
  );
}
