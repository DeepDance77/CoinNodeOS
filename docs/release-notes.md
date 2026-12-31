CoinNodeOS (Beta)

**Neu in 0.4.26**
- **App Store → Pausierte Apps:** Jede pausierte App hat jetzt einen eigenen Knopf **„Deinstallieren“**. Danach fragt CoinNodeOS wie gewohnt, ob die Daten (z. B. die Blockchain) behalten oder gelöscht werden sollen.

**Neu in 0.4.25**
- **CPU-Temperatur am PC:** CoinNodeOS liest jetzt den Sensor im Prozessor (AMD und Intel). Bisher fehlte die Anzeige auf PCs, deren Mainboard dem System keine eigene Temperatur meldet, z. B. mit Ryzen 3 3200G.

**Neu in 0.4.24**
- **Flotten-Hashrate:** Pausierte Apps erscheinen dort nicht mehr. Bisher blieb eine App, die einmal Daten geliefert hatte, in der Liste, auch nachdem sie gestoppt wurde. Ihre Miner zählen auch nicht mehr mit.

**Neu in 0.4.23**
- Vorbereitet für die neue Node **Bitcoin SV (BSV)** (App `ppc-solo-bitcoinsv`, Dashboard-Port 8794): erscheint im Reiter Difficulty (Difficulty, Belohnung, Preis über CoinGecko, Stromkosten), beim Hinweis „Neuer Block gefunden!“ und im Reiter Wallet (ElectrumSV, mit Hinweis, dass BSV-Adressen wie Bitcoin-Adressen aussehen). Sichtbar, sobald die App installiert ist.

**Neu in 0.4.22**
- **CPU-Kachel auf der Startseite:** Antippen wechselt zwischen Auslastung in % und Stromverbrauch in Watt, die Wahl bleibt gespeichert. Gemessen wird die ganze CPU: am PC über den Energiezähler des Prozessors (Intel/AMD), am Raspberry Pi 5 über seinen Strommesser (dort auch der Verbrauch des ganzen Boards). Die Werte pro Kern sind nach Auslastung aufgeteilt, also geschätzt. Geräte ohne Messung zeigen weiter nur Prozent.
- Releases erscheinen auf GitHub jetzt als normale Version, nicht mehr als Beta (Pre-release).

**Neu in 0.4.21**
- **Gestoppte Apps verschwinden von der Startseite.** Sie stehen im **App Store** oben unter **„Pausierte Apps“**, mit „Starten“ und „Mehr“ (Logs, Autostart, Entfernen). Nach dem Starten erscheinen sie wieder auf der Startseite. Auch in der Liste aller Apps zeigt eine gestoppte App „Starten“ statt „installiert“.
- **Gestoppte Apps bleiben beim Neustart aus.** „Stoppen“ merkt sich jetzt zuerst, dass die App aus bleiben soll (auch wenn das Stoppen selbst hakt). Beim Hochfahren hält CoinNodeOS gestoppte Apps an, falls Docker einen ihrer Container von selbst gestartet hat. Steckt eine App nach dem Start in einer Neustart-Schleife, wird sie nach 90 Sekunden angehalten, statt endlos weiterzulaufen.
- Die Diagnose zeigt je App, ob sie beim Hochfahren startet, und das Protokoll des Apps-Dienstes vom letzten Hochfahren.

**Neu in 0.4.20**
- 🎆 **Silvester-Feuerwerk:** Am 31.12. und 01.01. steigen in CoinNodeOS kleine Raketen auf und explodieren, mit „Guten Rutsch!“ bzw. „Frohes neues Jahr!“. Ab dem 02.01. verschwindet es von selbst, ohne Update. Mit „Feuerwerk aus“ lässt es sich ausschalten. Es verdeckt keine Knöpfe, pausiert im Hintergrund und braucht kaum Leistung.

**Neu in 0.4.19**
- Vorbereitet für die neue Node **Deutsche eMark (DEM)** (App `ppc-solo-emark`, Dashboard-Port 8793): erscheint im Reiter Difficulty (Difficulty, Belohnung, Preis über CoinGecko, Stromkosten), beim Hinweis „Neuer Block gefunden!“ und im Reiter Wallet (eMark-Wallet und Quellcode auf github.com/emarkproject). Sichtbar, sobald die App im Store ist und installiert wird.

