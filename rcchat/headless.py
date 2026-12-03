import queue
import sys
import threading
import time

from . import interfaces
from .backend import ReticulumChat
from .config import clean_name, is_valid_peer, normalize_peer
from .state import IN, OUT, SYS, ChatState


def _peer_label(config, address):
    if not address:
        return "not set"
    known = config.known_by_address(address)
    if known is not None:
        return known["name"]
    return address[:8]


def _printer(state, config):
    printed = set()
    announced = False
    while True:
        for message in state.messages:
            if message["id"] in printed:
                continue
            printed.add(message["id"])
            if message["dir"] == IN:
                prefix = "< " + _peer_label(config, message.get("peer"))
            elif message["dir"] == OUT:
                prefix = "> " + _peer_label(config, message.get("peer"))
            else:
                prefix = "*"
            print("{} {}".format(prefix, message["text"]), flush=True)
        if state.backend_status == "ready" and state.address and not announced:
            announced = True
            print("* my address: {}".format(state.address), flush=True)
        time.sleep(0.2)


def run_headless(config):
    state = ChatState(config)
    if config.load_error:
        state.add(SYS, config.load_error)
    if state.store_error:
        state.add(SYS, state.store_error)
    backend = ReticulumChat(config, state)
    backend.start()
    threading.Thread(
        target=_printer, args=(state, config), daemon=True
    ).start()

    lines = queue.Queue()

    def reader():
        for line in sys.stdin:
            lines.put(line.rstrip("\n"))
        lines.put(None)

    threading.Thread(target=reader, daemon=True).start()
    print("reticulum chat (headless). /help for commands, /quit to exit.")
    try:
        while True:
            try:
                line = lines.get(timeout=0.5)
            except queue.Empty:
                continue
            if line is None:
                break
            text = line.strip()
            if not text:
                continue
            if text.startswith("/"):
                parts = text[1:].split(None, 1)
                command = parts[0].lower()
                argument = parts[1].strip() if len(parts) > 1 else ""
                if command in ("quit", "exit"):
                    break
                if command in ("contacts", "c", "list"):
                    contacts = config.contacts_sorted()
                    if not contacts:
                        print("* no contacts")
                    else:
                        for index, contact in enumerate(contacts, 1):
                            print(
                                "* {:>2}. {} ({})".format(
                                    index, contact["name"], contact["address"]
                                )
                            )
                    peers = config.peers_sorted()
                    if peers:
                        print("* {} discovered peer(s); see /peers".format(len(peers)))
                elif command == "peers":
                    peers = config.peers_sorted()
                    if not peers:
                        print("* no discovered peers")
                    else:
                        for index, peer in enumerate(peers[:50], 1):
                            print(
                                "* {:>2}. {} ({})".format(
                                    index, peer["name"], peer["address"][:8]
                                )
                            )
                elif command in ("settings", "interfaces"):
                    values = interfaces.load_interface_settings(config)
                    state_text = "on" if values["tcp_enabled"] else "off"
                    print("* TCP client: {}".format(state_text))
                    print("* TCP host: {}".format(values["tcp_host"] or "not set"))
                    print("* TCP port: {}".format(values["tcp_port"]))
                    auto_text = "on" if values["auto_enabled"] else "off"
                    print("* AutoInterface: {}".format(auto_text))
                elif command == "to":
                    peer = config.resolve_contact(argument)
                    if not peer:
                        peer = normalize_peer(argument)
                    if is_valid_peer(peer):
                        state.set_peer(peer)
                        print("* peer set to {}".format(_peer_label(config, peer)))
                    else:
                        print("* unknown contact or invalid address")
                elif command == "save":
                    if not state.peer:
                        print("* no peer set")
                    else:
                        contact = config.contact_by_address(state.peer)
                        if argument:
                            name = clean_name(argument)
                        elif contact is not None:
                            name = contact["name"]
                        else:
                            name = config.default_contact_name(state.peer)
                        error = config.add_contact(name, state.peer)
                        if error:
                            print("* save failed: {}".format(error))
                        else:
                            print("* contact saved: {}".format(name))
                elif command == "add":
                    parts = argument.rsplit(None, 1)
                    if len(parts) != 2:
                        print("* usage: /add <name> <32-hex-address>")
                    else:
                        name, raw = parts
                        address = normalize_peer(raw)
                        if not is_valid_peer(address):
                            print("* invalid address")
                        else:
                            error = config.add_contact(name, address)
                            if error:
                                print("* add failed: {}".format(error))
                            else:
                                print("* contact saved: {}".format(clean_name(name)))
                elif command in ("del", "delete", "forget", "remove"):
                    removed = config.remove_contact(argument or state.peer)
                    if removed is None:
                        print("* contact not found")
                    else:
                        print("* contact removed: {}".format(removed["name"]))
                elif command in ("name", "me"):
                    if not argument:
                        print("* name: {}".format(config.display_name))
                    else:
                        name = clean_name(argument)
                        if not name:
                            print("* name required")
                        else:
                            state.set_name(name)
                            backend.set_display_name(name)
                            print("* name set to {}".format(name))
                elif command == "addr":
                    print("* my address: {}".format(state.address or "not ready yet"))
                elif command == "peer":
                    print("* peer: {}".format(_peer_label(config, state.peer)))
                elif command == "announce":
                    backend.announce()
                elif command == "clear":
                    state.clear()
                    state.add(SYS, "history cleared")
                elif command in ("help", "?"):
                    print(
                        "* /contacts /peers /settings /to <name|#|hex> /save [name] "
                        "/add <name> <hex> /del <name> /name [text] "
                        "/addr /peer /announce /clear /quit"
                    )
                else:
                    print("* unknown command")
                continue
            if not state.peer:
                print("* no peer set; use /to <name|#|hex>")
                continue
            message_id = state.add(
                OUT, text, status="sending", peer=state.peer
            )
            backend.send(text, state.peer, message_id)
    finally:
        try:
            config.save()
        except OSError:
            pass
        backend.stop()
        state.close()
