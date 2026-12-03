import time
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .state import IN, OUT, SYS

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)

BG = (8, 10, 14)
BAR = (20, 28, 42)
BAR_TEXT = (150, 200, 255)
BAR_DIM = (105, 120, 145)
IN_TEXT = (115, 205, 255)
OUT_TEXT = (150, 250, 170)
OUT_PENDING = (95, 150, 110)
SYS_TEXT = (205, 195, 120)
ERR_TEXT = (255, 110, 110)
INPUT_BG = (18, 22, 30)
INPUT_TEXT = (240, 240, 240)
PLACEHOLDER = (90, 100, 120)
BORDER = (45, 55, 75)
PICK_SEL = (28, 42, 62)
PICK_TEXT = (235, 240, 250)
PICK_DIM = (130, 150, 175)
PICK_NUM = (120, 200, 255)
SET_ON = (120, 230, 150)
SET_OFF = (150, 165, 185)
SET_EDIT = (255, 235, 150)


@lru_cache(maxsize=None)
def load_font(size):
    for path in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _clean(text):
    text = "".join(
        char if char in "\n\t" or char.isprintable() else " " for char in text
    )
    return text[:4000]


def wrap_text(draw, text, font, max_width):
    lines = []
    for paragraph in text.split("\n"):
        if paragraph == "":
            lines.append("")
            continue
        current = ""
        for word in paragraph.split(" "):
            candidate = word if not current else current + " " + word
            if draw.textlength(candidate, font=font) <= max_width:
                current = candidate
                continue
            if current:
                lines.append(current)
                current = ""
            while draw.textlength(word, font=font) > max_width:
                cut = 1
                while (
                    cut < len(word)
                    and draw.textlength(word[: cut + 1], font=font) <= max_width
                ):
                    cut += 1
                lines.append(word[:cut])
                word = word[cut:]
            current = word
        if current:
            lines.append(current)
    return lines


def _ellipsize(draw, text, font, max_width):
    if draw.textlength(text, font=font) <= max_width:
        return text
    suffix = "..."
    while text and draw.textlength(text + suffix, font=font) > max_width:
        text = text[:-1]
    return text + suffix if text else suffix


def _message_line(message):
    direction = message["dir"]
    text = _clean(message["text"])
    status = message.get("status") or ""
    stamp = ""
    ts = message.get("ts")
    if ts and direction in (IN, OUT):
        try:
            stamp = time.strftime("%H:%M ", time.localtime(float(ts)))
        except (TypeError, ValueError, OSError):
            stamp = ""
    if direction == IN:
        return stamp + "< " + text, IN_TEXT
    if direction == OUT:
        if "failed" in status:
            return stamp + "> " + text + " [x]", ERR_TEXT
        if status in ("sending", "queued"):
            return stamp + "> " + text + " ...", OUT_PENDING
        return stamp + "> " + text, OUT_TEXT
    if status == "error" or "failed" in text.lower():
        return "* " + text, ERR_TEXT
    return "* " + text, SYS_TEXT


_LOG_CACHE = {}
_LOG_CACHE_LIMIT = 8


def build_log(snapshot, draw, font, max_width):
    revision = snapshot.get("revision")
    key = (revision, max_width)
    if revision is not None and key in _LOG_CACHE:
        return _LOG_CACHE[key]

    lines = []
    for message in snapshot["messages"]:
        text, color = _message_line(message)
        for line in wrap_text(draw, text, font, max_width):
            lines.append((line, color))

    if revision is not None:
        if len(_LOG_CACHE) >= _LOG_CACHE_LIMIT:
            _LOG_CACHE.clear()
        _LOG_CACHE[key] = lines
    return lines


