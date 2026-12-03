import os
import select

SHIFT_KEYS = {"KEY_LEFTSHIFT", "KEY_RIGHTSHIFT"}
CTRL_KEYS = {"KEY_LEFTCTRL", "KEY_RIGHTCTRL"}
DIGIT_SHIFT = ")!@#$%^&*("

PUNCTUATION = {
    "KEY_MINUS": ("-", "_"),
    "KEY_EQUAL": ("=", "+"),
    "KEY_LEFTBRACE": ("[", "{"),
    "KEY_RIGHTBRACE": ("]", "}"),
    "KEY_BACKSLASH": ("\\", "|"),
    "KEY_SEMICOLON": (";", ":"),
    "KEY_APOSTROPHE": ("'", '"'),
    "KEY_GRAVE": ("`", "~"),
    "KEY_COMMA": (",", "<"),
    "KEY_DOT": (".", ">"),
    "KEY_SLASH": ("/", "?"),
    "KEY_KPCOMMA": (",", "<"),
    "KEY_KPDOT": (".", ">"),
    "KEY_KPSLASH": ("/", "?"),
    "KEY_KPASTERISK": ("*", "*"),
    "KEY_KPMINUS": ("-", "-"),
    "KEY_KPPLUS": ("+", "+"),
}

SPECIAL = {
    "KEY_ENTER": "enter",
    "KEY_KPENTER": "enter",
    "KEY_BACKSPACE": "backspace",
    "KEY_DELETE": "backspace",
    "KEY_ESC": "esc",
    "KEY_TAB": "tab",
    "KEY_UP": "up",
    "KEY_DOWN": "down",
    "KEY_LEFT": "left",
    "KEY_RIGHT": "right",
    "KEY_HOME": "home",
    "KEY_END": "end",
    "KEY_PAGEUP": "pageup",
    "KEY_PAGEDOWN": "pagedown",
}

REPEATABLE = {
    "KEY_BACKSPACE",
    "KEY_DELETE",
    "KEY_LEFT",
    "KEY_RIGHT",
    "KEY_UP",
    "KEY_DOWN",
    "KEY_HOME",
    "KEY_END",
    "KEY_PAGEUP",
    "KEY_PAGEDOWN",
}

# The built-in Cardputer Zero keyboard (tca8418c) selects its Sym layer in
# hardware.  Those presses arrive as a fixed set of Linux keycodes that
# overlap ordinary US punctuation codes, so they must not be translated as a
# normal keyboard.  Source: /usr/share/keymaps/tca8418_keypad_m5stack_keymap.map
CARDPUTER_SYMBOLS = {
    26: "!",   # KEY_LEFTBRACE
    27: "@",   # KEY_RIGHTBRACE
    39: "#",   # KEY_SEMICOLON
    40: "$",   # KEY_APOSTROPHE
    41: "%",   # KEY_GRAVE
    43: "^",   # KEY_BACKSLASH
    51: "&",   # KEY_COMMA
    52: "*",   # KEY_DOT
    53: "(",   # KEY_SLASH
    94: ")",   # KEY_MUHENKAN
    55: "~",   # KEY_KPASTERISK
    69: "`",   # KEY_NUMLOCK
    70: "_",   # KEY_SCROLLLOCK
    71: "-",   # KEY_KP7
    72: "+",   # KEY_KP8
    73: "=",   # KEY_KP9
    74: "[",   # KEY_KPMINUS
    75: "]",   # KEY_KP4
    76: "{",   # KEY_KP5
    77: "}",   # KEY_KP6
    79: ";",   # KEY_KP1
    80: ":",   # KEY_KP2
    81: "'",   # KEY_KP3
    82: '"',   # KEY_KP0
    83: "<",   # KEY_KPDOT
    85: ">",   # KEY_ZENKAKUHANKAKU
    86: "\\",  # KEY_102ND
    89: "|",   # KEY_RO
    90: ",",   # KEY_KATAKANA
    91: ".",   # KEY_HIRAGANA
    92: "/",   # KEY_HENKAN
    93: "?",   # KEY_KATAKANAHIRAGANA
}


