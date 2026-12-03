import os
import threading
import time

from .config import clean_name, is_valid_peer, normalize_peer
from .state import IN, OUT, SYS

ANNOUNCE_INTERVAL = 600
PATH_TIMEOUT = 12
IDENTITY_TIMEOUT = 12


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

    def start(self):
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

        try:
            RNS.Reticulum(configdir=self.config.rns_dir)
            identity = self._load_identity()
            self.identity = identity
            os.makedirs(self.config.data_dir, exist_ok=True)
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

        threading.Thread(target=self._announce_loop, name="rns-announce", daemon=True).start()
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

    def _load_identity(self):
        RNS = self._rns
        path = self.config.identity_path
        if os.path.isfile(path):
            try:
                identity = RNS.Identity.from_file(path)
                if identity is not None:
                    return identity
            except Exception:
                pass
        identity = RNS.Identity()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        identity.to_file(path)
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
            self._remember_contact(address, name=name, notify=False)
        except Exception:
            pass

    def _remember_contact(self, address, name=None, notify=False):
        address = normalize_peer(address)
        if not is_valid_peer(address):
            return False
        new_name = clean_name(name) if name else ""
        existing = self.config.contact_by_address(address)
        if existing is not None:
            if (
                new_name
                and existing["name"].startswith("peer-")
                and not new_name.startswith("peer-")
            ):
                error = self.config.add_contact(new_name, address)
                if error:
                    fallback = "{} ({})".format(new_name[:15], address[:6])
                    self.config.add_contact(fallback, address)
            return False

        contact_name = new_name or self.config.default_contact_name(address)
        error = self.config.add_contact(contact_name, address)
        if error:
            contact_name = "{} ({})".format(contact_name[:15], address[:6])
            error = self.config.add_contact(contact_name, address)
        if error:
            return False
        if notify:
            self.state.add(
                SYS,
                "contact saved: {} ({})".format(contact_name, address[:8]),
            )
        return True

    def _peer_label(self, address):
        if not address:
            return "not set"
        contact = self.config.contact_by_address(address)
        if contact is not None:
            return contact["name"]
        return address[:8]

    def _on_delivery(self, message):
        try:
            text = message.content_as_string()
            if not text:
                text = message.title_as_string() or "(empty message)"
            source = message.source_hash.hex() if message.source_hash else ""
            self.state.add(IN, text, peer=source)
            if source:
                self._remember_contact(source, notify=True)
            if source and not self.state.peer:
                self.state.set_peer(source)
                self.state.add(
                    SYS, "auto-selected " + self._peer_label(source)
                )
        except Exception as exc:
            self.state.add(SYS, "receive failed: {}".format(exc))

    def send(self, text, peer, message_id=None):
        threading.Thread(
            target=self._send_worker,
            args=(text, peer, message_id),
            name="rns-send",
            daemon=True,
        ).start()

    def _send_worker(self, text, peer, message_id):
        RNS = self._rns
        LXMF = self._lxmf
        try:
            if not (self.router and self.destination):
                raise RuntimeError("backend not ready")
            peer = (peer or "").strip().lower()
            if len(peer) != 32:
                raise ValueError("peer address must be 32 hex characters")
            destination_hash = bytes.fromhex(peer)

            if not RNS.Transport.has_path(destination_hash):
                RNS.Transport.request_path(destination_hash)
                deadline = time.time() + PATH_TIMEOUT
                while not RNS.Transport.has_path(destination_hash):
                    if time.time() > deadline:
                        break
                    time.sleep(0.25)

            remote_identity = RNS.Identity.recall(destination_hash)
            deadline = time.time() + IDENTITY_TIMEOUT
            while remote_identity is None and time.time() < deadline:
                if not RNS.Transport.has_path(destination_hash):
                    RNS.Transport.request_path(destination_hash)
                time.sleep(0.3)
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