def render(
    width,
    height,
    snapshot,
    input_text,
    blink=True,
    picker=None,
    settings=None,
    input_cursor=None,
    scroll=0,
):
    if picker is not None:
        return render_picker(width, height, picker)
    if settings is not None:
        return render_settings(width, height, settings, blink)

    image = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(image)

    bar_font = load_font(10)
    log_font = load_font(11)
    input_font = load_font(11)

    bar_h = 16
    input_h = 18
    line_h = 13

    draw.rectangle([(0, 0), (width - 1, bar_h - 1)], fill=BAR)

    status = snapshot.get("status", "starting")
    colors = {
        "ready": (80, 220, 120),
        "starting": (240, 200, 80),
        "error": (240, 90, 90),
    }
    dot = colors.get(status, (130, 130, 130))
    draw.ellipse([(5, 6), (11, 12)], fill=dot)

    left = "RNS " + (snapshot.get("name") or "")[:12]
    draw.text((15, 3), left, font=bar_font, fill=BAR_TEXT)

    peer = snapshot.get("peer") or ""
    peer_name = snapshot.get("peer_name") or ""
    if status == "error":
        right = "error"
        right_color = ERR_TEXT
    elif peer:
        right = "-> " + (peer_name or peer[:8])
        right_color = IN_TEXT
    else:
        right = "no peer"
        right_color = BAR_DIM
    left_width = draw.textlength(left, font=bar_font)
    right = _ellipsize(draw, right, bar_font, max(20, width - left_width - 14))
    right_width = draw.textlength(right, font=bar_font)
    draw.text((width - right_width - 4, 3), right, font=bar_font, fill=right_color)

    log_top = bar_h + 3
    log_bottom = height - input_h - 3
    max_width = width - 8
    max_lines = max(1, (log_bottom - log_top) // line_h)

    lines = build_log(snapshot, draw, log_font, max_width)
    try:
        offset = max(0, int(scroll or 0))
    except (TypeError, ValueError):
        offset = 0
    offset = min(offset, max(0, len(lines) - max_lines))
    end = len(lines) - offset
    visible = lines[max(0, end - max_lines) : end]
    y = log_bottom - len(visible) * line_h
    for text, color in visible:
        draw.text((4, y), text, font=log_font, fill=color)
        y += line_h
    if offset:
        marker = "^ {}".format(offset)
        marker_width = draw.textlength(marker, font=bar_font)
        draw.text(
            (width - marker_width - 4, log_top),
            marker,
            font=bar_font,
            fill=BAR_DIM,
        )

    divider_y = height - input_h
    draw.line([(0, divider_y), (width - 1, divider_y)], fill=BORDER)

    prompt_x = 4
    text_y = divider_y + 3
    draw.text((prompt_x, text_y), ">", font=input_font, fill=IN_TEXT)
    text_x = prompt_x + int(draw.textlength("> ", font=input_font))

    available = width - text_x - 6
    if input_text:
        cursor = len(input_text) if input_cursor is None else input_cursor
        cursor = max(0, min(int(cursor), len(input_text)))
        shown = input_text
        while shown and draw.textlength(shown, font=input_font) > available:
            shown = shown[1:]
            if cursor > 0:
                cursor -= 1
        draw.text((text_x, text_y), shown, font=input_font, fill=INPUT_TEXT)
        cursor_x = text_x + int(draw.textlength(shown[:cursor], font=input_font))
        if blink:
            draw.rectangle(
                [(cursor_x + 1, text_y), (cursor_x + 2, text_y + 11)], fill=INPUT_TEXT
            )
    else:
        draw.text(
            (text_x, text_y),
            "Tab=contacts, /help, Left/Right scroll",
            font=input_font,
            fill=PLACEHOLDER,
        )
        if blink:
            draw.rectangle([(text_x, text_y), (text_x + 1, text_y + 11)], fill=IN_TEXT)

    return image


def render_picker(width, height, picker):
    image = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(image)

    entries = picker.get("entries") or picker.get("contacts") or []
    index = picker.get("index", 0)
    peer = picker.get("peer") or ""
    query = picker.get("query") or ""
    unread = picker.get("unread") or {}

    bar_h = 16
    draw.rectangle([(0, 0), (width - 1, bar_h - 1)], fill=BAR)
    bar_font = load_font(10)
    draw.text((6, 3), "Contacts / peers", font=bar_font, fill=BAR_TEXT)
    right = "{}/{}".format(index + 1, len(entries)) if entries else "0/0"
    right_width = draw.textlength(right, font=bar_font)
    draw.text((width - right_width - 4, 3), right, font=bar_font, fill=BAR_DIM)

    top = bar_h + 3
    footer_h = 14
    bottom = height - footer_h
    row_h = 13
    max_rows = max(1, (bottom - top) // row_h)
    font = load_font(11)
    small = load_font(9)

    if entries:
        index = max(0, min(index, len(entries) - 1))
        start = max(0, index - max_rows + 1)
        start = min(start, max(0, len(entries) - max_rows))
        for row, entry in enumerate(entries[start : start + max_rows]):
            position = start + row
            y = top + row * row_h
            selected = position == index
            if selected:
                draw.rectangle(
                    [(0, y), (width - 1, y + row_h - 1)], fill=PICK_SEL
                )
            draw.text(
                (3, y),
                "{:>2}".format(position + 1),
                font=font,
                fill=PICK_NUM if selected else BAR_DIM,
            )
            address = entry["address"]
            short = address[:8]
            short_width = draw.textlength(short, font=small)
            count = int(unread.get(address, 0) or 0)
            count_width = draw.textlength(str(count), font=small) + 6 if count else 0
            name_width = max(20, width - 22 - short_width - count_width - 8)
            name = entry["name"]
            if entry.get("kind") == "peer":
                name = "~" + name
            name = _ellipsize(draw, name, font, name_width)
            peer_entry = entry.get("kind") == "peer"
            draw.text(
                (22, y),
                name,
                font=font,
                fill=PICK_TEXT if selected else ((175, 185, 200) if peer_entry else (200, 205, 215)),
            )
            if count:
                draw.text(
                    (width - short_width - count_width - 1, y + 1),
                    str(count),
                    font=small,
                    fill=SET_EDIT,
                )
            draw.text(
                (width - short_width - 4, y + 1),
                short,
                font=small,
                fill=IN_TEXT if address == peer else BAR_DIM,
            )

        if query:
            footer = "/" + query
            footer_color = SET_EDIT
        else:
            footer = entries[index]["address"]
            footer_color = BAR_DIM
        draw.text(
            (4, height - 12),
            _ellipsize(draw, footer, small, width - 80),
            font=small,
            fill=footer_color,
        )
        hint = "1-9/Enter/Esc"
        hint_width = draw.textlength(hint, font=small)
        draw.text(
            (width - hint_width - 4, height - 12),
            hint,
            font=small,
            fill=BAR_DIM,
        )
    elif query:
        draw.text((6, top + 4), "No match", font=font, fill=BAR_TEXT)
        draw.text(
            (6, top + 22),
            "Backspace edits, Esc clears the filter",
            font=small,
            fill=BAR_DIM,
        )
    else:
        draw.text((6, top + 4), "No contacts yet", font=font, fill=BAR_TEXT)
        draw.text(
            (6, top + 22),
            "Peers are discovered from announces",
            font=small,
            fill=BAR_DIM,
        )
        draw.text(
            (6, top + 36),
            "/add <name> <32-hex>",
            font=small,
            fill=BAR_DIM,
        )
        hint = "Esc=cancel"
        hint_width = draw.textlength(hint, font=small)
        draw.text(
            (width - hint_width - 4, height - 12),
            hint,
            font=small,
            fill=BAR_DIM,
        )

    if query and not entries:
        draw.text(
            (4, height - 12),
            _ellipsize(draw, "/" + query, small, width - 80),
            font=small,
            fill=SET_EDIT,
        )

    return image


def render_settings(width, height, settings, blink=True):
    image = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(image)

    rows = settings.get("rows") or []
    values = settings.get("values") or {}
    index = max(0, min(settings.get("index", 0), max(0, len(rows) - 1)))
    editing = settings.get("edit")
    status = settings.get("status") or ""

    bar_h = 16
    draw.rectangle([(0, 0), (width - 1, bar_h - 1)], fill=BAR)
    bar_font = load_font(10)
    draw.text((6, 3), "Settings", font=bar_font, fill=BAR_TEXT)
    right = "Interfaces"
    right_width = draw.textlength(right, font=bar_font)
    draw.text((width - right_width - 4, 3), right, font=bar_font, fill=BAR_DIM)

    top = bar_h + 4
    footer_h = 16
    bottom = height - footer_h
    row_h = 18
    max_rows = max(1, (bottom - top) // row_h)
    font = load_font(11)
    small = load_font(9)
    value_x = 112
    value_width = max(30, width - value_x - 6)

    draw.line([(0, bottom), (width - 1, bottom)], fill=BORDER)

    for offset, row in enumerate(rows[:max_rows]):
        y = top + offset * row_h
        selected = offset == index
        if selected:
            draw.rectangle([(0, y), (width - 1, y + row_h - 1)], fill=PICK_SEL)

        key = row.get("key", "")
        kind = row.get("kind", "")
        label = row.get("label", "")
        draw.text(
            (8, y + 2),
            _ellipsize(draw, label, font, value_x - 14),
            font=font,
            fill=PICK_TEXT if selected else (200, 205, 215),
        )

        value = values.get(key, "")
        if kind == "toggle":
            shown = "on" if value else "off"
            color = SET_ON if value else SET_OFF
        elif kind in ("text", "number"):
            shown = str(value) if value != "" else "<empty>"
            color = SET_EDIT if editing == key else PICK_TEXT
            if editing == key:
                shown += "_" if blink else " "
        else:
            shown = "<enter>"
            color = BAR_TEXT if selected else BAR_DIM
        draw.text(
            (value_x, y + 2),
            _ellipsize(draw, shown, font, value_width),
            font=font,
            fill=color,
        )

    if status:
        text = status
        lowered = status.lower()
        color = (
            ERR_TEXT
            if any(word in lowered for word in ("failed", "required", "must"))
            else SYS_TEXT
        )
    elif editing:
        text = "Enter=ok  Esc=cancel  Backspace=delete"
        color = BAR_DIM
    else:
        text = "Up/Down=select  Enter=change  Tab=chat"
        color = BAR_DIM
    draw.text(
        (4, height - 13),
        _ellipsize(draw, text, small, width - 8),
        font=small,
        fill=color,
    )

    return image
