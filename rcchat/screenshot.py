import time

from PIL import Image, ImageDraw

from .render import load_font, render
from .state import IN, OUT, SYS

PEER = "a1b2c3d4e5f60718293a4b5c6d7e8f90"


def _snapshot():
    now = time.time()
    messages = [
        {"id": 1, "dir": SYS, "text": "online as Cardputer", "status": "", "peer": "", "ts": now - 420},
        {"id": 2, "dir": SYS, "text": "peer set to Alice", "status": "", "peer": "", "ts": now - 360},
        {
            "id": 3,
            "dir": IN,
            "text": "hallo, bist du ueber LoRa erreichbar?",
            "status": "",
            "peer": PEER,
            "ts": now - 300,
        },
        {
            "id": 4,
            "dir": OUT,
            "text": "ja, komme gerade ueber AutoInterface rein",
            "status": "delivered",
            "peer": PEER,
            "ts": now - 240,
        },
        {
            "id": 5,
            "dir": IN,
            "text": "super. schick mir mal die koordinaten",
            "status": "",
            "peer": PEER,
            "ts": now - 180,
        },
        {
            "id": 6,
            "dir": OUT,
            "text": "52.5200, 13.4050",
            "status": "delivered",
            "peer": PEER,
            "ts": now - 120,
        },
        {
            "id": 7,
            "dir": IN,
            "text": "danke, bis gleich",
            "status": "",
            "peer": PEER,
            "ts": now - 60,
        },
        {
            "id": 8,
            "dir": OUT,
            "text": "bis gleich!",
            "status": "delivered",
            "peer": PEER,
            "ts": now - 30,
        },
        {"id": 9, "dir": SYS, "text": "announced", "status": "", "peer": "", "ts": now - 10},
    ]
    return {
        "messages": messages,
        "peer": PEER,
        "peer_name": "Alice",
        "unread": {},
        "address": "0f1e2d3c4b5a69788796a5b4c3d2e1f0",
        "status": "ready",
        "error": "",
        "name": "Cardputer",
        "revision": 9,
    }


def make_screenshot(path, width=320, height=170):
    image = render(width, height, _snapshot(), "bis gleich!", blink=False)
    image.save(path)
    return path


def make_icon(path, size=256):
    image = Image.new("RGB", (size, size), (8, 10, 14))
    draw = ImageDraw.Draw(image)
    margin = size // 12
    draw.rounded_rectangle(
        [(margin, margin), (size - margin, size - margin)],
        radius=size // 8,
        fill=(20, 28, 42),
        outline=(60, 90, 130),
        width=max(2, size // 64),
    )
    bubble = [
        (size * 0.18, size * 0.28),
        (size * 0.82, size * 0.28),
        (size * 0.82, size * 0.66),
        (size * 0.44, size * 0.66),
        (size * 0.30, size * 0.80),
        (size * 0.32, size * 0.66),
        (size * 0.18, size * 0.66),
    ]
    draw.polygon(bubble, fill=(80, 220, 120))
    font = load_font(size // 5)
    label = "RNS"
    box = draw.textbbox((0, 0), label, font=font)
    text_w = box[2] - box[0]
    text_h = box[3] - box[1]
    draw.text(
        ((size - text_w) / 2 - box[0], (size - text_h) / 2 - box[1] - size * 0.04),
        label,
        font=font,
        fill=(20, 28, 42),
    )
    image.save(path)
    return path
