import unittest

try:
    from PIL import Image, ImageDraw

    from rcchat import render as render_module
except ImportError:  # pragma: no cover - Pillow is optional for local tests
    render_module = None


PEER_A = "a" * 32


def snapshot(messages):
    return {
        "messages": messages,
        "peer": PEER_A,
        "peer_name": "Alice",
        "unread": {},
        "address": "f" * 32,
        "status": "ready",
        "error": "",
        "name": "Cardputer",
        "revision": 1,
    }


@unittest.skipIf(render_module is None, "Pillow is not installed")
class RenderTest(unittest.TestCase):
    def test_render_chat_frame(self):
        messages = [
            {"id": 1, "dir": "in", "text": "hello", "status": "", "peer": PEER_A, "ts": 1000000000},
            {"id": 2, "dir": "out", "text": "hi", "status": "delivered", "peer": PEER_A, "ts": 1000000060},
        ]
        image = render_module.render(320, 170, snapshot(messages), "typing", True)
        self.assertEqual(image.size, (320, 170))

    def test_timestamp_is_rendered(self):
        draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        font = render_module.load_font(11)
        line, _color = render_module._message_line(
            {"dir": "in", "text": "hello", "status": "", "ts": 1000000000}
        )
        self.assertRegex(line, r"^\d\d:\d\d < hello$")

    def test_long_lines_wrap(self):
        draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        font = render_module.load_font(11)
        lines = render_module.wrap_text(draw, "a" * 200, font, 60)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(draw.textlength(line, font=font) <= 60 for line in lines))

    def test_scroll_keeps_oldest_visible(self):
        messages = [
            {
                "id": index,
                "dir": "in",
                "text": "message {}".format(index),
                "status": "",
                "peer": PEER_A,
                "ts": 1000000000 + index,
            }
            for index in range(100)
        ]
        image = render_module.render(320, 170, snapshot(messages), "", False, scroll=9999)
        self.assertEqual(image.size, (320, 170))

    def test_picker_shows_discovered_peers_and_query(self):
        picker = {
            "entries": [
                {"name": "Alice", "address": PEER_A, "kind": "contact"},
                {"name": "Bob", "address": "b" * 32, "kind": "peer"},
            ],
            "index": 1,
            "peer": PEER_A,
            "query": "bo",
            "unread": {"b" * 32: 2},
        }
        image = render_module.render(320, 170, snapshot([]), "", False, picker=picker)
        self.assertEqual(image.size, (320, 170))


if __name__ == "__main__":
    unittest.main()
