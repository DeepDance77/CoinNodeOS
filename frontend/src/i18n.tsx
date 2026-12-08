import { createContext, ReactNode, useContext, useState } from "react";
import { klog } from "./klog";

// Zweisprachig ohne Wörterbuch-Dateien: Jeder Text steht direkt als T("Deutsch", "English") im Code.

export type Lang = "de" | "en";

function initial(): Lang {
  // Der Kiosk startet mit ?lang=de (Sprache des Geräts)
  const fromUrl = new URLSearchParams(location.search).get("lang");
  try {
    const saved = localStorage.getItem("cnos-lang");
    if (saved === "de" || saved === "en") return saved;
  } catch {
    /* Speicher gesperrt: Sprache aus der Adresse oder des Browsers */
  }
  if (fromUrl === "de" || fromUrl === "en") return fromUrl;
  return navigator.language?.toLowerCase().startsWith("de") ? "de" : "en";
}

let current: Lang = initial();
export const getLang = () => current;
export const T = (de: string, en: string) => (current === "en" ? en : de);
export const locale = () => (current === "en" ? "en-GB" : "de-DE");

const Ctx = createContext<{ lang: Lang; setLang: (l: Lang) => void }>({ lang: current, setLang: () => {} });
export const useLang = () => useContext(Ctx);

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setState] = useState<Lang>(current);
  const setLang = (l: Lang) => {
    klog(`Sprache umgeschaltet auf ${l}`);
    current = l;
    try {
      localStorage.setItem("cnos-lang", l);
    } catch {
      /* egal */
    }
    document.documentElement.lang = l;
    setState(l);
  };
  document.documentElement.lang = lang;
  // key: alles neu zeichnen, wenn die Sprache wechselt
  return (
    <Ctx.Provider value={{ lang, setLang }}>
      <div key={lang} style={{ display: "contents" }}>
        {children}
      </div>
    </Ctx.Provider>
  );
}

export function LangSwitch() {
  const { lang, setLang } = useLang();
  return (
    <div className="lang" role="group" aria-label={T("Sprache", "Language")}>
      <button type="button" aria-pressed={lang === "de"} onClick={() => setLang("de")}>
        DE
      </button>
      <button type="button" aria-pressed={lang === "en"} onClick={() => setLang("en")}>
        EN
      </button>
    </div>
  );
}
