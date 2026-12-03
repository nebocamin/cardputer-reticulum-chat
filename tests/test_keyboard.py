import types
import unittest

from rcchat.keyboard import Keyboard


KEY = {
    30: "KEY_A",
    48: "KEY_B",
    2: "KEY_1",
    42: "KEY_LEFTSHIFT",
    29: "KEY_LEFTCTRL",
    46: "KEY_C",
    38: "KEY_L",
    14: "KEY_BACKSPACE",
    106: "KEY_RIGHT",
    105: "KEY_LEFT",
    103: "KEY_UP",
    108: "KEY_DOWN",
    102: "KEY_HOME",
    107: "KEY_END",
    104: "KEY_PAGEUP",
    109: "KEY_PAGEDOWN",
    15: "KEY_TAB",
    28: "KEY_ENTER",
    58: "KEY_CAPSLOCK",
    57: "KEY_SPACE",
    12: "KEY_MINUS",
    26: "KEY_LEFTBRACE",
}


def make_keyboard(vendor=False):
    keyboard = Keyboard.__new__(Keyboard)
    keyboard.ecodes = types.SimpleNamespace(KEY=KEY)
    keyboard._letters = {30: "a", 48: "b"}
    keyboard._digits = {2: "1"}
    keyboard.shift = False
    keyboard.ctrl = False
    keyboard.caps = False
    return keyboard


class KeyboardTest(unittest.TestCase):
    def press(self, keyboard, code, value=1, vendor=False):
        events = []
        keyboard._handle(code, value, events, vendor)
        return events

    def test_letters_and_shift(self):
        keyboard = make_keyboard()
        self.assertEqual(self.press(keyboard, 30), [("char", "a")])
        self.press(keyboard, 42)
        self.assertEqual(self.press(keyboard, 30), [("char", "A")])
        self.press(keyboard, 42, 0)
        self.assertEqual(self.press(keyboard, 30), [("char", "a")])

    def test_caps_lock(self):
        keyboard = make_keyboard()
        self.press(keyboard, 58)
        self.assertEqual(self.press(keyboard, 30), [("char", "A")])
        self.press(keyboard, 58)
        self.assertEqual(self.press(keyboard, 30), [("char", "a")])

    def test_shifted_digit(self):
        keyboard = make_keyboard()
        self.press(keyboard, 42)
        self.assertEqual(self.press(keyboard, 2), [("char", "!")])

    def test_repeat_only_for_navigation(self):
        keyboard = make_keyboard()
        self.assertEqual(self.press(keyboard, 30, 2), [])
        self.assertEqual(self.press(keyboard, 14, 2), [("backspace", None)])
        self.assertEqual(self.press(keyboard, 106, 2), [("right", None)])

    def test_navigation_keys(self):
        keyboard = make_keyboard()
        expected = {
            105: "left",
            106: "right",
            103: "up",
            108: "down",
            102: "home",
            107: "end",
            104: "pageup",
            109: "pagedown",
            15: "tab",
            28: "enter",
        }
        for code, name in expected.items():
            self.assertEqual(self.press(keyboard, code), [(name, None)])

    def test_ctrl_c(self):
        keyboard = make_keyboard()
        self.press(keyboard, 29)
        self.assertEqual(self.press(keyboard, 46), [("ctrl_c", None)])
        self.press(keyboard, 29, 0)
        self.assertEqual(self.press(keyboard, 46), [])

    def test_cardputer_symbol_layer(self):
        keyboard = make_keyboard()
        self.assertEqual(
            self.press(keyboard, 26, vendor=True), [("char", "!")]
        )
        self.assertEqual(
            self.press(keyboard, 12, vendor=True), [("char", "-")]
        )


if __name__ == "__main__":
    unittest.main()
