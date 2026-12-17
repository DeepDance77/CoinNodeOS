<p align="center"><img src="docs/logo.svg" width="120" alt="CoinNodeOS"></p>

# CoinNodeOS

Ein schlankes Linux-System für Coin-Nodes, gemacht für den **Raspberry Pi 5 (8 GB)** und normale **PCs**. CoinNodeOS ist das Zuhause der **DeepDance Solo Pools**: genau auf diese Apps abgestimmt, mit Flotten-Übersicht, Difficulty-Vergleich und Block-Hinweis, die direkt mit den Pools zusammenarbeiten. Es ist eine reine Weboberfläche:

- Flotten-Übersicht: Gesamt-Hashrate und jeder Miner (Hashrate, Temperatur, Leistung, Shares, beste Difficulty) aus den Pool-Apps und von Bitaxe/NerdQAxe
- Apps und Nodes aus App-Stores installieren (im gleichen Format wie umbrelOS, z. B. der [DeepDance Solo Pools Store](https://github.com/DeepDance77/deepdance-solo-pools-store))
- Auslastung sehen: CPU, RAM, Temperatur, Drosselung und Unterspannung beim Pi, Speicher, Netzwerk, RAM pro App
- Externe Laufwerke einbinden (USB-Stick, USB-SSD, Festplatte) und Node-Daten darauf auslagern
- Node-Backup auf einen Stick und Wiederherstellung auf einem anderen CoinNodeOS, ohne neu zu synchronisieren
- Fernzugriff mit Tailscale, WLAN für Pi und PC
- Kiosk: die Oberfläche direkt am Monitor des Geräts (ab Werk aus)
- Konsole im Browser (ab Werk aus, Passwort vor jedem Öffnen)
- Hilfe: Diagnose zum Kopieren für den Discord-Support
- Login mit Passwort, Oberfläche auf Deutsch und Englisch
- SSH-Zugang in den Einstellungen (an/aus, Passwort, Schlüssel)
- Updates für CoinNodeOS (auch zurück auf ältere Versionen), Apps und Debian-Pakete, immer mit Rückfrage

Jeder Miner meldet sich direkt bei der Node an, die er minen soll, zum Beispiel `stratum+tcp://<IP-des-Pi>:9876` für Peercoin.

**Status:** Version 0.4, Beta.

## Hilfe und Support

Fragen und Probleme gerne im [CoinNodeOS-Discord](https://discord.gg/Bw8VhQfkSX). Der einzige Admin dort heißt **DeepDance1977**. Niemand vom Team fragt dich nach Passwörtern, Seed-Phrasen oder Geld.

Fehler im Programm kannst du auch als [Issue auf GitHub](../../issues) melden.

## Installation

Die fertigen Images liegen unter [Releases](../../releases).

### Raspberry Pi 5 (SD-Karte)

1. `coinnodeos-…-pi.img.xz` herunterladen.
2. Mit dem [Raspberry Pi Imager](https://www.raspberrypi.com/software/) („Eigenes Image verwenden“) oder balenaEtcher auf eine SD-Karte schreiben. Die Anpassungen im Imager (Benutzer, WLAN) nicht verwenden, das Image bringt sie schon mit.
3. SD-Karte in den Pi, Netzwerkkabel anschließen, einschalten. Der erste Start dauert ein paar Minuten.
4. Im Browser `http://coinnodeos.local` öffnen (oder die Adresse, die auf dem Bildschirm des Pi steht) und ein Passwort festlegen.

**NVMe mit einem anderen System bleibt drin:** Der Pi 5 startet ab Werk zuerst von der SD-Karte (`BOOT_ORDER=0xf461`). Wurde für das andere System „NVMe zuerst“ eingestellt, prüfst du das dort mit `sudo rpi-eeprom-config | grep BOOT_ORDER` und stellst es mit `sudo rpi-eeprom-config --edit` auf `0xf461`. Danach gilt: SD-Karte drin, CoinNodeOS startet. SD-Karte raus, das andere System startet. CoinNodeOS bindet fremde Laufwerke nicht ein und formatiert nichts.

**Blockchains gehören nicht auf die SD-Karte.** Sie ist zu langsam und nutzt sich ab. Schließe eine USB-SSD an, binde sie unter „Speicher & Backup“ ein (bei Bedarf vorher mit ext4 formatieren) und stelle dort „Neue Apps speichern auf“ auf die SSD.

### PC (x86_64, UEFI) mit dem USB-Installer

1. `coinnodeos-…-pc-installer-amd64.img.xz` herunterladen.
2. Mit balenaEtcher auf einen USB-Stick schreiben (mindestens 8 GB).
3. Im BIOS UEFI-Start einschalten und **Secure Boot ausschalten**, dann vom USB-Stick starten (Startmenü meist F12, F11 oder F8).
4. Der Installer zeigt die Festplatten im PC. Wähle eine aus (mindestens 16 GB) und bestätige zweimal. **Alles auf dieser Festplatte wird gelöscht.**
5. Wenn „Fertig“ erscheint: USB-Stick abziehen, Enter drücken. Der PC startet von der Festplatte. Beim ersten Start wird die Systempartition auf die ganze Festplatte vergrößert.
6. Auf dem Bildschirm steht jetzt die Adresse der Oberfläche, z. B. `http://192.168.178.45/`. Öffne sie im Browser eines anderen Geräts und lege ein Passwort fest.

Wer das System lieber direkt auf eine SSD schreibt (z. B. an einem anderen Rechner), nimmt `coinnodeos-…-pc-amd64.img.xz` und schreibt es mit balenaEtcher auf die SSD.

WLAN richtest du nach dem ersten Start unter „Netzwerk“ ein. Für den ersten Start braucht der PC ein Netzwerkkabel, oder du richtest das WLAN im Kiosk am Monitor ein.

### SSH

Benutzer `coinnode`, Passwort `coinnode`. Beim ersten Login musst du das Passwort ändern. Ändere es bald, denn das Standardpasswort ist öffentlich.

## Speicher & Backup

- **Laufwerke einbinden:** Unter „Speicher & Backup“ erscheinen alle angeschlossenen Laufwerke. „Einbinden“ hängt sie unter `/mnt/coinnodeos/<UUID>` ein, auch nach jedem Neustart. „Sicher auswerfen“ vor dem Abziehen.
- **Formatieren:** löscht ein ganzes Laufwerk und legt ext4 an. Zur Sicherheit muss der Gerätename (z. B. `/dev/sda`) eingetippt werden. Das Systemlaufwerk lässt sich nicht formatieren.
- **Node-Daten auslagern:** Neue Apps können direkt auf einem ext4-Laufwerk landen. Bestehende Apps lassen sich mit „Verschieben nach …“ umziehen; die App ist dabei gestoppt.
- **Fehlt ein Laufwerk** mit Node-Daten, startet die App nicht und zeigt „Laufwerk fehlt“. So synchronisiert eine Node nie versehentlich leer auf die SD-Karte.
- **Node sichern:** App und Laufwerk wählen, „Jetzt sichern“. Die Node wird kurz gestoppt, komplett mit Blockchain in `coinnodeos-backups/` auf das Laufwerk geschrieben und wieder gestartet. Auf FAT32-Sticks wird das Archiv in Teile unter 4 GB geteilt. Ein Stick braucht so viel freien Platz wie die Node groß ist.
- **Auf ein anderes CoinNodeOS übertragen:** Laufwerk dort anschließen, einbinden, unter „Backups auf den Laufwerken“ auf „Wiederherstellen“. Fehlt der Store, wird er eingetragen. Die Node macht dort weiter, wo das Backup aufgehört hat.

## Ports

| Port | Dienst |
|---|---|
| 80 | CoinNodeOS-Oberfläche |
| 22 | SSH |
| je App | siehe App Store, z. B. 9876 (Stratum) und 8780 (Dashboard) beim Peercoin Solo Pool |

Gib keinen dieser Ports im Router frei. Für den Zugriff von unterwegs gibt es Tailscale.

## Aufbau

| Teil | Ordner |
|---|---|
| Dienst `coinnoded` (Python, FastAPI) | `backend/` |
| Oberfläche (React, TypeScript) | `frontend/` |
| Einrichtung im Image (Docker, Tailscale, Dienst) | `image/provision.sh`, `image/rootfs/` |
| Raspberry-Pi-Image (pi-gen-Stufe) | `image/pi-stage/` |
| PC-Image (Debian trixie, UEFI) | `image/pc/` |
| Bau und Releases | `.github/workflows/build.yml` |

Auf dem Gerät liegen die Daten unter `/var/lib/coinnodeos`: `config.json` (Passwort-Hash, Stores, Apps), `stores/`, `apps/` und `app-data/<app-id>/` mit den Daten jeder App.

Apps im Umbrel-Format laufen als Docker-Compose-Projekt mit dem Namen der App-ID. Der Umbrel-Dienst `app_proxy` wird entfernt; das Dashboard einer App öffnet CoinNodeOS direkt über `<IP>:<Port>`. Unterstützt werden die Variablen `APP_DATA_DIR`, `APP_ID`, `DEVICE_HOSTNAME` und `DEVICE_DOMAIN_NAME`. Apps, die weitere Umbrel-Dienste brauchen, laufen nicht.

**Pi-Einstellungen ab Werk:** `kernel=kernel8.img` (4-KB-Speicherseiten, nötig für das offizielle eCash-Programm) und die Speicher-Cgroup für den RAM pro App.

## Entwickeln

```bash
# Backend-Tests
cd backend && pip install -r requirements.txt pytest httpx && python -m pytest -q

# Oberfläche
cd frontend && npm ci && npm run build

# Lokal ausprobieren, Docker und Tailscale werden simuliert
COINNODEOS_ROOT=/tmp/cnos COINNODEOS_WEB=$PWD/frontend/dist STORE_SRC=/pfad/zu/einem/store python3 scripts/dev_server.py
# dann http://127.0.0.1:8080
```

Images entstehen in GitHub Actions bei einem Tag `v*` (Version in `VERSION` muss passen) oder per „Run workflow“.

## Lizenz

Alle Rechte vorbehalten. Du darfst die offiziellen Images herunterladen und auf deinen eigenen Geräten benutzen. Kopieren, Verändern, Nachbauen und Weitergeben sind ohne Zustimmung nicht erlaubt. Details in [LICENSE](LICENSE). Bestandteile von Dritten (Debian, Linux, Docker, Tailscale usw.) stehen unter ihren eigenen Lizenzen.

## Marken und Unabhängigkeit

CoinNodeOS ist ein privates, kostenloses Hobbyprojekt ohne kommerzielle Absicht. Umbrel und umbrelOS sind Marken der Umbrel, Inc.; 5tratumOS, Raspberry Pi, Debian, Docker, Tailscale, Bitcoin, Bitaxe, NerdQAxe, NMMiner, Harlo OS und alle weiteren genannten Namen gehören ihren jeweiligen Inhabern. Sie werden nur beschreibend genannt, etwa um zu sagen, dass die Apps im selben Format vorliegen. CoinNodeOS ist unabhängig und steht in keiner Verbindung zu diesen Inhabern; es wird von ihnen weder unterstützt noch geprüft. Logos Dritter werden nicht verwendet.

*Trademarks: Umbrel and umbrelOS are trademarks of Umbrel, Inc. All other names belong to their respective owners and are used for descriptive purposes only. CoinNodeOS is an independent, free, non-commercial hobby project and is not affiliated with or endorsed by any of them.*

## Getestet und nicht getestet

- **Bei jedem Bau getestet:** Backend mit simuliertem Docker; Inhalt des Pi-Images; das PC-System startet in QEMU, die Partition wächst, Docker läuft, der Store lädt; der USB-Installer installiert in QEMU auf eine leere Platte, und das installierte System besteht denselben Test.
- **Nicht automatisch getestet:** echte Hardware, echte App-Installation mit Docker, Tailscale-Anmeldung.
