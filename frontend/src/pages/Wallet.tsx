import { useEffect, useState } from "react";
import { get, InstalledApp } from "../api";
import { T } from "../i18n";

// Wallets zu den Coins der Pool-Apps. Nur Links auf die offiziellen Seiten der Projekte:
// Gefälschte Wallet-Seiten sind die häufigste Art, Coins zu stehlen. Nichts davon läuft im Gerät.

type Link = { label: [string, string]; url: string; kind: "list" | "web" | "desktop" };
type Coin = { app: string; symbol: string; name: string; links: Link[]; note?: [string, string] };

const COINS: Coin[] = [
  {
    app: "ppc-solo-bitcoin", symbol: "BTC", name: "Bitcoin",
    links: [{ label: ["Wallet-Auswahl auf bitcoin.org", "Wallet chooser on bitcoin.org"], url: "https://bitcoin.org/en/choose-your-wallet", kind: "list" }],
  },
  {
    app: "ppc-solo-pool", symbol: "PPC", name: "Peercoin",
    links: [
      { label: ["Offizielle Wallets", "Official wallets"], url: "https://www.peercoin.net/wallet", kind: "list" },
      { label: ["Web-Wallet", "Web wallet"], url: "https://wallet.peercoin.net", kind: "web" },
    ],
    note: ["Achtung: Auf GitHub gibt es nachgemachte Peercoin-Wallets unter fremdem Namen. Echt ist nur github.com/peercoin.", "Careful: there are fake Peercoin wallets on GitHub under other names. Only github.com/peercoin is genuine."],
  },
  {
    app: "ppc-solo-digibyte", symbol: "DGB", name: "DigiByte",
    links: [
      { label: ["Offizielle Downloads", "Official downloads"], url: "https://digibyte.io/downloads", kind: "list" },
      { label: ["DigiByte Core (GitHub)", "DigiByte Core (GitHub)"], url: "https://github.com/DigiByte-Core/digibyte/releases", kind: "desktop" },
    ],
  },
  {
    app: "ppc-solo-ecash", symbol: "XEC", name: "eCash",
    links: [
      { label: ["Offizielle Wallet-Liste", "Official wallet list"], url: "https://e.cash/wallets", kind: "list" },
      { label: ["Cashtab Web-Wallet", "Cashtab web wallet"], url: "https://cashtab.com", kind: "web" },
    ],
  },
  {
    app: "ppc-solo-bitcoincash", symbol: "BCH", name: "Bitcoin Cash",
    links: [
      { label: ["Wallets auf bitcoincash.org", "Wallets on bitcoincash.org"], url: "https://bitcoincash.org/en/wallets/", kind: "list" },
      { label: ["Electron Cash (Desktop)", "Electron Cash (desktop)"], url: "https://electroncash.org", kind: "desktop" },
    ],
  },
  {
    app: "ppc-solo-bitcoinsilver", symbol: "BTCS", name: "Bitcoin Silver",
    links: [
      { label: ["Offizielle Seite mit Wallets", "Official site with wallets"], url: "https://bitcoinsilver.top", kind: "list" },
      { label: ["Bitcoin Silver Core (GitHub)", "Bitcoin Silver Core (GitHub)"], url: "https://github.com/bitcoin-silver/core", kind: "desktop" },
    ],
    note: ["Achtung: Ein älteres, anderes „Bitcoin Silver“ (2018) ist nicht dieser Coin. Deine App nutzt Bitcoin Silver Core von github.com/bitcoin-silver.", "Careful: an older, different “Bitcoin Silver” (2018) is not this coin. Your app uses Bitcoin Silver Core from github.com/bitcoin-silver."],
  },
  {
    app: "ppc-solo-fractalbitcoin", symbol: "FB", name: "Fractal Bitcoin",
    links: [
      { label: ["Offizielle Seite", "Official site"], url: "https://fractalbitcoin.io", kind: "list" },
      { label: ["UniSat Wallet (Browser & Handy)", "UniSat Wallet (browser & phone)"], url: "https://fractal.unisat.io/download", kind: "web" },
    ],
    note: ["Achtung: Fractal-Adressen sehen genauso aus wie Bitcoin-Adressen (1…, 3…, bc1q…). Nimm eine Adresse aus einer Wallet, die Fractal Bitcoin unterstützt, z. B. UniSat im Fractal-Modus.", "Careful: Fractal addresses look exactly like Bitcoin addresses (1…, 3…, bc1q…). Use an address from a wallet that supports Fractal Bitcoin, e.g. UniSat in Fractal mode."],
  },
  {
    app: "ppc-solo-cheetahcoin", symbol: "CHTA", name: "Cheetahcoin",
    links: [
      { label: ["Offizielle Seite", "Official site"], url: "https://www.cheetahcoin.org", kind: "list" },
      { label: ["Cheetahcoin Core (GitHub)", "Cheetahcoin Core (GitHub)"], url: "https://github.com/ShorelineCrypto/Cheetahcoin/releases", kind: "desktop" },
    ],
    note: ["Kleines Community-Projekt mit wenig Handel. Wallets nur von cheetahcoin.org oder github.com/ShorelineCrypto laden.", "Small community project with little trading. Only download wallets from cheetahcoin.org or github.com/ShorelineCrypto."],
  },
  {
    app: "ppc-solo-emark", symbol: "DEM", name: "Deutsche eMark",
    links: [
      { label: ["eMark-Wallet (GitHub-Releases)", "eMark wallet (GitHub releases)"], url: "https://github.com/emarkproject/DEM/releases", kind: "desktop" },
      { label: ["eMark-Quellcode (GitHub)", "eMark source (GitHub)"], url: "https://github.com/emarkproject/eMark", kind: "list" },
    ],
    note: ["Alter Hobby-Coin (2013) mit wenig Handel. Wallets nur von github.com/emarkproject laden.", "Old hobby coin (2013) with little trading. Only download wallets from github.com/emarkproject."],
  },
  {
    app: "ppc-solo-bitcoinsv", symbol: "BSV", name: "Bitcoin SV",
    links: [
      { label: ["ElectrumSV (Desktop-Wallet)", "ElectrumSV (desktop wallet)"], url: "https://electrumsv.io", kind: "desktop" },
      { label: ["Wallets laut BSV Association", "Wallets per BSV Association"], url: "https://www.bsvblockchain.org/features/electrum-sv", kind: "list" },
    ],
    note: ["Achtung: BSV-Adressen beginnen mit 1… und sehen aus wie Bitcoin-Adressen. Nimm eine Adresse aus einer BSV-Wallet und lade ElectrumSV nur von electrumsv.io.", "Careful: BSV addresses start with 1… and look like Bitcoin addresses. Use an address from a BSV wallet and only download ElectrumSV from electrumsv.io."],
  },
  {
    app: "ppc-solo-bch2", symbol: "BCH2", name: "Bitcoin Cash II",
    links: [
      { label: ["Wallet-Downloads", "Wallet downloads"], url: "https://bch2.org/download", kind: "list" },
      { label: ["Web-Wallet", "Web wallet"], url: "https://wallet.bch2.org", kind: "web" },
    ],
    note: ["Junges Projekt (2026). Die Links stammen aus der Ankündigung des Projekts.", "Young project (2026). Links are taken from the project's announcement."],
  },
];

