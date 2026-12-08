import React from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { installKioskLogging } from "./klog";
import "./styles.css";

// Im Kiosk: Fehler und Klicks der Seite ins Systemprotokoll (für die Diagnose)
installKioskLogging();

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