**Neu in 0.4.18**
- Neue Nodes **Fractal Bitcoin (FB)** und **Cheetahcoin (CHTA)** aus dem DeepDance Solo Pools Store: erscheinen im Reiter Difficulty (Difficulty, Belohnung, Preis über CoinGecko, Stromkosten), beim Hinweis „Neuer Block gefunden!“ und im Reiter Wallet (Fractal: offizielle Seite fractalbitcoin.io und UniSat Wallet, mit Hinweis, dass Fractal-Adressen wie Bitcoin-Adressen aussehen; Cheetahcoin: cheetahcoin.org und Cheetahcoin Core auf GitHub).

**Neu in 0.4.17**
- Startseite: Statt „Nicht alles läuft.“ steht dort jetzt „Alles in Ordnung.“ mit „3 von 5 Apps laufen · 2 pausiert“, wenn Apps nur gestoppt sind. „1 App braucht Aufmerksamkeit.“ erscheint nur noch bei echten Problemen (läuft nur teilweise, startet ständig neu, Laufwerk fehlt), mit Namen der App.
- Hinweis zu Marken Dritter und zur Unabhängigkeit (Hilfe, README, Lizenz): Umbrel/umbrelOS sind Marken der Umbrel, Inc., alle anderen Namen gehören ihren Inhabern und werden nur beschreibend genannt. CoinNodeOS ist ein kostenloses, nicht-kommerzielles Hobbyprojekt ohne Verbindung zu ihnen.

**Neu in 0.4.16**
- **Apps im Kiosk-Fenster sichtbar:** Das Fenster blieb weiß, weil sich die Pool-Apps aus Sicherheitsgründen nicht in fremde Seiten einbetten lassen. Am Monitor reicht CoinNodeOS die App jetzt über eine kleine Weiterleitung durch (Port der App + 10000, nur auf 127.0.0.1 erreichbar, startet erst beim Öffnen). An den Apps selbst ändert sich nichts; am Handy oder PC öffnen sie wie bisher direkt.

**Neu in 0.4.15**
- **Kiosk (Monitor am Gerät):** Knöpfe mit Sicherheitsfrage taten dort nichts, z. B. „Version installieren“ und die App-Updates auf der Seite Updates, „Neu starten“, „Entfernen“ und „Backup löschen“. Der Kiosk-Browser zeigt keine Browser-Dialoge an. Jetzt fragt CoinNodeOS mit einem eigenen Fenster nach, überall.
- **Links ins Internet** (z. B. „Auf GitHub ansehen“) öffnen im Kiosk keine fremde Seite mehr, die man nicht schließen kann. Stattdessen steht dort die Adresse zum Öffnen am Handy oder PC, mit „Zurück zu CoinNodeOS“. Apps auf dem Gerät öffnen weiter im Fenster mit ✕.
- **Apps im Kiosk:** „Öffnen“ ist im Kiosk jetzt ein Knopf statt eines Links und öffnet die App immer im Fenster mit ✕ und „Zurück zu CoinNodeOS“. Auf dem PC öffnete sich die App bisher bildschirmfüllend ohne Weg zurück. Der Kiosk wird zusätzlich an der Adresse 127.0.0.1 erkannt. Öffnet und Links landen im Protokoll der Diagnose.
- **Automatisch aktualisieren** (Schalter unter Updates, ab Werk aus): installiert neue CoinNodeOS-Versionen nachts zwischen 3 und 5 Uhr. Nur CoinNodeOS selbst, keine Apps und keine Systempakete; die Nodes laufen dabei weiter.

**Neu in 0.4.14**
- **NMMiner** wird erkannt: Name, Hashrate, Temperatur, Shares und beste Difficulty direkt vom Gerät. Die Leistung in Watt meldet der NMMiner nicht.
- **Backup auf USB-Stick:** Der Fortschritt zeigt jetzt, was wirklich auf dem Laufwerk ist. Bisher stand er schnell bei 100 % und hing dann lange. Während der Sicherung steht „Laufwerk nicht abziehen!“, danach eine grüne Meldung „Backup fertig“ mit dem Knopf „Sicher auswerfen“. Die Meldung bleibt auch nach dem Neuladen der Seite sichtbar.
- **Reste von Apps** zeigt den Namen der App (z. B. „Bitcoin Solo Pool“) statt der Kennung „ppc-solo-…“.
- Der Abschnitt **Blöcke und Glück** auf der Startseite ist entfernt. Der Hinweis „Neuer Block gefunden!“ bleibt.

**Neu in 0.4.13**
- **App entfernen** fragt jetzt, was mit den Daten passieren soll: behalten (wie bisher) oder löschen und Platz freigeben. Bisher blieben die Daten, z. B. die Blockchain, immer liegen.
- Beim Entfernen werden auch die Programm-Abbilder der App gelöscht, sofern keine andere App sie braucht.
- Neu unter **Speicher & Backup → Reste von Apps**: zeigt Datenordner entfernter Apps mit Größe und löscht sie auf Wunsch. Ungenutzte Programm-Abbilder lassen sich mit einem Klick aufräumen. Daten installierter Apps tauchen dort nie auf.

