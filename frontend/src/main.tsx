import React from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./styles.css";

// Fehler sichtbar machen (im Kiosk landen sie im Protokoll)
window.addEventListener("error", (e) => console.error("CNOS-Fehler:", e.message, e.filename, e.lineno));
window.addEventListener("unhandledrejection", (e) => console.error("CNOS-Fehler (Promise):", String(e.reason)));

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
