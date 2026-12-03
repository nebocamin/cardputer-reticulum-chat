import threading
import time

IN = "in"
OUT = "out"
SYS = "sys"

MAX_MESSAGES = 400
TRIM_COUNT = 80


class ChatState:
    def __init__(self, config):
        self.config = config
        self.lock = threading.RLock()
        self.messages = []
        self.peer = config.peer
        self.address = ""
        self.backend_status = "starting"
        self.backend_error = ""
        self.dirty = True
        self.revision = 0
        self._seq = 0

    def add(self, direction, text, status="", peer=""):
        with self.lock:
            self._seq += 1
            message_id = self._seq
            self.messages.append(
                {
                    "id": message_id,
                    "dir": direction,
                    "text": text,
                    "status": status,
                    "peer": peer,
                    "ts": time.time(),
                }
            )
            if len(self.messages) > MAX_MESSAGES:
                del self.messages[:TRIM_COUNT]
            self.dirty = True
            self.revision += 1
            return message_id

    def update_status(self, message_id, status):
        with self.lock:
            for message in reversed(self.messages):
                if message["id"] == message_id:
                    message["status"] = status
                    self.dirty = True
                    self.revision += 1
                    return

    def set_status(self, status, error=""):
        with self.lock:
            self.backend_status = status
            self.backend_error = error
            self.dirty = True

    def set_address(self, address):
        with self.lock:
            self.address = address
            self.dirty = True

    def set_peer(self, peer):
        with self.lock:
            self.peer = peer
            self.config.peer = peer
            try:
                self.config.save()
            except OSError:
                pass
            self.dirty = True

    def set_name(self, name):
        with self.lock:
            self.config.display_name = name
            try:
                self.config.save()
            except OSError:
                pass
            self.dirty = True

    def clear(self):
        with self.lock:
            self.messages.clear()
            self.dirty = True
            self.revision += 1

    def snapshot(self):
        with self.lock:
            contact = self.config.contact_by_address(self.peer)
            return {
                "messages": list(self.messages),
                "peer": self.peer,
                "peer_name": contact["name"] if contact is not None else "",
                "address": self.address,
                "status": self.backend_status,
                "error": self.backend_error,
                "name": self.config.display_name,
                "revision": self.revision,
            }

    def take_dirty(self):
        with self.lock:
            dirty = self.dirty
            self.dirty = False
            return dirty