**Neu in 0.4.12**
- Miner mit **Harlo-OS** zeigen auf der Startseite jetzt auch Temperatur, Leistung, Lüfter und Modell (über `/api/telemetry`). Das ist experimentell: Harlo Labs hat die Schnittstelle nicht dokumentiert. Bitaxe und NerdQAxe mit AxeOS werden genau wie bisher abgefragt; Harlo-OS wird nur versucht, wenn AxeOS nicht antwortet.

**Neu in 0.4.11**
- Hinweis **„Neuer Block gefunden!“** oben in der Oberfläche, mit Coin, Höhe, Belohnung und Zeit. Er bleibt, bis du auf OK oder Ansehen tippst, und gilt dann für alle Geräte als gesehen. Keine Push-Nachricht und kein Hintergrunddienst: geprüft wird nur, solange CoinNodeOS offen ist. Beim ersten Mal zählen Blöcke der letzten 7 Tage als neu.

**Neu in 0.4.10**
- Startseite, Miner-Liste: Offline-Miner verschwinden nach etwa 5 Minuten. Hat ein Offline-Miner dieselbe IP wie ein Miner, der gerade auf einem anderen Coin mint, wird er sofort ausgeblendet, denn er ist ja aktiv. Kommt er wieder online, taucht er wieder auf.

**Neu in 0.4.9**
- Neuer Coin **Bitcoin Silver (BTCS)**: im Reiter Wallet (offizielle Seite und Bitcoin Silver Core) sowie bei Difficulty und unter „Blöcke und Glück“, sobald die Bitcoin-Silver-App installiert ist.
- Neuer Reiter **Unterstützen**: freiwillige Spenden an das Projekt (BTC, BCH, DGB), mit Knopf zum Kopieren der Adresse. Es sind dieselben Adressen wie in den Pool-Apps.

**Neu in 0.4.8**
- Neuer Reiter **Wallet**: Links zu den Wallets für alle Coins der Pool-Apps (BTC, PPC, DGB, XEC, BCH, BCH2). Es gibt jeweils die offizielle Wallet-Übersicht des Projekts und, wo vorhanden, die offizielle Web-Wallet. Coins installierter Apps stehen oben.
- Sicherheitshinweise gegen gefälschte Wallet-Seiten. Der Reiter läuft komplett ohne Hintergrunddienst.

**Neu in 0.4.7**
- Startseite: neuer Abschnitt **Blöcke und Glück**. Er zeigt alle gefundenen Blöcke aller Pool-Apps mit Datum, Miner, Belohnung, heutigem Wert und Status (wird geprüft, reift, ausgezahlt, abgelehnt).
- Je Coin der **Aufwand** der laufenden Runde: 100 % ist die durchschnittliche Arbeit für einen Block. Dazu die beste Share der Runde und wie nah sie an einem Block war.
- Schlank: Die Daten werden nur abgefragt, solange die Startseite offen ist.

**Neu in 0.4.6**
- Kiosk: Apps und alle anderen Seiten öffnen sich in einem Fenster mit **✕ oben rechts** und „Zurück zu CoinNodeOS“ oben links. Das schließt nur das Fenster, nicht CoinNodeOS. Auch die Esc-Taste schließt es.
- Kiosk: Eine geöffnete App kann die Oberfläche nicht mehr ersetzen und keine weiteren Fenster öffnen. Auch Links zu fremden Seiten landen im Fenster.
- Kiosk: Ein Wächter im Gerät holt die Oberfläche nach etwa zwei Minuten von selbst zurück, falls doch einmal eine fremde Seite den Bildschirm übernimmt.

**Neu in 0.4.5**
- Neuer Reiter **Difficulty**: Vergleich aller Coins deiner Pool-Apps. Für jeden Coin siehst du Difficulty, Belohnung pro Block (in Coins und Euro oder Dollar), Kurs mit Änderung über 24 Stunden, die durchschnittliche Zeit bis zu einem Block, die Chance auf einen Block heute und den durchschnittlichen Ertrag pro Tag und Monat. Der Coin, der sich gerade am meisten lohnt, ist markiert.
- Stromkosten: Strompreis pro kWh eintragen. Leistung und Hashrate kommen von deinen Minern oder lassen sich selbst eintragen. Dann zeigt jeder Coin das Ergebnis nach Stromkosten.
- Difficulty und Belohnung kommen direkt aus deinen eigenen Nodes, die Kurse von CoinGecko (höchstens alle 10 Minuten abgefragt).

