# Changelog

Alle nennenswerten Änderungen an *Reticulum Chat für den CardputerZero*.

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
