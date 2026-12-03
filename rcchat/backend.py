import os
import queue
import threading
import time

from .config import clean_name, is_valid_peer, normalize_peer
from .state import IN, SYS

ANNOUNCE_INTERVAL = 600
PATH_TIMEOUT = 15
IDENTITY_TIMEOUT = 15
READY_TIMEOUT = 20
PEER_SAVE_INTERVAL = 5


class _AnnounceHandler:
    aspect_filter = "lxmf.delivery"

    def __init__(self, backend):
        self.backend = backend

    def received_announce(self, destination_hash, announced_identity, app_data):
        self.backend._on_announce(destination_hash, app_data)


class ReticulumChat:
    def __init__(self, config, state):
        self.config = config
        self.state = state
        self.router = None
        self.destination = None
        self.identity = None
        self._rns = None
        self._lxmf = None
        self._announce_handler = None
        self._stop = threading.Event()
        self._start_lock = threading.Lock()
        self._started = False
        self._send_queue = queue.Queue()
        self._sender = None
        self._last_peer_save = 0.0

    def start(self):
        # RNS and LXMF install SIGINT/SIGTERM handlers, which Python only
        # allows on the main thread.  Callers must therefore start the
        # backend from the main thread and may paint a startup frame first.
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Reticulum must be started from the main thread")
        with self._start_lock:
            if self._started:
                return True
        self.state.set_status("starting")
        try:
            import RNS
            import LXMF
        except Exception as exc:
            message = "RNS/LXMF not installed: {}".format(exc)
            self.state.add(SYS, message)
            self.state.set_status("error", message)
            return False

        self._rns = RNS
        self._lxmf = LXMF
        if self._sender is None:
            self._sender = threading.Thread(
                target=self._sender_loop, name="rns-send", daemon=True
            )
            self._sender.start()

        try:
            self.config.ensure_dirs()
            self.state.add(SYS, "loading identity...")
            identity = self._load_identity()
            self.identity = identity
            self.state.add(SYS, "opening Reticulum interfaces...")
            RNS.Reticulum(configdir=self.config.rns_dir)
            router = LXMF.LXMRouter(identity=identity, storagepath=self.config.data_dir)
            self.router = router
            router.register_delivery_callback(self._on_delivery)
            destination = router.register_delivery_identity(
                identity, display_name=self.config.display_name
            )
            self.destination = destination
            self.state.set_address(destination.hash.hex())
            try:
                handler = _AnnounceHandler(self)
                RNS.Transport.register_announce_handler(handler)
                self._announce_handler = handler
            except Exception:
                self._announce_handler = None
            self.config.secure_files()
            self.state.set_status("ready")
            self.state.add(SYS, "online as {}".format(self.config.display_name))
            try:
                router.announce(destination.hash)
            except Exception:
                pass
        except Exception as exc:
            message = "Reticulum start failed: {}".format(exc)
            self.state.add(SYS, message)
            self.state.set_status("error", message)
            return False

        with self._start_lock:
            self._started = True
        threading.Thread(
            target=self._announce_loop, name="rns-announce", daemon=True
        ).start()
        return True

    def stop(self):
        if self._announce_handler is not None and self._rns is not None:
            try:
                self._rns.Transport.deregister_announce_handler(
                    self._announce_handler
                )
            except Exception:
                pass
            self._announce_handler = None
        self._stop.set()
        try:
            self._send_queue.put_nowait(None)
        except Exception:
            pass

    def _load_identity(self):
        RNS = self._rns
        path = self.config.identity_path
        if os.path.isfile(path):
            try:
                identity = RNS.Identity.from_file(path)
            except Exception as exc:
                raise RuntimeError(
                    "cannot read identity {}: {} (refusing to overwrite it)".format(
                        path, exc
                    )
                ) from exc
            if identity is None:
                raise RuntimeError(
                    "identity {} is invalid or empty; refusing to overwrite it".format(
                        path
                    )
                )
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
            return identity

        identity = RNS.Identity()
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        tmp = path + ".tmp"
        try:
            identity.to_file(tmp)
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
            os.chmod(path, 0o600)
        finally:
            try:
                if os.path.exists(tmp):
                    os.unlink(tmp)
            except OSError:
                pass
        return identity

    def _announce_loop(self):
        while not self._stop.wait(ANNOUNCE_INTERVAL):
            self.announce()

    def announce(self):
        if not (self.router and self.destination):
            self.state.add(SYS, "announce failed: backend not ready")
            return
        try:
            self.router.announce(self.destination.hash)
            self.state.add(SYS, "announced")
        except Exception as exc:
            self.state.add(SYS, "announce failed: {}".format(exc))

    def set_display_name(self, name):
        self.config.display_name = name
        if self.destination is not None:
            try:
                self.destination.display_name = name
                self.router.announce(self.destination.hash)
            except Exception:
                pass

    def _on_announce(self, destination_hash, app_data):
        try:
            if self.destination is not None and destination_hash == self.destination.hash:
                return
            address = normalize_peer(destination_hash.hex())
            name = ""
            if self._lxmf is not None:
                name = self._lxmf.display_name_from_app_data(app_data)
            self._remember_peer(address, name=name, source="announce")
        except Exception:
            pass

    def _remember_peer(self, address, name=None, source="announce"):
        address = normalize_peer(address)
        if not is_valid_peer(address):
            return False
        # A saved contact always wins.  Announces and incoming messages only
        # update the bounded, prunable discovered-peer cache.
        if self.config.contact_by_address(address) is not None:
            return False
        new_name = clean_name(name) if name else ""
        added = self.config.add_peer(new_name, address, source=source)
        now = time.time()
        if added and now - self._last_peer_save >= PEER_SAVE_INTERVAL:
            self._last_peer_save = now
            try:
                self.config.save()
            except OSError:
                pass
        return added

    def _peer_label(self, address):
        if not address:
            return "not set"
        known = self.config.known_by_address(address)
        if known is not None:
            return known["name"]
        return address[:8]

    def _on_delivery(self, message):
        try:
            text = message.content_as_string()
            if not text:
                text = message.title_as_string() or "(empty message)"
            source = message.source_hash.hex() if message.source_hash else ""
            if source:
                self._remember_peer(source, source="message")
            self.state.add(IN, text, peer=source)
            if source and not self.state.peer:
                self.state.set_peer(source)
                self.state.add(SYS, "auto-selected " + self._peer_label(source))
        except Exception as exc:
            self.state.add(SYS, "receive failed: {}".format(exc))

    def send(self, text, peer, message_id=None):
        peer = normalize_peer(peer)
        if not is_valid_peer(peer):
            self.state.update_status(message_id, "failed")
            self.state.add(SYS, "send failed: peer address must be 32 hex characters")
            return
        if self.state.backend_status == "error":
            self.state.update_status(message_id, "failed")
            self.state.add(SYS, "send failed: Reticulum is not running")
            return
        self.state.update_status(message_id, "queued")
        self._send_queue.put((text, peer, message_id))

    def _wait_ready(self, timeout=READY_TIMEOUT):
        deadline = time.time() + timeout
        while not self._stop.is_set():
            if self.router is not None and self.destination is not None:
                return True
            if self.state.backend_status == "error":
                return False
            if time.time() >= deadline:
                return False
            self._stop.wait(0.1)
        return False

    def _sender_loop(self):
        while True:
            item = self._send_queue.get()
            if item is None:
                return
            if self._stop.is_set():
                return
            text, peer, message_id = item
            self.state.update_status(message_id, "sending")
            self._deliver(text, peer, message_id)

    def _deliver(self, text, peer, message_id):
        RNS = self._rns
        LXMF = self._lxmf
        try:
            if not self._wait_ready():
                raise RuntimeError("backend not ready")
            destination_hash = bytes.fromhex(peer)

            if not RNS.Transport.has_path(destination_hash):
                RNS.Transport.request_path(destination_hash)
                deadline = time.time() + PATH_TIMEOUT
                while not RNS.Transport.has_path(destination_hash):
                    if self._stop.is_set() or time.time() > deadline:
                        break
                    self._stop.wait(0.25)

            remote_identity = RNS.Identity.recall(destination_hash)
            deadline = time.time() + IDENTITY_TIMEOUT
            while remote_identity is None and time.time() < deadline:
                if self._stop.is_set():
                    raise RuntimeError("backend stopping")
                if not RNS.Transport.has_path(destination_hash):
                    RNS.Transport.request_path(destination_hash)
                self._stop.wait(0.3)
                remote_identity = RNS.Identity.recall(destination_hash)

            if remote_identity is None:
                raise RuntimeError("peer not found; no announce received yet")

            destination = RNS.Destination(
                remote_identity,
                RNS.Destination.OUT,
                RNS.Destination.SINGLE,
                LXMF.APP_NAME,
                "delivery",
            )
            lxm = LXMF.LXMessage(
                destination,
                self.destination,
                text,
                title="",
                desired_method=LXMF.LXMessage.DIRECT,
            )
            lxm.register_delivery_callback(
                lambda _m: self.state.update_status(message_id, "delivered")
            )
            lxm.register_failed_callback(
                lambda _m: self.state.update_status(message_id, "failed")
            )
            self.router.handle_outbound(lxm)
        except Exception as exc:
            self.state.update_status(message_id, "failed")
            self.state.add(SYS, "send failed: {}".format(exc))