const KIND: Record<Link["kind"], [string, string]> = {
  list: ["Übersicht", "Overview"],
  web: ["im Browser", "in the browser"],
  desktop: ["für den PC", "for the PC"],
};

export function Wallet() {
  const [installed, setInstalled] = useState<Set<string> | null>(null);

  useEffect(() => {
    get<InstalledApp[]>("/api/apps").then((a) => setInstalled(new Set(a.map((x) => x.id)))).catch(() => setInstalled(new Set()));
  }, []);

  const coins = [...COINS].sort((a, b) => Number(installed?.has(b.app) ?? 0) - Number(installed?.has(a.app) ?? 0));

  return (
    <div className="stack">
      <section className="hero">
        <div>
          <h1>Wallet</h1>
          <p className="muted">
            {T(
              "Wallets für die Coins deiner Pool-Apps. Alle Links führen auf die offiziellen Seiten der Projekte.",
              "Wallets for the coins of your pool apps. All links go to the projects' official sites.",
            )}
          </p>
        </div>
      </section>

      <p className="hint">
        {T(
          "⚠️ Gib deine Seed-Phrase nie auf einer Seite ein, die du über eine Anzeige, eine Nachricht oder einen fremden Link gefunden hast. Web-Wallets eignen sich für kleine Beträge, größere Beträge gehören in eine Wallet auf deinem PC oder eine Hardware-Wallet.",
          "⚠️ Never enter your seed phrase on a site you reached through an ad, a message or someone else's link. Web wallets are fine for small amounts; larger amounts belong in a wallet on your PC or a hardware wallet.",
        )}
      </p>

      <div className="coins">
        {coins.map((c) => (
          <article key={c.app} className="card coin">
            <header className="coin-head">
              <h2>{c.name} <span className="muted">{c.symbol}</span></h2>
              {installed?.has(c.app) && <span className="chip ok"><span className="dot" />{T("App installiert", "App installed")}</span>}
            </header>
            <ul className="wallet-links">
              {c.links.map((l) => (
                <li key={l.url}>
                  <a href={l.url} target="_blank" rel="noopener noreferrer">{T(l.label[0], l.label[1])}</a>
                  <span className="muted small">{T(KIND[l.kind][0], KIND[l.kind][1])} · {new URL(l.url).host}</span>
                </li>
              ))}
            </ul>
            {c.note && <p className="muted small">{T(c.note[0], c.note[1])}</p>}
          </article>
        ))}
      </div>
    </div>
  );
}
