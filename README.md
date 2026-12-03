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
│   └── state.py            Thread-sicherer Nachrichten-Log
├── packaging/              AppBuilder/.deb-Paketierung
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

Ergebnis: `dist/reticulum-chat_0.1.0-m5stack4_arm64.deb`.

### CI-Variante

`packaging/ci-deps.sh` installiert `python3-pip` für die AppBuilder-CI. Der
Workflow `Build APPLaunch .deb packages` baut das Projekt automatisch, wenn es
unter `examples/` liegt (oder wenn du denselben Aufruf in deiner eigenen CI
verwendest).

## Installieren

```bash
scp dist/reticulum-chat_0.1.0-m5stack4_arm64.deb pi@<device-ip>:/tmp/
ssh pi@<device-ip> "sudo dpkg -i /tmp/reticulum-chat_0.1.0-m5stack4_arm64.deb"
```

Danach im APPLaunch starten. Beim ersten Start wird eine Identität unter
`~/.local/share/reticulum-chat/identity` erzeugt und eine Reticulum-Config
unter `~/.local/share/reticulum-chat/rns/config` angelegt.

## Releases

Fertige `.deb`-Pakete liegen unter
[github.com/nebocamin/cardputer-reticulum-chat/releases](https://github.com/nebocamin/cardputer-reticulum-chat/releases).
Aktuell: `0.1.0-m5stack4` für `arm64` (CardputerZero). Die Änderungen stehen in
[`CHANGELOG.md`](CHANGELOG.md).

## Bedienung

| Taste | Funktion |
|---|---|
| Buchstaben/Zahlen | Text eingeben |
| Enter | Nachricht senden / Befehl ausführen / Kontakt wählen / Feld bearbeiten |
| Backspace | Zeichen löschen |
| ESC | Eingabe, Kontaktliste oder Einstellungen verwerfen; bei leerer Eingabe beenden |
| Tab | Kontaktliste öffnen; zweites Tab öffnet die Einstellungen; drittes Tab zurück zum Chat |
| Up/Down | Verlauf durchblättern; in Kontaktliste/Einstellungen navigieren |
| 1–9 | in Kontaktliste/Einstellungen direkt den Eintrag wählen |
| Ctrl+C | Beenden |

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
| `/to <name\|#\|hex>` | Kontakt per Name, Listenposition oder Adresse wählen |
| `/to` | aktuellen Peer anzeigen |
| `/save [name]` | aktuellen Peer als Kontakt speichern oder umbenennen |
| `/add <name> <hex>` | Kontakt direkt hinzufügen |
| `/del <name\|#>` | Kontakt löschen |
| `/name <text>` | eigenen Anzeigenamen setzen und erneut announcen |
| `/addr` | eigene LXMF-Adresse anzeigen |
| `/announce` | jetzt announcen |
| `/clear` | Chat-Verlauf leeren |
| `/quit` | beenden |

Ablauf zu zweit:

1. Auf beiden Geräten starten und mit `/addr` die eigene Adresse anzeigen.
2. Adresse jeweils beim anderen einmalig mit `/to <adresse>` eintragen.
3. `/announce` auf beiden Geräten (oder kurz warten), dann schreiben.

Kommt eine Nachricht von einem noch unbekannten Peer und ist kein Peer gesetzt,
übernimmt der Chat diesen Absender automatisch als Antwortziel.

## Kontakte

Die Kontaktliste speichert Anzeigename und LXMF-Adresse in `config.json`.
Öffnen mit **Tab** oder `/contacts`; mit **Up/Down** oder **1–9** wählen,
**Enter** bestätigt, **ESC** bricht ab. Der aktuell gewählte Kontakt ist in der
Liste markiert, seine vollständige Adresse steht in der Fußzeile. In der
Statusleiste erscheint statt der Kurzadresse der Kontaktname.

Neue Kontakte entstehen automatisch:

- LXMF-Announces im Netz werden übernommen, inklusive des angekündigten
  Anzeigenamens.
- Eingehende Nachrichten unbekannter Absender werden gespeichert.
- Eine per `/to <32-hex>` gesetzte Adresse wird als `peer-<erste 8 Zeichen>`
  angelegt.

Namen müssen eindeutig sein. Kollidiert ein automatisch übernommener Name mit
einem vorhandenen Kontakt, hängt der Chat die Kurzadresse an, z. B.
`Mira (a1b2c3)`. Mit `/save <name>` lässt sich der aktuelle Peer umbenennen;
`/del <name>` entfernt einen Kontakt, ohne den Chat-Verlauf zu löschen.
Kontakte bleiben nach einem Neustart erhalten.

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

- Nachrichten werden nur im RAM gehalten; nach dem Beenden ist der Verlauf weg.
  Die Kontaktliste wird dagegen dauerhaft in `config.json` gespeichert.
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
~/AppBuilder/czdev publish --deb dist/reticulum-chat_0.1.0-m5stack4_arm64.deb
```

## Lizenz

Der App-Code steht unter der MIT-Lizenz (siehe `LICENSE`). Die mitgelieferten
Pakete `RNS` und `LXMF` unterliegen der Reticulum License von Mark Qvist; ihre
Lizenztexte sind in den jeweiligen Paketen im `vendor/`-Verzeichnis enthalten
und werden mit dem `.deb` ausgeliefert.
