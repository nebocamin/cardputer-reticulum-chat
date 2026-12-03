import threading
import time

from .config import normalize_peer

IN = "in"
OUT = "out"
SYS = "sys"

MAX_MESSAGES = 400
TRIM_COUNT = 80


class ChatState:
    def __init__(self, config, store=None):
        self.config = config
        self.lock = threading.RLock()
        self.store = store
        self.store_error = ""
        if self.store is None:
            try:
                from .store import MessageStore

                config.ensure_dirs()
                self.store = MessageStore(config.messages_path)
            except Exception as exc:
                self.store = None
                self.store_error = "message history unavailable: {}".format(exc)
        self._conversations = {}
        self._seq = 0
        self.peer = normalize_peer(config.peer)
        self.address = ""
        self.backend_status = "starting"
        self.backend_error = ""
        self.unread = {}
        self.dirty = True
        self.revision = 0
        if self.peer:
            self._load_conversation(self.peer)

    def _load_conversation(self, peer):
        peer = normalize_peer(peer)
        if not peer or peer in self._conversations:
            return
        messages = []
        if self.store is not None:
            try:
                messages = self.store.load(peer, limit=MAX_MESSAGES)
            except Exception:
                messages = []
        self._conversations[peer] = messages

    def add(self, direction, text, status="", peer=None):
        with self.lock:
            if peer is None:
                # System notices are global.  Chat messages belong to the
                # currently selected peer unless a peer is given explicitly.
                peer = "" if direction == SYS else self.peer
            peer = normalize_peer(peer)
            now = time.time()
            message_id = None
            if direction != SYS and self.store is not None:
                try:
                    message_id = self.store.add(peer, direction, text, status, now)
                except Exception:
                    message_id = None
            if message_id is None:
                self._seq += 1
                message_id = -self._seq
            message = {
                "id": message_id,
                "dir": direction,
                "text": text,
                "status": status,
                "peer": peer,
                "ts": now,
            }
            conversation = self._conversations.setdefault(peer, [])
            conversation.append(message)
            if len(conversation) > MAX_MESSAGES:
                del conversation[:TRIM_COUNT]
            if direction == IN and peer and peer != self.peer:
                self.unread[peer] = self.unread.get(peer, 0) + 1
            self.dirty = True
            self.revision += 1
            return message_id

    def update_status(self, message_id, status):
        with self.lock:
            for conversation in self._conversations.values():
                for message in reversed(conversation):
                    if message["id"] == message_id:
                        message["status"] = status
                        if self.store is not None:
                            try:
                                self.store.update_status(message_id, status)
                            except Exception:
                                pass
                        self.dirty = True
                        self.revision += 1
                        return

    def set_status(self, status, error=""):
        with self.lock:
            self.backend_status = status
            self.backend_error = error
            self.dirty = True
            self.revision += 1

    def set_address(self, address):
        with self.lock:
            self.address = address
            self.dirty = True

    def set_peer(self, peer):
        peer = normalize_peer(peer)
        with self.lock:
            self.peer = peer
            self.config.peer = peer
            if peer:
                self._load_conversation(peer)
                self.unread.pop(peer, None)
            try:
                self.config.save()
            except OSError:
                pass
            self.dirty = True
            self.revision += 1

    def set_name(self, name):
        with self.lock:
            self.config.display_name = name
            try:
                self.config.save()
            except OSError:
                pass
            self.dirty = True
            self.revision += 1

    def clear(self, peer=None):
        with self.lock:
            if peer is None:
                peer = self.peer
            peer = normalize_peer(peer)
            self._conversations[peer] = []
            if self.store is not None:
                try:
                    self.store.clear(peer)
                except Exception:
                    pass
            self.unread.pop(peer, None)
            self.dirty = True
            self.revision += 1

    def messages_for(self, peer):
        peer = normalize_peer(peer)
        with self.lock:
            self._load_conversation(peer)
            messages = list(self._conversations.get(peer, []))
            if peer:
                # Startup and other global notices are kept with the empty
                # peer key and shown above every conversation.
                messages = list(self._conversations.get("", [])) + messages
            messages.sort(key=lambda message: (message["ts"], message["id"]))
            return messages

    def all_messages(self):
        with self.lock:
            messages = [
                message
                for conversation in self._conversations.values()
                for message in conversation
            ]
            messages.sort(key=lambda message: (message["ts"], message["id"]))
            return messages

    @property
    def messages(self):
        return self.all_messages()

    def snapshot(self):
        with self.lock:
            peer = self.peer
            messages = self.messages_for(peer)
            known = self.config.known_by_address(peer) if peer else None
            return {
                "messages": messages,
                "peer": peer,
                "peer_name": known["name"] if known is not None else "",
                "unread": dict(self.unread),
                "address": self.address,
                "status": self.backend_status,
                "error": self.backend_error,
                "name": self.config.display_name,
                "revision": self.revision,
                "has_store": self.store is not None,
            }

    def take_dirty(self):
        with self.lock:
            dirty = self.dirty
            self.dirty = False
            return dirty

    def close(self):
        if self.store is not None:
            try:
                self.store.close()
            except Exception:
                pass
