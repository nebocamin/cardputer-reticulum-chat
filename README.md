<p align="center">
  <img src="assets/logo.png" width="820" alt="Reticulum Chat – Logo">
</p>

<p align="center">
  <a href="https://github.com/nebocamin/cardputer-reticulum-chat/releases/latest"><img src="https://img.shields.io/github/v/release/nebocamin/cardputer-reticulum-chat?label=release&amp;color=50dc78&amp;style=flat-square" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/nebocamin/cardputer-reticulum-chat?label=license&amp;color=73cdff&amp;style=flat-square" alt="Lizenz"></a>
  <img src="https://img.shields.io/badge/platform-CardputerZero-73cdff?style=flat-square" alt="Plattform">
  <img src="https://img.shields.io/badge/protocol-Reticulum%20%2F%20LXMF-50dc78?style=flat-square" alt="Protokoll">
</p>

# Reticulum Chat für den CardputerZero

Ein winziger, tastaturzentrierter Chat für den **M5 CardputerZero** (aarch64
Linux, 320×170 Framebuffer). Er spricht direkt über
[Reticulum](https://reticulum.network/) und
[LXMF](https://github.com/markqvist/LXMF) mit anderen Knoten.

- Nachrichten sind mit deiner Reticulum-Identität signiert und Ende-zu-Ende
  verschlüsselt (LXMF).
- Funktioniert im lokalen Netz über `AutoInterface` oder über ein
  RNode/LoRa-Interface.
- Kein Account, kein Server, keine Cloud. Deine Adresse ist deine Identität.
- Rendert direkt nach `/dev/fb0` (RGB565) und liest die eingebaute Tastatur
  über evdev.

<img src="screenshots/main.png" width="640" alt="Reticulum Chat auf dem CardputerZero">

Fertige Pakete: [GitHub Releases](https://github.com/nebocamin/cardputer-reticulum-chat/releases)

## Aufbau

```
cardputer/
├── main.py                 Einstiegspunkt / CLI
├── rcchat/
│   ├── app.py              Framebuffer-UI + Eingabelogik
│   ├── backend.py          Reticulum/LXMF (Identität, Senden, Empfangen)
│   ├── config.py           Konfiguration + Datenverzeichnisse
│   ├── framebuffer.py      /dev/fb0 + RGB565
│   ├── keyboard.py         evdev-Tastatur -> Zeichen
│   ├── render.py           Zeichnet den Chat (Pillow)
│   ├── screenshot.py       Demo-Screenshot + Icon
│   ├── headless.py         Terminal-Chat zum Testen
│   ├── state.py            Thread-sichere, pro Peer getrennte Chats
│   └── store.py            SQLite-Verlauf (messages.db)
├── tests/                  Unittests ohne Netzwerk/Display
├── packaging/              AppBuilder/.deb-Paketierung
├── assets/                 Logo (SVG + PNG)
├── screenshots/main.png    320×170 Store-Screenshot
└── app-builder.json        AppStore-Metadaten
```

## Bauen (.deb)

Die Paketierung folgt dem AppBuilder-Vertrag (`packaging/meta.env`,
`build.sh`, `stage.sh`). `build.sh` lädt die reinen Python-Pakete `rns` und
`lxmf` nach `vendor/` und packt sie mit ins `.deb`. Dadurch braucht das Gerät
kein `pip` und keine Internetverbindung beim Installieren.

Voraussetzungen auf dem Build-Rechner: `python3`, `python3-pip`, `dpkg-deb`.

```bash
git clone https://github.com/CardputerZero/AppBuilder.git ~/AppBuilder
~/AppBuilder/scripts/pack-deb.sh . --output-dir dist
```

Ergebnis: `dist/reticulum-chat_0.2.0-m5stack6_arm64.deb`.

### CI-Variante

`packaging/ci-deps.sh` installiert `python3-pip` für die AppBuilder-CI. Der
Workflow `Build APPLaunch .deb packages` baut das Projekt automatisch, wenn es
unter `examples/` liegt (oder wenn du denselben Aufruf in deiner eigenen CI
verwendest).

## Installieren

```bash
scp dist/reticulum-chat_0.2.0-m5stack6_arm64.deb <user>@<device-ip>:/tmp/
ssh <user>@<device-ip> "sudo dpkg -i /tmp/reticulum-chat_0.2.0-m5stack6_arm64.deb"
```

Danach im APPLaunch starten. Beim ersten Start wird eine Identität unter
`~/.local/share/reticulum-chat/identity` erzeugt und eine Reticulum-Config
unter `~/.local/share/reticulum-chat/rns/config` angelegt. Identität,
RNS-/LXMF-Zustand und Verlauf werden mit Dateirechten `0600` und
Verzeichnissen `0700` abgelegt. Das Installationsskript trägt den
installierenden Benutzer (bzw. alle regulären Benutzer) in die Gruppen
`input` und `video` ein.

## Releases

Fertige `.deb`-Pakete liegen unter
[github.com/nebocamin/cardputer-reticulum-chat/releases](https://github.com/nebocamin/cardputer-reticulum-chat/releases).
Aktuell: `0.2.0-m5stack6` für `arm64` (CardputerZero). Die Änderungen stehen in
[`CHANGELOG.md`](CHANGELOG.md).

## Bedienung

| Taste | Funktion |
|---|---|
| Buchstaben/Zahlen | Text eingeben |
| Enter | Nachricht senden / Befehl ausführen / Kontakt wählen / Feld bearbeiten |
| Backspace | Zeichen links vom Cursor löschen (mit Auto-Repeat) |
| Left/Right | Cursor in der Eingabe bewegen; bei leerer Eingabe im Verlauf scrollen |
| Home/End | Cursor an Zeilenanfang/-ende; bei leerer Eingabe an den Verlaufsanfang/-ende |
| PageUp/PageDown | im Verlauf blättern |
| ESC | Eingabe, Suche, Kontaktliste oder Einstellungen verwerfen; bei leerer Eingabe zuerst Scroll zurücksetzen, dann beenden |
| Tab | Kontaktliste öffnen; zweites Tab öffnet die Einstellungen; drittes Tab zurück zum Chat |
| Up/Down | Befehlsverlauf durchblättern; in Kontaktliste/Einstellungen navigieren |
| 1–9 | in Kontaktliste/Einstellungen direkt den Eintrag wählen |
| Ctrl+C | Beenden |
| Ctrl+L | Eingabezeile leeren |

Die blaue **Sym**-Ebene wird bereits vom eingebauten Tastaturtreiber
ausgewählt. Wichtig für Befehle: **Sym+N = `/`**, Sym+9 = `(`, Sym+0 = `)`.
Einmal Sym tippen wirkt auf das nächste Zeichen, zweimal tippen rastet die
Ebene ein. Die übrigen Symbole entsprechen den blauen Aufdrucken auf den
Tasten. Tab fügt keine Leerzeichen ein: Erst öffnet es die Kontakte, ein
zweites Tab die Interface-Einstellungen.

Befehle (in der Eingabezeile):

| Befehl | Funktion |
|---|---|
| `/help` | Befehlsübersicht |
| `/contacts` | Kontaktliste öffnen (wie Tab) |
| `/settings` | Interface-Einstellungen öffnen (wie zweites Tab) |
| `/to <name\|#\|hex>` | Kontakt oder entdeckten Peer per Name, Listenposition oder Adresse wählen |
| `/to` | aktuellen Peer anzeigen |
| `/save [name]` | aktuellen Peer als Kontakt speichern oder umbenennen |
| `/add <name> <hex>` | Kontakt direkt hinzufügen |
| `/del <name\|#>` | Kontakt oder entdeckten Peer entfernen |
| `/name <text>` | eigenen Anzeigenamen setzen und erneut announcen |
| `/addr` | eigene LXMF-Adresse anzeigen |
| `/announce` | jetzt announcen |
| `/clear` | Verlauf des aktuellen Chats leeren |
| `/quit` | beenden |

Ablauf zu zweit:

1. Auf beiden Geräten starten und mit `/addr` die eigene Adresse anzeigen.
2. Adresse jeweils beim anderen einmalig mit `/to <adresse>` eintragen.
3. `/announce` auf beiden Geräten (oder kurz warten), dann schreiben.

Kommt eine Nachricht von einem noch unbekannten Peer und ist kein Peer gesetzt,
übernimmt der Chat diesen Absender automatisch als Antwortziel. Nachrichten
anderer Peers landen im jeweiligen Chat und werden in der Kontaktliste als
ungelesen markiert.

## Kontakte und entdeckte Peers

Die Kontaktliste speichert Anzeigename und LXMF-Adresse in `config.json`.
Öffnen mit **Tab** oder `/contacts`; mit **Up/Down** oder **1–9** wählen,
**Enter** bestätigt, **ESC** bricht ab. Tippen filtert die Liste nach Name oder
Adresse; **Backspace** löscht den Filter. Der aktuell gewählte Eintrag ist
markiert, seine vollständige Adresse steht in der Fußzeile. In der
Statusleiste erscheint statt der Kurzadresse der Kontaktname.

Der Chat trennt bewusst zwischen **Kontakten** und **entdeckten Peers**:

- Kontakte sind dauerhaft gespeicherte, von dir bestätigte Einträge. Sie
  erscheinen zuerst und haben ein festes Namenslimit (200).
- Entdeckte Peers kommen aus LXMF-Announces oder eingehenden Nachrichten. Sie
  werden in einem begrenzten Cache (200 Einträge) mit `last_seen` geführt und
  im Picker mit `~` markiert. Sie füllen die Kontaktliste nicht mehr auf.
- Mit `/save <name>` wird der aktuelle Peer zum Kontakt. `/del <name>` entfernt
  Kontakt oder Peer, ohne den Chat-Verlauf zu löschen.

Namen müssen eindeutig sein. Kollidiert ein automatisch übernommener Name mit
einem vorhandenen Kontakt, hängt der Chat die Kurzadresse an, z. B.
`Mira (a1b2c3)`. Beim ersten Start nach dem Update werden alte, automatisch
angelegte Kontakte einmalig in den Peer-Cache verschoben; die ursprüngliche
`config.json` bleibt als `config.json.pre-peers.bak` gesichert.

## Interface-Einstellungen

Zweimal **Tab** oder `/settings` öffnet den Einstellungsdialog. Ganz oben steht
der **TCP Client**, damit der CardputerZero auch einen Reticulum-Knoten
außerhalb des lokalen Netzes erreichen kann. Weitere Einträge:

- **TCP Client**: Verbindung über TCP ein- oder ausschalten.
- **TCP Host**: Hostname oder IP-Adresse des Gegenübers.
- **TCP Port**: TCP-Port, üblicherweise `4242`.
- **AutoInterface**: automatische Erkennung im lokalen LAN/WLAN.
- **Save & apply**: schreibt die Einstellungen in
  `~/.local/share/reticulum-chat/rns/config`.

Mit **Up/Down** wird eine Zeile gewählt, **Enter** schaltet um oder startet die
Bearbeitung. Während der Bearbeitung bestätigt **Enter** das Feld, **ESC**
verwirft nur das Feld. Nach dem Speichern muss die App neu gestartet werden,
damit Reticulum die Interfaces öffnet. Der TCP-Client verbindet sich zu einem
`TCPServerInterface` oder einem anderen Reticulum-Transportknoten; Firewall,
Portfreigabe und Erreichbarkeit des Hosts müssen passen. Läuft bereits ein
anderer Reticulum-Dienst als gemeinsame *Shared Instance*, muss der TCP-Client
dort konfiguriert werden; die App übernimmt dann dessen Interfaces.

## Netzwerk

Standardmäßig ist `AutoInterface` aktiv. Damit finden sich Knoten im selben
(LAN/WLAN-)Netz über IPv6-Link-Local automatisch. Für Verbindungen nach
draußen im Einstellungsdialog den **TCP Client** aktivieren und Host/Port
eines erreichbaren Reticulum-Knotens eintragen. Beide Geräte müssen denselben
Reticulum-Netzverbund erreichen; über mehrere Hops/Transportknoten funktioniert
es ebenfalls, sofern Pfade angekündigt werden.

Reticulum nutzt standardmäßig eine lokale *Shared Instance*. Läuft bereits ein
anderer Reticulum-Dienst (`rnsd`, MeshChatX), verbindet sich der Chat damit.
Andernfalls startet er selbst eine und belegt die AutoInterface-Ports. Bei
einem Konflikt hilft, den anderen Dienst zu stoppen oder in
`~/.local/share/reticulum-chat/rns/config` einen eigenen `instance_name`
bzw. andere Ports zu setzen.

Für LoRa einen RNode in
`~/.local/share/reticulum-chat/rns/config` ergänzen:

```ini
[[RNode LoRa]]
  type = RNodeInterface
  interface_enabled = true
  port = /dev/ttyACM0
  frequency = 868000000
  bandwidth = 125000
  txpower = 17
  spreadingfactor = 8
  codingrate = 5
```

Dafür wird zusätzlich `python3-serial` benötigt
(`sudo apt install python3-serial`). Frequenz, Bandbreite und Sendeleistung
müssen zu deiner Region und deinem RNode passen.

Optional beschleunigt `python3-cryptography` die Verschlüsselung; ohne das
Paket nutzt RNS eine reine Python-Implementierung.

## Entwickeln / Testen ohne Gerät

```bash
git clone https://github.com/nebocamin/cardputer-reticulum-chat.git
cd cardputer-reticulum-chat
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

# Unittests (ohne Netzwerk, Framebuffer oder RNS/LXMF)
python3 -m unittest discover -s tests -v

# Terminal-Chat (kein Framebuffer nötig)
python3 main.py --headless --data-dir /tmp/rcchat-test

# UI-Screenshot neu erzeugen
python3 main.py --screenshot screenshots/main.png
python3 main.py --make-icon packaging/icon.png
```

Nützliche Optionen: `--name`, `--peer`, `--config`, `--data-dir`, `--fb`,
`--headless`, `--screenshot`, `--make-icon`, `--version`.

Auf dem Gerät kann die UI auch direkt aus dem Repo laufen:

```bash
sudo python3 main.py            # oder: video-/input-Gruppe + chmod auf /dev/fb0
```

## Grenzen

- Der Verlauf wird pro Peer in `messages.db` (SQLite) gespeichert und beim
  Öffnen eines Chats geladen. Pro Chat werden die letzten 400 Nachrichten
  gehalten. Systemmeldungen bleiben nur für die laufende Sitzung sichtbar.
- Noch nicht gesendete Nachrichten werden beim Beenden nicht erneut
  versucht und nach einem Neustart als fehlgeschlagen markiert.
- Ohne Propagation-Node ist direkte Zustellung nötig: beide Knoten müssen
  gleichzeitig im Mesh erreichbar sein. Store-and-Forward (LXMF-Propagation)
  ist nicht vorkonfiguriert.
- Die UI ist bewusst minimal: ein Fenster, letzte Zeilen, keine Dateianhänge.
- Interface-Änderungen werden erst nach einem Neustart der App aktiv.
- Das Display wird exklusiv von der App beschrieben, solange sie läuft.

## Veröffentlichen (AppStore)

Vor `czdev publish` die eigenen Werte eintragen:

- `app-builder.json`: `store.author.github`, `store.author.display_name`,
  `store.share_code` (4 Zeichen, storeweit eindeutig) und optional
  `store.source_repo`.
- `packaging/meta.env`: `PKG_MAINTAINER` und `PKG_HOMEPAGE`.

Danach:

```bash
~/AppBuilder/czdev publish --deb dist/reticulum-chat_0.2.0-m5stack6_arm64.deb
```

## Lizenz

Der App-Code steht unter der MIT-Lizenz (siehe `LICENSE`). Die mitgelieferten
Pakete `RNS` und `LXMF` unterliegen der Reticulum License von Mark Qvist; ihre
Lizenztexte sind in den jeweiligen Paketen im `vendor/`-Verzeichnis enthalten
und werden mit dem `.deb` ausgeliefert.
