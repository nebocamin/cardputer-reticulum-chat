import json
import os
import re
import threading

APP_DIR_NAME = "reticulum-chat"
DEFAULT_NAME = "Cardputer"
MAX_CONTACTS = 200
DEFAULT_INTERFACES = {
    "tcp_enabled": False,
    "tcp_host": "",
    "tcp_port": 4242,
    "auto_enabled": True,
}
_HASH_RE = re.compile(r"[0-9a-fA-F]{32}")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def default_data_dir():
    base = os.environ.get("XDG_DATA_HOME")
    if not base:
        base = os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, APP_DIR_NAME)


def normalize_peer(value):
    if not value:
        return ""
    value = value.strip()
    match = _HASH_RE.search(value)
    if match:
        return match.group(0).lower()
    return value.lower()


def is_valid_peer(value):
    return bool(re.fullmatch(r"[0-9a-f]{32}", value or ""))


def clean_name(value, limit=24):
    value = _CONTROL_RE.sub(" ", str(value or ""))
    value = " ".join(value.split())
    return value[:limit].strip()


class Config:
    def __init__(self, path=None, data_dir=None):
        self._lock = threading.RLock()
        self.contacts = []
        self.data_dir = os.path.abspath(os.path.expanduser(data_dir or default_data_dir()))
        if path:
            self.path = os.path.abspath(os.path.expanduser(path))
        else:
            self.path = os.path.join(self.data_dir, "config.json")
        self.display_name = DEFAULT_NAME
        self.peer = ""
        self.interfaces = dict(DEFAULT_INTERFACES)
        self.load()

    @property
    def rns_dir(self):
        return os.path.join(self.data_dir, "rns")

    @property
    def identity_path(self):
        return os.path.join(self.data_dir, "identity")

    @property
    def lxmf_dir(self):
        return os.path.join(self.data_dir, "lxmf")

    def ensure_dirs(self):
        for path in (self.data_dir, os.path.dirname(self.path), self.rns_dir, self.lxmf_dir):
            os.makedirs(path, exist_ok=True)

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return

        name = data.get("display_name")
        if isinstance(name, str):
            name = clean_name(name)
            if name:
                self.display_name = name

        peer = data.get("peer")
        if isinstance(peer, str):
            self.peer = normalize_peer(peer)

        raw_interfaces = data.get("interfaces")
        if isinstance(raw_interfaces, dict):
            for key, default in DEFAULT_INTERFACES.items():
                value = raw_interfaces.get(key, default)
                if isinstance(default, bool):
                    if isinstance(value, bool):
                        self.interfaces[key] = value
                elif isinstance(default, int):
                    if isinstance(value, int) and not isinstance(value, bool):
                        self.interfaces[key] = value
                elif isinstance(value, str):
                    self.interfaces[key] = value[:120]

        had_contacts = "contacts" in data
        contacts = data.get("contacts")
        with self._lock:
            if isinstance(contacts, list):
                for item in contacts:
                    if isinstance(item, dict):
                        self._add_contact_locked(item.get("name"), item.get("address"))
            if not had_contacts and is_valid_peer(self.peer):
                self._add_contact_locked(self.default_contact_name(self.peer), self.peer)

    def save(self):
        with self._lock:
            self.ensure_dirs()
            data = {
                "display_name": self.display_name,
                "peer": self.peer,
                "contacts": [dict(contact) for contact in self.contacts],
                "interfaces": dict(self.interfaces),
            }
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
                handle.write("\n")
            os.replace(tmp, self.path)

    def default_contact_name(self, address):
        address = normalize_peer(address)
        return "peer-" + address[:8]

    def add_contact(self, name, address):
        address = normalize_peer(address)
        name = clean_name(name)
        if not is_valid_peer(address):
            return "invalid address; expected 32 hex characters"
        if not name:
            return "contact name required"
        with self._lock:
            existing = self._contact_by_address_locked(address)
            if existing is not None:
                if existing["name"] == name:
                    return ""
                other = self._contact_by_name_locked(name)
                if other is not None and other["address"] != address:
                    return "name already used by " + other["address"][:8]
                existing["name"] = name
                self.save()
                return ""

            other = self._contact_by_name_locked(name)
            if other is not None and other["address"] != address:
                return "name already used by " + other["address"][:8]
            if len(self.contacts) >= MAX_CONTACTS:
                return "contact list is full"
            self.contacts.append({"name": name, "address": address})
            self.save()
            return ""

    def remove_contact(self, value):
        with self._lock:
            entry = self._resolve_contact_entry_locked(value)
            if entry is None:
                return None
            actual = self._contact_by_address_locked(entry["address"])
            if actual is None:
                return None
            self.contacts.remove(actual)
            self.save()
            return dict(actual)

    def contacts_sorted(self):
        with self._lock:
            return sorted(
                (dict(contact) for contact in self.contacts),
                key=lambda contact: contact["name"].lower(),
            )

    def contact_by_address(self, address):
        with self._lock:
            entry = self._contact_by_address_locked(address)
            return dict(entry) if entry is not None else None

    def contact_by_name(self, name):
        with self._lock:
            entry = self._contact_by_name_locked(name)
            return dict(entry) if entry is not None else None

    def resolve_contact(self, value):
        entry = self.resolve_contact_entry(value)
        return entry["address"] if entry is not None else ""

    def resolve_contact_entry(self, value):
        with self._lock:
            entry = self._resolve_contact_entry_locked(value)
            return dict(entry) if entry is not None else None

    def _add_contact_locked(self, name, address):
        name = clean_name(name)
        address = normalize_peer(address)
        if not (name and is_valid_peer(address)):
            return False
        if self._contact_by_address_locked(address) is not None:
            return False
        if self._contact_by_name_locked(name) is not None:
            return False
        if len(self.contacts) >= MAX_CONTACTS:
            return False
        self.contacts.append({"name": name, "address": address})
        return True

    def _contact_by_address_locked(self, address):
        address = normalize_peer(address)
        for contact in self.contacts:
            if contact["address"] == address:
                return contact
        return None

    def _contact_by_name_locked(self, name):
        name = clean_name(name).lower()
        if not name:
            return None
        for contact in self.contacts:
            if contact["name"].lower() == name:
                return contact
        return None

    def _resolve_contact_entry_locked(self, value):
        value = (value or "").strip()
        if not value:
            return None
        address = normalize_peer(value)
        if is_valid_peer(address):
            return self._contact_by_address_locked(address)
        contacts = sorted(
            self.contacts, key=lambda contact: contact["name"].lower()
        )
        if value.isdigit():
            index = int(value)
            if 1 <= index <= len(contacts):
                return contacts[index - 1]
        name = clean_name(value)
        if not name:
            return None
        lowered = name.lower()
        for contact in contacts:
            if contact["name"].lower() == lowered:
                return contact
        return None
