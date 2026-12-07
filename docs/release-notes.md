Erste Version von CoinNodeOS (Beta).

**Raspberry Pi 5:** `…-pi.img.xz` mit dem Raspberry Pi Imager („Eigenes Image verwenden“) oder balenaEtcher auf eine SD-Karte schreiben, starten, dann `http://coinnodeos.local` öffnen.

**PC (x86_64, UEFI):** `…-pc-amd64.img.xz` mit balenaEtcher auf eine SSD oder einen USB-Stick schreiben. Secure Boot im BIOS ausschalten.

**SSH:** Benutzer `coinnode`, Passwort `coinnode`. Beim ersten Login muss das Passwort geändert werden.

Geprüft beim Bau: Das PC-Image startet in einer virtuellen Maschine, und die Oberfläche antwortet. Im Pi-Image sind CoinNodeOS, Docker, Tailscale, der 4-KB-Kernel und die Speicher-Statistik eingerichtet. Auf echter Hardware ist diese Version noch nicht getestet.

Die Prüfsummen stehen jeweils in der `.sha256`-Datei.