**Neu in 0.4.4**
- Apps werden beim Herunterfahren und Neustarten sauber beendet. Jede App hat bis zu 5 Minuten Zeit, ihre Daten zu schreiben, damit Nodes danach nicht hängen oder lange nachprüfen müssen.
- Apps starten beim Hochfahren zuverlässig, erst wenn ihr Laufwerk eingebunden ist. Hängt ein Container, wird er einmal neu gestartet. Apps, die du von Hand gestoppt hast, bleiben aus.
- Updates zeigen den Fortschritt in Prozent, auch bei Systempaketen.
- Nach einem Update fragt CoinNodeOS, ob die Oberfläche neu geladen werden muss oder ein Neustart des Geräts nötig ist. „Später“ ist möglich, ein Hinweis bleibt dann auf der Updates-Seite.

**Neu in 0.4.3**
- Zuklappen des Laptops und Ein-Aus-Knopf schicken das Gerät nicht mehr in den Standby. Standby und Ruhezustand sind abgeschaltet, auch beim Zuklappen im Akkubetrieb. Nach dem Update wirkt es sofort, spätestens nach einem Neustart.

**Neu in 0.4.2**
- Deutsche Tastatur am Gerät: im Kiosk, auf der Textkonsole und im Installer. Vorher war im Kiosk die englische Belegung aktiv (Y und Z vertauscht, Sonderzeichen woanders), dadurch passte das Passwort nicht.
- Alle Passwortfelder haben ein Auge zum Anzeigen und Verbergen des Passworts.
- Kiosk: Knöpfe reagieren jetzt auf Mausklicks (der Kiosk-Browser meldete bei manchen Mäusen keinen Klick, z. B. beim Sprachumschalter).
- Kiosk startet auf Deutsch und zeigt einen gut sichtbaren Mauszeiger.
- Kiosk: Apps und Hilfe-Seiten öffnen sich in einem Fenster mit „Zurück zu CoinNodeOS“, statt die Oberfläche zu ersetzen.
- WLAN: Stromsparen ist aus, damit das Gerät im WLAN zuverlässig erreichbar bleibt.
- PC-Installer: Das Auswahlfenster erscheint zuverlässig und wird nicht mehr von Startmeldungen überdeckt.

**Neu in 0.4.1**
- PC: Startmeldungen sind sichtbar, damit man bei Problemen sieht, wo der Start hängt.
- PC: neuer Eintrag im Startmenü „sicherer Grafikmodus“ für Monitore, die schwarz bleiben.
- PC: Grafik-Firmware für Intel und AMD ergänzt. Der NVIDIA-Treiber nouveau ist abgeschaltet, weil er manche PCs beim Start hängen lässt.
- Hilfe: Knopf „Zum Discord“ mit der Einladung zum CoinNodeOS-Server.
- Kiosk läuft mit eigenem Benutzer ohne Admin-Rechte.

**Neu in 0.4.0**
- WLAN für Raspberry Pi und PC unter „Netzwerk“: Netze suchen, verbinden, trennen, vergessen, Land einstellen. Das PC-Image bringt Treiber für die gängigen WLAN-Chips mit (Intel, Realtek, Atheros, Broadcom, MediaTek).
- Kiosk: Die Oberfläche erscheint direkt am angeschlossenen Monitor. Ab Werk aus, einschalten unter Einstellungen.
- Konsole: eine Kommandozeile im Browser. Ab Werk aus, Passwort vor jedem Öffnen.
- Hilfe und Support: Diagnose kopieren oder als Datei speichern, ohne Passwörter und Schlüssel.
- Anmeldungen bleiben nach einem Neustart erhalten.

**Neu in 0.3.0**
- Flotten-Übersicht auf der Startseite: Gesamt-Hashrate, Hashrate pro Pool und jeder Miner mit Temperatur, Leistung, J/TH, Lüfter, Shares und bester Difficulty.
- Deutsch und Englisch mit Umschalter.
- SSH in den Einstellungen: an/aus, Passwort, Schlüssel, Anmeldung per Passwort an/aus.
- Update-Bereich: neue CoinNodeOS-Versionen installieren oder auf eine ältere zurückgehen, App-Updates und Debian-Pakete. CoinNodeOS fragt vor jeder Installation.
- Hinweis: Updates aus der Oberfläche gehen ab 0.3. Wer 0.2 oder älter hat, spielt einmal das neue Image auf.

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
