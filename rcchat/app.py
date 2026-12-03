import time

from . import interfaces
from .backend import ReticulumChat
from .config import clean_name, is_valid_peer, normalize_peer
from .framebuffer import Framebuffer
from .keyboard import Keyboard
from .render import render
from .state import OUT, SYS, ChatState

HELP = (
    "Tab/contacts  TabTab/settings  /to <name|#|hex>  /save [name]  "
    "/add <name> <hex>  /del <name>  /name <text>  /settings  /addr  "
    "/peer  /announce  /clear  /help  /quit"
)


class ChatApp:
    def __init__(self, config, fb_device=None):
        self.config = config
        self.state = ChatState(config)
        self.backend = ReticulumChat(config, self.state)
        self.fb = Framebuffer(fb_device)
        self.keyboard = Keyboard()
        self.input = ""
        self.history = []
        self.history_index = 0
        self.running = True
        self.mode = "chat"
        self.picker_index = None
        self.settings_index = 0
        self.settings_values = dict(self.config.interfaces)
        self.settings_edit = None
        self.settings_edit_backup = ""
        self.settings_status = ""
        self._overlay_saved_input = ""

    def run(self):
        self.fb.open()
        snapshot = self.state.snapshot()
        self.fb.show(render(self.fb.width, self.fb.height, snapshot, "", True))
        self.state.add(SYS, "starting Reticulum...")
        self.backend.start()
        if not self.keyboard.available:
            self.state.add(SYS, "no keyboard found; check /dev/input permissions")
        next_frame = 0.0
        try:
            while self.running:
                for kind, value in self.keyboard.poll():
                    self._on_key(kind, value)
                now = time.monotonic()
                if now >= next_frame:
                    blink = int(now * 2) % 2 == 0
                    snapshot = self.state.snapshot()
                    picker = self._picker_state(snapshot)
                    settings = self._settings_state()
                    image = render(
                        self.fb.width,
                        self.fb.height,
                        snapshot,
                        self.input,
                        blink,
                        picker,
                        settings,
                    )
                    self.fb.show(image)
                    next_frame = now + 0.1
                time.sleep(0.02)
        finally:
            self.backend.stop()
            self.keyboard.close()
            self.fb.close()

    def _picker_state(self, snapshot):
        if self.mode != "contacts" or self.picker_index is None:
            return None
        contacts = self.config.contacts_sorted()
        if contacts:
            self.picker_index = max(0, min(self.picker_index, len(contacts) - 1))
        else:
            self.picker_index = 0
        return {
            "contacts": contacts,
            "index": self.picker_index,
            "peer": snapshot.get("peer", ""),
        }

    def _settings_rows(self):
        return [
            {"key": "tcp_enabled", "label": "TCP Client", "kind": "toggle"},
            {"key": "tcp_host", "label": "TCP Host", "kind": "text"},
            {"key": "tcp_port", "label": "TCP Port", "kind": "number"},
            {"key": "auto_enabled", "label": "AutoInterface", "kind": "toggle"},
            {"key": "save", "label": "Save & apply", "kind": "action"},
        ]

    def _settings_state(self):
        if self.mode != "settings":
            return None
        rows = self._settings_rows()
        self.settings_index = max(0, min(self.settings_index, len(rows) - 1))
        return {
            "rows": rows,
            "index": self.settings_index,
            "values": self.settings_values,
            "edit": self.settings_edit,
            "status": self.settings_status,
        }

    def _on_key(self, kind, value):
        if self.mode == "contacts":
            self._on_picker_key(kind, value)
            return
        if self.mode == "settings":
            self._on_settings_key(kind, value)
            return
        if kind == "char":
            if len(self.input) < 200:
                self.input += value
        elif kind == "enter":
            self.submit()
        elif kind == "backspace":
            self.input = self.input[:-1]
        elif kind == "esc":
            if self.input:
                self.input = ""
            else:
                self.running = False
        elif kind == "tab":
            self._open_contacts()
        elif kind == "up":
            self._history_move(-1)
        elif kind == "down":
            self._history_move(1)
        elif kind in ("ctrl_c",):
            self.running = False

    def _on_picker_key(self, kind, value):
        if kind == "ctrl_c":
            self.running = False
            return
        if kind == "esc":
            self._close_overlay()
            return
        if kind == "tab":
            self._open_settings()
            return

        contacts = self.config.contacts_sorted()
        if not contacts:
            if kind == "enter":
                self._close_overlay()
                self.state.add(SYS, "no contacts yet; use /add <name> <32-hex>")
            return

        index = self.picker_index or 0
        index = max(0, min(index, len(contacts) - 1))
        self.picker_index = index

        if kind == "up":
            self.picker_index = max(0, index - 1)
        elif kind == "down":
            self.picker_index = min(len(contacts) - 1, index + 1)
        elif kind == "enter":
            self._select_contact(contacts[index])
        elif kind == "char" and value and len(value) == 1 and value in "123456789":
            position = int(value) - 1
            if position < len(contacts):
                self._select_contact(contacts[position])

    def _ensure_overlay_start(self):
        if self.mode == "chat":
            self._overlay_saved_input = self.input

    def _open_contacts(self):
        self._ensure_overlay_start()
        self.mode = "contacts"
        self.picker_index = 0
        peer = self.state.peer
        if peer:
            contacts = self.config.contacts_sorted()
            for index, contact in enumerate(contacts):
                if contact["address"] == peer:
                    self.picker_index = index
                    break

    def _open_settings(self):
        self._ensure_overlay_start()
        self.settings_values = interfaces.load_interface_settings(self.config)
        self.settings_index = 0
        self.settings_edit = None
        self.settings_edit_backup = ""
        self.settings_status = ""
        self.mode = "settings"

    def _close_overlay(self):
        self.mode = "chat"
        self.picker_index = None
        self.settings_edit = None
        self.input = self._overlay_saved_input
        self._overlay_saved_input = ""

    def _select_contact(self, contact):
        self.state.set_peer(contact["address"])
        self.state.add(SYS, "peer set to " + self._peer_label(contact["address"]))
        self._close_overlay()

    def _on_settings_key(self, kind, value):
        if kind == "ctrl_c":
            self.running = False
            return

        rows = self._settings_rows()
        if self.settings_edit:
            if kind == "esc":
                key = self.settings_edit
                self.settings_values[key] = self.settings_edit_backup
                self.settings_edit = None
                self.settings_edit_backup = ""
                self.settings_status = ""
                return
            if kind in ("enter", "tab"):
                if self._commit_edit():
                    self.settings_edit = None
                    self.settings_edit_backup = ""
                    if kind == "tab":
                        self._close_overlay()
                return
            if kind == "backspace":
                key = self.settings_edit
                current = str(self.settings_values.get(key, ""))
                self.settings_values[key] = current[:-1]
                return
            if kind == "char" and value:
                key = self.settings_edit
                current = str(self.settings_values.get(key, ""))
                if key == "tcp_port":
                    if value.isdigit() and len(current) < 5:
                        self.settings_values[key] = current + value
                elif len(current) < 120:
                    self.settings_values[key] = current + value
                return
            if kind in ("up", "down"):
                if not self._commit_edit():
                    return
                self.settings_edit = None
                self.settings_edit_backup = ""
                delta = -1 if kind == "up" else 1
                self.settings_index = max(
                    0, min(len(rows) - 1, self.settings_index + delta)
                )
            return

        if kind in ("esc", "tab"):
            self._close_overlay()
            return
        if kind == "up":
            self.settings_index = max(0, self.settings_index - 1)
            return
        if kind == "down":
            self.settings_index = min(len(rows) - 1, self.settings_index + 1)
            return
        if kind == "char" and value and value in "123456789":
            position = int(value) - 1
            if position < len(rows):
                self.settings_index = position
            return
        if kind != "enter":
            return

        row = rows[self.settings_index]
        key = row["key"]
        row_kind = row["kind"]
        if row_kind == "toggle":
            self.settings_values[key] = not bool(self.settings_values.get(key))
            self.settings_status = ""
        elif row_kind in ("text", "number"):
            self.settings_edit = key
            self.settings_edit_backup = self.settings_values.get(key, "")
            self.settings_status = ""
        elif key == "save":
            self._save_settings()

    def _commit_edit(self):
        key = self.settings_edit
        if not key:
            return True
        if key == "tcp_host":
            self.settings_values[key] = interfaces.clean_host(
                self.settings_values.get(key)
            )
            return True
        if key == "tcp_port":
            text = str(self.settings_values.get(key, "")).strip()
            if not text.isdigit() or not 1 <= int(text) <= 65535:
                self.settings_status = "port must be 1-65535"
                return False
            self.settings_values[key] = int(text)
            return True
        return True

    def _save_settings(self):
        error, cleaned = interfaces.save_interface_settings(
            self.config, self.settings_values
        )
        if error:
            self.settings_status = "save failed: " + error
            return
        self.settings_values = cleaned
        self.config.interfaces = dict(cleaned)
        try:
            self.config.save()
        except OSError as exc:
            self.settings_status = "RNS config saved; config.json failed: {}".format(exc)
            return
        self.settings_status = "saved - restart app to apply"
        self.state.add(SYS, "interface settings saved; restart app to apply")

    def _history_move(self, delta):
        if not self.history:
            return
        self.history_index = max(0, min(len(self.history), self.history_index + delta))
        if self.history_index == len(self.history):
            self.input = ""
        else:
            self.input = self.history[self.history_index]

    def submit(self):
        text = self.input.strip()
        self.input = ""
        if not text:
            return
        if text.startswith("/"):
            self.command(text)
            return
        if not self.state.peer:
            self.state.add(SYS, "no peer set; use Tab or /to <name|#|hex>")
            self.input = text
            return
        self.history.append(text)
        self.history_index = len(self.history)
        message_id = self.state.add(OUT, text, status="sending")
        self.backend.send(text, self.state.peer, message_id)

    def command(self, text):
        parts = text[1:].split(None, 1)
        command = parts[0].lower() if parts else ""
        argument = parts[1].strip() if len(parts) > 1 else ""

        if command in ("help", "?"):
            self.state.add(SYS, HELP)
        elif command in ("contacts", "c", "list"):
            self._open_contacts()
        elif command in ("settings", "interfaces"):
            self._open_settings()
        elif command == "to":
            self._command_to(argument)
        elif command == "save":
            self._command_save(argument)
        elif command == "add":
            self._command_add(argument)
        elif command in ("del", "delete", "forget", "remove"):
            self._command_remove(argument)
        elif command in ("name", "me"):
            self._command_name(argument)
        elif command == "addr":
            address = self.state.address
            self.state.add(SYS, "my address: " + (address or "not ready yet"))
        elif command == "peer":
            self.state.add(SYS, "peer: " + self._peer_label(self.state.peer))
        elif command == "announce":
            self.backend.announce()
        elif command == "clear":
            self.state.clear()
        elif command in ("quit", "exit"):
            self.running = False
        else:
            self.state.add(SYS, "unknown command: /" + command)

    def _command_to(self, argument):
        if not argument:
            self.state.add(SYS, "peer: " + self._peer_label(self.state.peer))
            return
        peer = self.config.resolve_contact(argument)
        if not peer:
            peer = normalize_peer(argument)
        if not is_valid_peer(peer):
            self.state.add(
                SYS, "unknown contact or invalid address; use Tab or /contacts"
            )
            return
        self._ensure_contact(peer)
        self.state.set_peer(peer)
        self.state.add(SYS, "peer set to " + self._peer_label(peer))

    def _ensure_contact(self, address):
        if self.config.contact_by_address(address) is not None:
            return
        name = self.config.default_contact_name(address)
        error = self.config.add_contact(name, address)
        if error:
            fallback = "{} ({})".format(name[:15], address[:6])
            self.config.add_contact(fallback, address)

    def _command_save(self, argument):
        peer = self.state.peer
        if not peer:
            self.state.add(SYS, "no peer set; choose one with Tab or /to")
            return
        existing = self.config.contact_by_address(peer)
        if argument:
            name = clean_name(argument)
        elif existing is not None:
            name = existing["name"]
        else:
            name = self.config.default_contact_name(peer)
        error = self.config.add_contact(name, peer)
        if error:
            self.state.add(SYS, "save failed: " + error)
            return
        self.state.add(
            SYS, "contact saved: {} ({})".format(name, peer[:8])
        )

    def _command_add(self, argument):
        parts = argument.rsplit(None, 1)
        if len(parts) != 2:
            self.state.add(SYS, "usage: /add <name> <32-hex-address>")
            return
        name, raw = parts
        address = normalize_peer(raw)
        if not is_valid_peer(address):
            self.state.add(SYS, "invalid address; expected 32 hex characters")
            return
        error = self.config.add_contact(name, address)
        if error:
            self.state.add(SYS, "add failed: " + error)
            return
        self.state.add(
            SYS, "contact saved: {} ({})".format(clean_name(name), address[:8])
        )

    def _command_remove(self, argument):
        value = argument or self.state.peer
        if not value:
            self.state.add(SYS, "usage: /del <name|address>")
            return
        removed = self.config.remove_contact(value)
        if removed is None:
            self.state.add(SYS, "contact not found: " + value)
            return
        self.state.add(
            SYS,
            "contact removed: {} ({})".format(
                removed["name"], removed["address"][:8]
            ),
        )

    def _peer_label(self, address):
        if not address:
            return "not set"
        contact = self.config.contact_by_address(address)
        if contact is not None:
            return contact["name"]
        return address[:8]

    def _command_name(self, argument):
        if not argument:
            self.state.add(SYS, "name: " + self.state.config.display_name)
            return
        name = clean_name(argument)
        if not name:
            self.state.add(SYS, "name required")
            return
        self.state.set_name(name)
        self.backend.set_display_name(name)
        self.state.add(SYS, "name set to " + name)
