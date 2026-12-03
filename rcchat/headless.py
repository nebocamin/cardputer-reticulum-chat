import queue
import sys
import threading
import time

from . import interfaces
from .backend import ReticulumChat
from .config import clean_name, is_valid_peer, normalize_peer
from .state import IN, OUT, ChatState


def _printer(state):
    printed = set()
    while True:
        with state.lock:
            messages = list(state.messages)
            status = state.backend_status
            address = state.address
        for message in messages:
            if message["id"] in printed:
                continue
            printed.add(message["id"])
            if message["dir"] == IN:
                prefix = "<"
            elif message["dir"] == OUT:
                prefix = ">"
            else:
                prefix = "*"
            print("{} {}".format(prefix, message["text"]))
        if status != "ready":
            time.sleep(0.2)
            continue
        if address and not getattr(_printer, "announced", False):
            _printer.announced = True
            print("* my address: {}".format(address))
        time.sleep(0.2)


def run_headless(config):
    state = ChatState(config)
    backend = ReticulumChat(config, state)
    backend.start()
    threading.Thread(target=_printer, args=(state,), daemon=True).start()

    lines = queue.Queue()

    def reader():
        for line in sys.stdin:
            lines.put(line.rstrip("\n"))
        lines.put(None)

    threading.Thread(target=reader, daemon=True).start()
    print("reticulum chat (headless). /help for commands, /quit to exit.")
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
                    if config.contact_by_address(peer) is None:
                        config.add_contact(
                            config.default_contact_name(peer), peer
                        )
                    state.set_peer(peer)
                    contact = config.contact_by_address(peer)
                    label = contact["name"] if contact else peer[:8]
                    print("* peer set to {}".format(label))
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
            elif command in ("name", "me") and argument:
                state.set_name(argument[:24])
                backend.set_display_name(argument[:24])
                print("* name set to {}".format(argument[:24]))
            elif command == "addr":
                print("* my address: {}".format(state.address or "not ready yet"))
            elif command == "peer":
                contact = (
                    config.contact_by_address(state.peer)
                    if state.peer
                    else None
                )
                label = contact["name"] if contact else (state.peer or "not set")
                print("* peer: {}".format(label))
            elif command == "announce":
                backend.announce()
            elif command in ("help", "?"):
                print(
                    "* /contacts /settings /to <name|#|hex> /save [name] "
                    "/add <name> <hex> /del <name> /name <text> "
                    "/addr /peer /announce /quit"
                )
            else:
                print("* unknown command")
            continue
        if not state.peer:
            print("* no peer set; use Tab or /to <name|#|hex>")
            continue
        message_id = state.add(OUT, text, status="sending")
        backend.send(text, state.peer, message_id)
    backend.stop()
