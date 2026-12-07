CoinNodeOS (Beta)

**Neu in 0.2.0**
- Speicher & Backup: externe Laufwerke einbinden, auswerfen, formatieren; Node-Daten auf eine USB-SSD auslagern.
- Node-Backup auf einen Stick und Wiederherstellung auf einem anderen CoinNodeOS, ohne neu zu synchronisieren.
- USB-Installer für den PC: vom Stick starten, Festplatte wählen, CoinNodeOS wird darauf installiert.
- Auf dem Bildschirm steht die Adresse der Oberfläche, z. B. `http://192.168.178.45/`.

**Raspberry Pi 5:** `coinnodeos-…-pi-arm64.img.xz` mit dem Raspberry Pi Imager („Eigenes Image verwenden“) oder balenaEtcher auf eine SD-Karte schreiben, starten, dann die Adresse vom Bildschirm oder `http://coinnodeos.local` öffnen.

**PC (x86_64, UEFI):** `coinnodeos-…-pc-installer-amd64.img.xz` mit balenaEtcher auf einen USB-Stick schreiben, Secure Boot im BIOS ausschalten, vom Stick starten und den Anweisungen folgen. Wer lieber direkt auf eine SSD schreibt, nimmt `coinnodeos-…-pc-amd64.img.xz`.

**SSH:** Benutzer `coinnode`, Passwort `coinnode`. Beim ersten Login muss das Passwort geändert werden.

Geprüft beim Bau: Das PC-System und der Installer laufen in einer virtuellen Maschine durch, einschließlich Installation auf eine leere Platte. Auf echter Hardware ist diese Version noch nicht getestet.

Die Prüfsummen stehen jeweils in der `.sha256`-Datei.
