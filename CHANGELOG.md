# Changelog

Alle nennenswerten Änderungen an *Reticulum Chat für den CardputerZero*.

## 0.2.0-m5stack6 – 2026-12-03

### Behoben

- Reticulum/LXMF wird wieder im Hauptthread gestartet. Die Bibliotheken
  installieren `SIGINT`/`SIGTERM`-Handler, was in einem Worker-Thread mit
  `signal only works in main thread` scheitert. Die UI zeichnet vorher einen
  Startbildschirm und startet dann blockierend.

## 0.2.0-m5stack5 – 2026-12-03

### Neu

- Getrennte Chats pro Peer: eingehende Nachrichten landen beim richtigen
  Absender, inklusive Ungelesen-Zähler in der Kontaktliste.
- Dauerhafter Verlauf in `messages.db` (SQLite), pro Peer getrennt.
- Kontakte und entdeckte Peers sind getrennt. Announces füllen nur noch einen
  begrenzten Peer-Cache; `/save` macht daraus einen Kontakt. Alte
  Auto-Kontakte werden einmalig migriert und gesichert.
- Kontaktliste mit Tipp-Filter nach Name/Adresse.
- Zeitstempel, Scrollback (Left/Right, Home/End, PageUp/PageDown) und
  Cursor-Bewegung in der Eingabe.
- Auto-Repeat für Backspace und Navigationstasten.

### Behoben

- Identität und Reticulum-Zustand sind nur noch für den Besitzer lesbar
  (`0600`/`0700`). Eine unlesbare Identität wird nicht mehr stillschweigend
  durch eine neue ersetzt.
- Senden nutzt eine Warteschlange statt eines Threads pro Nachricht.
- Installationsskript verwendet den echten Benutzer statt hartkodiert `pi`;
  der Launcher nutzt `$APP_INSTALL_DIR`.
- Interface-Config akzeptiert `enabled` und `interface_enabled`.
- `/clear` löscht nur den aktuellen Chat.

### Tests

- Unittests für Config/Migration, Kontaktlimits, Peer-Cache, SQLite-Verlauf,
  Chat-Zustand, Interface-Parsing, Tastatur und Rendering.

## 0.1.0-m5stack4 – 2026-12-03

### Neu

- Einstellungsdialog für Reticulum-Interfaces über zweimal **Tab** oder
  `/settings`.
- **TCP Client** als erster Eintrag: Enabled, Host und Port bequem auf dem
  Gerät einstellen, um auch Ziele außerhalb des lokalen Netzes zu erreichen.
- **AutoInterface** lässt sich im Dialog ein- und ausschalten.
- **Save & apply** schreibt die Werte direkt in die RNS-Config; die App zeigt
  an, dass ein Neustart zum Aktivieren nötig ist.

### Geändert

- Tab-Zyklus: Chat → Kontakte → Einstellungen → Chat.
- README um Interface-Einstellungen und TCP-Client-Hinweise erweitert.

## 0.1.0-m5stack3 – 2026-12-03

### Neu

- Kontaktliste mit Anzeigename und LXMF-Adresse, dauerhaft gespeichert in
  `~/.local/share/reticulum-chat/config.json`.
- Kontakt-Picker über **Tab** oder `/contacts`; Navigation mit Up/Down bzw.
  direkter Auswahl über 1–9, Enter bestätigt, ESC bricht ab.
- Kontaktname in der Statusleiste, vollständige Adresse in der Picker-Fußzeile.
- LXMF-Announces und eingehende Nachrichten unbekannter Absender legen
  automatisch Kontakte an.
- Neue Befehle `/save [name]`, `/add <name> <hex>` und `/del <name|#>`.
- `/to` akzeptiert Kontaktnamen, Listenpositionen und weiterhin rohe
  Hex-Adressen.

### Behoben

- **Sym+N** erzeugt zuverlässig `/`; die übrigen Symbole der eingebauten
  CardputerZero-Tastatur sind ergänzt.
- USB-Standardtastaturen behalten ihr normales US-Layout.

### Geändert

- **Tab** fügt keine zwei Leerzeichen mehr ein, sondern öffnet die
  Kontaktliste.
- README um Kontakte, Releases und Tastaturhinweise erweitert.

## 0.1.0

- Erster Stand: LXMF-Chat über Reticulum, Framebuffer-UI, Announce,
  Nachrichtenverlauf und Headless-Modus.
