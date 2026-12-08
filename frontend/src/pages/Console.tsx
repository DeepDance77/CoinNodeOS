import { PasswordInput } from "./parts";
import { FormEvent, useEffect, useRef, useState } from "react";
import { FitAddon } from "@xterm/addon-fit";
import { Terminal } from "@xterm/xterm";
import "@xterm/xterm/css/xterm.css";
import { post } from "../api";
import { T } from "../i18n";

// Konsole: eine Shell als root auf dem Gerät. Vor jedem Öffnen wird das Passwort der Oberfläche abgefragt.
export default function Console() {
  const [ticket, setTicket] = useState<string | null>(null);
  const [pw, setPw] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [closed, setClosed] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  async function open(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    try {
      const r = await post<{ ticket: string }>("/api/console/ticket", { password: pw });
      setPw("");
      setClosed(false);
      setTicket(r.ticket);
    } catch (e) {
      setErr((e as Error).message);
    }
  }

  useEffect(() => {
    if (!ticket || !box.current) return;
    const term = new Terminal({ cursorBlink: true, fontSize: 14, fontFamily: "ui-monospace, Menlo, monospace", theme: { background: "#0a0d1c" }, scrollback: 5000 });
    const fit = new FitAddon();
    term.loadAddon(fit);
    term.open(box.current);
    fit.fit();
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/api/console/ws?ticket=${encodeURIComponent(ticket)}`);
    ws.binaryType = "arraybuffer";
    const sendSize = () => ws.readyState === WebSocket.OPEN && ws.send(JSON.stringify({ resize: [term.rows, term.cols] }));
    ws.onopen = () => {
      sendSize();
      term.focus();
    };
    ws.onmessage = (ev) => term.write(typeof ev.data === "string" ? ev.data : new Uint8Array(ev.data));
    ws.onclose = () => {
      term.write(`\r\n\x1b[33m${T("Verbindung beendet.", "Connection closed.")}\x1b[0m\r\n`);
      setClosed(true);
    };
    const sub = term.onData((d) => ws.readyState === WebSocket.OPEN && ws.send(d));
    const onResize = () => {
      fit.fit();
      sendSize();
    };
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      sub.dispose();
      ws.close();
      term.dispose();
    };
  }, [ticket]);

  return (
    <div className="stack">
      <section className="hero">
        <div>
          <h1>{T("Konsole", "Console")}</h1>
          <p className="muted">
            {T("Eine Kommandozeile als root direkt auf dem Gerät. Was du hier eingibst, wird sofort ausgeführt.", "A root command line directly on the device. Whatever you type here runs immediately.")}
          </p>
        </div>
        <a className="btn" href="#/einstellungen">{T("Zurück", "Back")}</a>
      </section>
      {(!ticket || closed) && (
        <form className="card stack-sm narrow" onSubmit={open}>
          <label htmlFor="con-pw">{T("Passwort der Oberfläche", "Interface password")}</label>
          <PasswordInput id="con-pw" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} required autoFocus />
          <button type="submit" className="btn primary">{closed ? T("Neu verbinden", "Reconnect") : T("Konsole öffnen", "Open console")}</button>
          {err && <p className="error">{err}</p>}
        </form>
      )}
      {ticket && <div ref={box} className="terminal" />}
    </div>
  );
}