def is_cardputer_device(device):
    name = (getattr(device, "name", "") or "").lower()
    if "tca8418" in name:
        return True
    path = getattr(device, "path", "") or ""
    if not path:
        return False
    try:
        return os.path.realpath(path) == os.path.realpath(
            "/dev/input/cardputer-zero-internal"
        )
    except OSError:
        return False


class Keyboard:
    def __init__(self):
        self.devices = []
        self._vendor = {}
        self.ecodes = None
        self.shift = False
        self.ctrl = False
        self.caps = False
        try:
            import evdev
            from evdev import ecodes, list_devices
        except Exception:
            return

        self.ecodes = ecodes
        self._letters = {
            getattr(ecodes, "KEY_" + char): char for char in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        }
        self._digits = {
            getattr(ecodes, "KEY_" + str(number)): str(number) for number in range(10)
        }

        for path in list_devices():
            device = None
            try:
                device = evdev.InputDevice(path)
                caps = device.capabilities().get(ecodes.EV_KEY, [])
                if ecodes.KEY_A in caps and (
                    ecodes.KEY_ENTER in caps or ecodes.KEY_KPENTER in caps
                ):
                    try:
                        os.set_blocking(device.fd, False)
                    except (AttributeError, OSError):
                        try:
                            device.set_blocking(False)
                        except Exception:
                            pass
                    self.devices.append(device)
                    self._vendor[device.fd] = is_cardputer_device(device)
                else:
                    device.close()
            except Exception:
                if device is not None:
                    try:
                        device.close()
                    except Exception:
                        pass

    @property
    def available(self):
        return bool(self.devices)

    def poll(self):
        events = []
        if not self.devices:
            return events
        try:
            ready, _, _ = select.select([device.fd for device in self.devices], [], [], 0)
        except (OSError, ValueError):
            return events
        for device in self.devices:
            if device.fd not in ready:
                continue
            vendor = self._vendor.get(device.fd, False)
            try:
                for event in device.read():
                    if event.type == self.ecodes.EV_KEY:
                        self._handle(event.code, event.value, events, vendor)
            except (BlockingIOError, OSError):
                pass
        return events

    def _handle(self, code, value, events, vendor=False):
        ecodes = self.ecodes
        name = ecodes.KEY.get(code)
        if name is None:
            return

        if name in SHIFT_KEYS:
            self.shift = value != 0
            return
        if name in CTRL_KEYS:
            self.ctrl = value != 0
            return
        if value == 0:
            return
        if value == 2 and name not in REPEATABLE:
            return
        if name == "KEY_CAPSLOCK":
            if value == 1:
                self.caps = not self.caps
            return
        if self.ctrl:
            if value == 1:
                if name == "KEY_C":
                    events.append(("ctrl_c", None))
                elif name == "KEY_L":
                    events.append(("ctrl_l", None))
            return
        if vendor and code in CARDPUTER_SYMBOLS:
            events.append(("char", CARDPUTER_SYMBOLS[code]))
            return
        if name in SPECIAL:
            events.append((SPECIAL[name], None))
            return
        if name == "KEY_SPACE":
            events.append(("char", " "))
            return
        if code in self._digits:
            char = self._digits[code]
            if self.shift:
                char = DIGIT_SHIFT[int(char)]
            events.append(("char", char))
            return
        if code in self._letters:
            char = self._letters[code]
            if self.caps ^ self.shift:
                char = char.upper()
            else:
                char = char.lower()
            events.append(("char", char))
            return
        if name in PUNCTUATION:
            normal, shifted = PUNCTUATION[name]
            events.append(("char", shifted if self.shift else normal))

    def close(self):
        for device in self.devices:
            try:
                device.close()
            except OSError:
                pass
        self.devices = []
