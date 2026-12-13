import { useState } from "react";
import { T } from "../i18n";
import { DISCORD_URL, DONATIONS } from "../support";
import { copyText } from "./Help";

// Reiter „Unterstützen“: freiwillige Spenden an das Projekt. Nur Anzeigen und Kopieren, sonst nichts.

export function Donate() {
  const [copied, setCopied] = useState<string | null>(null);

  async function copy(addr: string) {
    if (await copyText(addr)) {
      setCopied(addr);
      window.setTimeout(() => setCopied((c) => (c === addr ? null : c)), 2000);
    }
  }

  return (
    <div className="stack">
      <section className="hero">
        <div>
          <h1>{T("Unterstützen", "Support")}</h1>
          <p className="muted">
            {T(
              "CoinNodeOS und die Pool-Apps sind kostenlos und ohne Pool-Gebühr. Wenn dir das Projekt gefällt, freue ich mich über eine Spende. Sie ist freiwillig und nirgends Voraussetzung.",
              "CoinNodeOS and the pool apps are free and have no pool fee. If you like the project, I appreciate a donation. It is voluntary and never required.",
            )}
          </p>
        </div>
      </section>

      <div className="coins">
        {DONATIONS.map((d) => (
          <article key={d.coin} className="card coin">
            <header className="coin-head">
              <h2>{d.name} <span className="muted">{d.coin}</span></h2>
            </header>
            <code className="addr donate-addr">{d.address}</code>
            <div className="row">
              <button type="button" className="btn primary" onClick={() => copy(d.address)}>
                {copied === d.address ? T("Kopiert ✓", "Copied ✓") : T("Adresse kopieren", "Copy address")}
              </button>
            </div>
          </article>
        ))}
      </div>

      <p className="muted small">
        {T(
          "Prüfe nach dem Einfügen in deiner Wallet die ersten und letzten Zeichen der Adresse. Ich frage nie per Nachricht nach Spenden, und diese Adressen ändern sich nur mit einem Update von CoinNodeOS.",
          "After pasting into your wallet, check the first and last characters of the address. I never ask for donations by message, and these addresses only change with a CoinNodeOS update.",
        )}
        {DISCORD_URL && (
          <>
            {" "}
            {T("Danke sagen oder Fragen stellen kannst du auch im ", "You can also say thanks or ask questions in the ")}
            <a href={DISCORD_URL} target="_blank" rel="noopener noreferrer">Discord</a>.
          </>
        )}
      </p>
    </div>
  );
}
