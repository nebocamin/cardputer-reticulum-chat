import json
import os
import re
import shutil
import threading
import time

APP_DIR_NAME = "reticulum-chat"
DEFAULT_NAME = "Cardputer"
MAX_CONTACTS = 200
MAX_PEERS = 200
MAX_PICKER_PEERS = 10
MAX_PICKER_RESULTS = 100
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
        self.peers = []
        self._migrated = False
        self.data_dir = os.path.abspath(os.path.expanduser(data_dir or default_data_dir()))
        if path:
            self.path = os.path.abspath(os.path.expanduser(path))
        else:
            self.path = os.path.join(self.data_dir, "config.json")
        self.display_name = DEFAULT_NAME
        self.peer = ""
        self.interfaces = dict(DEFAULT_INTERFACES)
        self.load_error = ""
        self.load()
        self.secure_files()

    @property
    def rns_dir(self):
        return os.path.join(self.data_dir, "rns")

    @property
    def identity_path(self):
        return os.path.join(self.data_dir, "identity")

    @property
    def lxmf_dir(self):
        return os.path.join(self.data_dir, "lxmf")

    @property
    def messages_path(self):
        return os.path.join(self.data_dir, "messages.db")

    @staticmethod
    def _chmod(path, mode):
        try:
            os.chmod(path, mode)
        except OSError:
            pass

    def ensure_dirs(self):
        for path in (self.data_dir, os.path.dirname(self.path), self.rns_dir, self.lxmf_dir):
            os.makedirs(path, mode=0o700, exist_ok=True)
            self._chmod(path, 0o700)

    def secure_files(self):
        """Keep the identity, message store and Reticulum state private."""
        for path in (self.data_dir, self.rns_dir, self.lxmf_dir):
            self._chmod(path, 0o700)
        if not os.path.isdir(self.data_dir):
            return
        for root, dirnames, filenames in os.walk(self.data_dir):
            for name in dirnames:
                self._chmod(os.path.join(root, name), 0o700)
            for name in filenames:
                path = os.path.join(root, name)
                if not os.path.islink(path):
                    self._chmod(path, 0o600)

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError:
            return
        except OSError as exc:
            self.load_error = "could not read config.json: {}".format(exc)
            return
        except ValueError as exc:
            self.load_error = "config.json is invalid: {}".format(exc)
            self._backup_corrupt_config()
            return
        if not isinstance(data, dict):
            self.load_error = "config.json does not contain an object"
            self._backup_corrupt_config()
            return

        name = data.get("display_name")
        if isinstance(name, str):
            name = clean_name(name)
            if name:
                self.display_name = name

        peer = data.get("peer")
        if isinstance(peer, str):
            peer = normalize_peer(peer)
            if is_valid_peer(peer):
                self.peer = peer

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

        had_peers = "peers" in data
        raw_contacts = data.get("contacts")
        raw_peers = data.get("peers")
        with self._lock:
            if isinstance(raw_contacts, list):
                for index, item in enumerate(raw_contacts):
                    if not isinstance(item, dict):
                        continue
                    name = item.get("name")
                    address = item.get("address")
                    if had_peers:
                        self._add_contact_locked(name, address)
                    else:
                        # Older versions stored every announced peer as a
                        # contact. Preserve the data, but move it into the
                        # discovered-peer list so it no longer fills the
                        # contact picker or the contact cap.
                        self._add_peer_locked(
                            name,
                            address,
                            source="legacy",
                            last_seen=time.time() - index,
                        )
            if isinstance(raw_peers, list):
                for item in raw_peers:
                    if not isinstance(item, dict):
                        continue
                    self._add_peer_locked(
                        item.get("name"),
                        item.get("address"),
                        source=item.get("source", "announce"),
                        last_seen=item.get("last_seen", 0),
                    )
            if not had_peers and isinstance(raw_contacts, list):
                self._migrated = True
                if is_valid_peer(self.peer):
                    entry = self._peer_by_address_locked(self.peer)
                    label = entry["name"] if entry is not None else self.default_contact_name(self.peer)
                    if self._add_contact_locked(label, self.peer):
                        self._remove_peer_locked(self.peer)
            elif not had_peers and not isinstance(raw_contacts, list) and is_valid_peer(self.peer):
                self._add_contact_locked(self.default_contact_name(self.peer), self.peer)

        if self._migrated:
            self._backup_legacy_config()
            try:
                self.save()
            except OSError:
                pass

    def _backup_corrupt_config(self):
        backup = self.path + ".corrupt.bak"
        if os.path.isfile(self.path) and not os.path.exists(backup):
            try:
                shutil.copy2(self.path, backup)
            except OSError:
                return
            self._chmod(backup, 0o600)

    def _backup_legacy_config(self):
        backup = self.path + ".pre-peers.bak"
        if os.path.isfile(self.path) and not os.path.exists(backup):
            try:
                shutil.copy2(self.path, backup)
            except OSError:
                return
            self._chmod(backup, 0o600)

    def save(self):
        with self._lock:
            self.ensure_dirs()
            data = {
                "display_name": self.display_name,
                "peer": self.peer,
                "contacts": [dict(contact) for contact in self.contacts],
                "peers": [dict(peer) for peer in self.peers],
                "interfaces": dict(self.interfaces),
            }
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
                handle.write("\n")
            self._chmod(tmp, 0o600)
            os.replace(tmp, self.path)
            self._chmod(self.path, 0o600)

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
                self._remove_peer_locked(address)
                try:
                    self.save()
                except OSError as exc:
                    return "could not save config: {}".format(exc)
                return ""

            other = self._contact_by_name_locked(name)
            if other is not None and other["address"] != address:
                return "name already used by " + other["address"][:8]
            if len(self.contacts) >= MAX_CONTACTS:
                return "contact list is full"
            self.contacts.append({"name": name, "address": address})
            self._remove_peer_locked(address)
            try:
                self.save()
            except OSError as exc:
                return "could not save config: {}".format(exc)
            return ""

    def add_peer(self, name, address, source="announce", last_seen=None):
        with self._lock:
            return self._add_peer_locked(name, address, source=source, last_seen=last_seen)

    def _add_peer_locked(self, name, address, source="announce", last_seen=None):
        address = normalize_peer(address)
        if not is_valid_peer(address):
            return False
        if self._contact_by_address_locked(address) is not None:
            return False
        if last_seen is None:
            last_seen = time.time()
        try:
            last_seen = float(last_seen)
        except (TypeError, ValueError):
            last_seen = time.time()
        name = clean_name(name)
        source = clean_name(source, limit=16) or "announce"
        existing = self._peer_by_address_locked(address)
        if existing is not None:
            if name:
                existing["name"] = name
            existing["last_seen"] = last_seen
            existing["source"] = source
            return False
        if len(self.peers) >= MAX_PEERS:
            self._evict_peer_locked()
        self.peers.append(
            {
                "name": name or self.default_contact_name(address),
                "address": address,
                "source": source,
                "last_seen": last_seen,
            }
        )
        return True

    def _evict_peer_locked(self):
        if not self.peers:
            return
        oldest = min(
            self.peers,
            key=lambda entry: (
                float(entry.get("last_seen") or 0),
                entry.get("name", "").lower(),
            ),
        )
        self.peers.remove(oldest)

    def remove_contact(self, value):
        with self._lock:
            entry = self._resolve_contact_entry_locked(value)
            if entry is None:
                return None
            actual = self._contact_by_address_locked(entry["address"])
            if actual is not None:
                self.contacts.remove(actual)
            else:
                actual = self._peer_by_address_locked(entry["address"])
                if actual is None:
                    return None
                self.peers.remove(actual)
            try:
                self.save()
            except OSError:
                pass
            return dict(actual)

    def contacts_sorted(self):
        with self._lock:
            return sorted(
                (dict(contact) for contact in self.contacts),
                key=lambda contact: contact["name"].lower(),
            )

    def peers_sorted(self):
        with self._lock:
            return sorted(
                (dict(peer) for peer in self.peers),
                key=lambda peer: (
                    -float(peer.get("last_seen") or 0),
                    peer["name"].lower(),
                ),
            )

    def picker_entries(self, query="", peer_limit=MAX_PICKER_PEERS, limit=MAX_PICKER_RESULTS):
        with self._lock:
            return self._picker_entries_locked(query, peer_limit, limit)

    def _picker_entries_locked(self, query="", peer_limit=MAX_PICKER_PEERS, limit=MAX_PICKER_RESULTS):
        needle = _CONTROL_RE.sub(" ", str(query or "")).strip().lower()
        contacts = sorted(
            self.contacts,
            key=lambda contact: contact["name"].lower(),
        )
        peers = sorted(
            self.peers,
            key=lambda peer: (
                -float(peer.get("last_seen") or 0),
                peer["name"].lower(),
            ),
        )

        def entry(item, kind):
            return {
                "name": item["name"],
                "address": item["address"],
                "kind": kind,
                "last_seen": item.get("last_seen", 0),
            }

        if needle:
            matched = [
                entry(contact, "contact")
                for contact in contacts
                if needle in contact["name"].lower() or needle in contact["address"]
            ]
            matched.extend(
                entry(peer, "peer")
                for peer in peers
                if needle in peer["name"].lower() or needle in peer["address"]
            )
            return matched[:limit]

        entries = [entry(contact, "contact") for contact in contacts]
        entries.extend(entry(peer, "peer") for peer in peers[:peer_limit])
        return entries[:limit]

    def contact_by_address(self, address):
        with self._lock:
            entry = self._contact_by_address_locked(address)
            return dict(entry) if entry is not None else None

    def contact_by_name(self, name):
        with self._lock:
            entry = self._contact_by_name_locked(name)
            return dict(entry) if entry is not None else None

    def known_by_address(self, address):
        with self._lock:
            entry = self._contact_by_address_locked(address)
            if entry is None:
                entry = self._peer_by_address_locked(address)
            return dict(entry) if entry is not None else None

    def known_by_name(self, name):
        with self._lock:
            entry = self._contact_by_name_locked(name)
            if entry is None:
                entry = self._peer_by_name_locked(name)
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

    def _peer_by_address_locked(self, address):
        address = normalize_peer(address)
        for peer in self.peers:
            if peer["address"] == address:
                return peer
        return None

    def _contact_by_name_locked(self, name):
        name = clean_name(name).lower()
        if not name:
            return None
        for contact in self.contacts:
            if contact["name"].lower() == name:
                return contact
        return None

    def _peer_by_name_locked(self, name):
        name = clean_name(name).lower()
        if not name:
            return None
        matches = [peer for peer in self.peers if peer["name"].lower() == name]
        if not matches:
            return None
        return max(matches, key=lambda peer: float(peer.get("last_seen") or 0))

    def _remove_peer_locked(self, address):
        peer = self._peer_by_address_locked(address)
        if peer is None:
            return None
        self.peers.remove(peer)
        return peer

    def _resolve_contact_entry_locked(self, value):
        value = (value or "").strip()
        if not value:
            return None
        address = normalize_peer(value)
        if is_valid_peer(address):
            entry = self._contact_by_address_locked(address)
            if entry is not None:
                return entry
            return self._peer_by_address_locked(address)
        if value.isdigit():
            entries = self._picker_entries_locked()
            index = int(value)
            if 1 <= index <= len(entries):
                address = entries[index - 1]["address"]
                entry = self._contact_by_address_locked(address)
                if entry is not None:
                    return entry
                return self._peer_by_address_locked(address)
        name = clean_name(value)
        if not name:
            return None
        entry = self._contact_by_name_locked(name)
        if entry is not None:
            return entry
        return self._peer_by_name_locked(name)
