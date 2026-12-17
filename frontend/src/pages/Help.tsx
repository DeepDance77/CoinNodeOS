import { useState } from "react";
import { T } from "../i18n";
import { DISCORD_ADMIN, DISCORD_URL, GITHUB_ISSUES_URL } from "../support";

export async function copyText(text: string): Promise<boolean> {
  // Im Heimnetz läuft die Seite über http; dort gibt es navigator.clipboard oft nicht.
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    /* weiter mit dem alten Weg */
  }
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.setAttribute("readonly", "");
  ta.style.position = "fixed";
  ta.style.opacity = "0";
  document.body.appendChild(ta);
  ta.select();
  const ok = document.execCommand("copy");
  document.body.removeChild(ta);
  return ok;
}

export function HelpSection() {
  const [report, setReport] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  async function load() {
    setMsg(null);
    const r = await fetch("/api/diagnostics", { headers: { "X-Lang": "de" } });
    const text = r.ok ? await r.text() : T("Diagnose konnte nicht erstellt werden.", "Could not create the diagnostics.");
    setReport(text);
    return text;
  }

  async function copy() {
    const text = report ?? (await load());
    setMsg((await copyText(text)) ? T("Kopiert. Füge es im Discord in deinen Beitrag ein.", "Copied. Paste it into your post on Discord.") : T("Kopieren ging nicht. Markiere den Text unten von Hand.", "Copying failed. Select the text below by hand."));
  }

  function download() {
    const go = (text: string) => {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
      a.download = `coinnodeos-diagnose-${new Date().toISOString().slice(0, 10)}.txt`;
      a.click();
      URL.revokeObjectURL(a.href);
    };
    if (report) go(report);
    else load().then(go);
  }

  return (
    <section className="card stack-sm" id="hilfe">
      <h2>{T("Hilfe und Support", "Help and support")}</h2>
      <p className="muted">
        {T(
          "Fragen und Probleme gehören in den Discord. Hänge die Diagnose an, dann geht die Hilfe schneller. Sie enthält keine Passwörter, Schlüssel oder Auszahlungsadressen.",
          "Questions and problems go to the Discord. Attach the diagnostics so help is faster. They contain no passwords, keys or payout addresses.",
        )}
      </p>
      <div className="row">
        {DISCORD_URL ? (
          <a className="btn primary" href={DISCORD_URL} target="_blank" rel="noreferrer">{T("Zum Discord", "Open Discord")}</a>
        ) : (
          <span className="muted small">{T("Der Discord-Link kommt mit dem nächsten Update.", "The Discord link comes with the next update.")}</span>
        )}
        <a className="btn" href={GITHUB_ISSUES_URL} target="_blank" rel="noreferrer">{T("Fehler auf GitHub melden", "Report a bug on GitHub")}</a>
      </div>
      <div className="row">
        <button type="button" className="btn" onClick={copy}>{T("Diagnose kopieren", "Copy diagnostics")}</button>
        <button type="button" className="btn" onClick={download}>{T("Als Datei speichern", "Save as file")}</button>
        <button type="button" className="btn small" onClick={load}>{T("Anzeigen", "Show")}</button>
      </div>
      {msg && <p className="success">{msg}</p>}
      {report && <pre className="log tall">{report}</pre>}
      <p className="hint">{T("Niemand vom Support fragt dich nach Passwörtern, Seeds oder privaten Schlüsseln. Wer das tut, ist ein Betrüger.", "Nobody from support will ever ask for passwords, seeds or private keys. Anyone who does is a scammer.")}{" "}
        {T(`Der einzige Admin im Discord heißt ${DISCORD_ADMIN}. Prüfe den Namen genau.`, `The only admin on Discord is ${DISCORD_ADMIN}. Check the name carefully.`)}</p>
      <p className="muted small legal">
        {T(
          "CoinNodeOS ist ein privates, kostenloses Hobbyprojekt ohne kommerzielle Absicht. Umbrel und umbrelOS sind Marken der Umbrel, Inc.; 5tratumOS, Raspberry Pi, Bitcoin, Bitaxe, NerdQAxe und alle weiteren genannten Namen gehören ihren jeweiligen Inhabern und werden nur beschreibend genannt. CoinNodeOS ist unabhängig und steht in keiner Verbindung zu ihnen.",
          "CoinNodeOS is a private, free, non-commercial hobby project. Umbrel and umbrelOS are trademarks of Umbrel, Inc.; 5tratumOS, Raspberry Pi, Bitcoin, Bitaxe, NerdQAxe and all other names mentioned belong to their respective owners and are used for descriptive purposes only. CoinNodeOS is independent and not affiliated with any of them.",
        )}
      </p>
    </section>
  );
}
