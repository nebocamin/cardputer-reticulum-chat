import os
import re

from .config import DEFAULT_INTERFACES

TCP_SECTION = "Reticulum Chat TCP"
_NESTED_RE = re.compile(r"^\s*\[\[(.+?)\]\]\s*$")
_TOP_RE = re.compile(r"^\s*\[([^\[\]]+)\]\s*$")
_KEY_RE = re.compile(r"^\s*([A-Za-z0-9_]+)\s*=\s*(.*?)\s*$")
_HOST_STRIP_RE = re.compile(r"[^A-Za-z0-9._:\[\]-]")


def default_interface_settings():
    return dict(DEFAULT_INTERFACES)


def _parse_bool(value, default=False):
    text = str(value or "").strip().lower()
    if text in ("yes", "true", "on", "1"):
        return True
    if text in ("no", "false", "off", "0"):
        return False
    return default


def _format_bool(value):
    return "Yes" if value else "No"


def _parse_entries(text):
    entries = []
    top = ""
    nested = ""
    data = {}
    for line in text.splitlines():
        match = _NESTED_RE.match(line)
        if match:
            nested = match.group(1).strip()
            data = {}
            entries.append((top, nested, data))
            continue
        match = _TOP_RE.match(line)
        if match:
            top = match.group(1).strip().lower()
            nested = ""
            continue
        if not nested:
            continue
        match = _KEY_RE.match(line)
        if match:
            data[match.group(1).lower()] = match.group(2).strip()
    return entries


def _find_data(entries, section=None, interface_type=None):
    if section:
        for top, name, data in entries:
            if top == "interfaces" and name == section:
                return data
    if interface_type:
        for top, _name, data in entries:
            wanted = interface_type.lower()
            if top == "interfaces" and data.get("type", "").lower() == wanted:
                return data
    return None


def load_interface_settings(config):
    values = default_interface_settings()
    path = os.path.join(config.rns_dir, "config")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except (OSError, ValueError):
        return values

    entries = _parse_entries(text)
    tcp = _find_data(entries, section=TCP_SECTION)
    if tcp is None:
        tcp = _find_data(entries, interface_type="TCPClientInterface")
    if tcp is not None:
        enabled = tcp.get("enabled", tcp.get("interface_enabled"))
        values["tcp_enabled"] = _parse_bool(enabled, False)
        values["tcp_host"] = str(tcp.get("target_host") or "").strip()[:120]
        port = str(tcp.get("target_port") or "").strip()
        if port.isdigit():
            values["tcp_port"] = int(port)

    auto = _find_data(entries, interface_type="AutoInterface")
    if auto is not None:
        enabled = auto.get("enabled", auto.get("interface_enabled"))
        values["auto_enabled"] = _parse_bool(enabled, True)
    return values


def clean_host(value):
    return _HOST_STRIP_RE.sub("", str(value or "")).strip()[:120]


def clean_interface_values(values):
    cleaned = default_interface_settings()
    cleaned["tcp_enabled"] = bool(values.get("tcp_enabled", False))
    cleaned["auto_enabled"] = bool(values.get("auto_enabled", True))
    cleaned["tcp_host"] = clean_host(values.get("tcp_host"))
    try:
        port = int(str(values.get("tcp_port", "")).strip())
    except (TypeError, ValueError):
        port = -1
    cleaned["tcp_port"] = port
    if cleaned["tcp_enabled"] and not cleaned["tcp_host"]:
        return cleaned, "TCP host required"
    if not 1 <= port <= 65535:
        return cleaned, "port must be 1-65535"
    return cleaned, ""


def _template_lines():
    return [
        "[reticulum]",
        "  enable_transport = False",
        "  share_instance = Yes",
        "  instance_name = default",
        "",
        "[logging]",
        "  loglevel = 4",
        "",
        "[interfaces]",
        "  [[Default Interface]]",
        "    type = AutoInterface",
        "    enabled = Yes",
    ]


def _stanza_ranges(lines):
    ranges = []
    top = ""
    index = 0
    while index < len(lines):
        match = _TOP_RE.match(lines[index])
        if match:
            top = match.group(1).strip().lower()
            index += 1
            continue
        match = _NESTED_RE.match(lines[index])
        if match:
            name = match.group(1).strip()
            end = index + 1
            while end < len(lines):
                if _TOP_RE.match(lines[end]) or _NESTED_RE.match(lines[end]):
                    break
                end += 1
            ranges.append((top, name, index, end))
            index = end
            continue
        index += 1
    return ranges


def _top_section_range(lines, name):
    start = None
    for index, line in enumerate(lines):
        match = _TOP_RE.match(line)
        if not match:
            continue
        if start is not None:
            return start, index
        if match.group(1).strip().lower() == name:
            start = index
    if start is None:
        return None, None
    return start, len(lines)


def _stanza_has_type(lines, bounds, interface_type):
    _top, _name, start, end = bounds
    wanted = interface_type.lower()
    for line in lines[start + 1 : end]:
        match = _KEY_RE.match(line)
        if match and match.group(1).lower() == "type":
            return match.group(2).strip().lower() == wanted
    return False


def _set_key(lines, start, end, key, value, indent="    "):
    pattern = re.compile(r"^\s*" + re.escape(key) + r"\s*=", re.IGNORECASE)
    for index in range(start, end):
        if pattern.match(lines[index]):
            lines[index] = "{}{} = {}".format(indent, key, value)
            return lines
    lines.insert(end, "{}{} = {}".format(indent, key, value))
    return lines


def save_interface_settings(config, values):
    cleaned, error = clean_interface_values(values)
    if error:
        return error, cleaned

    config.ensure_dirs()
    path = os.path.join(config.rns_dir, "config")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except FileNotFoundError:
        lines = _template_lines()
    except OSError as exc:
        return "config read failed: {}".format(exc), cleaned

    _start, _end = _top_section_range(lines, "interfaces")
    if _start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append("[interfaces]")

    ranges = [
        bounds for bounds in _stanza_ranges(lines) if bounds[0] == "interfaces"
    ]
    auto = next(
        (
            bounds
            for bounds in ranges
            if _stanza_has_type(lines, bounds, "AutoInterface")
        ),
        None,
    )
    if auto is None:
        auto = next(
            (bounds for bounds in ranges if bounds[1] == "Default Interface"), None
        )
    if auto is not None:
        _set_key(
            lines,
            auto[2] + 1,
            auto[3],
            "enabled",
            _format_bool(cleaned["auto_enabled"]),
        )
    else:
        _start, section_end = _top_section_range(lines, "interfaces")
        lines[section_end:section_end] = [
            "",
            "  [[Default Interface]]",
            "    type = AutoInterface",
            "    enabled = {}".format(_format_bool(cleaned["auto_enabled"])),
            "",
        ]

    ranges = [
        bounds for bounds in _stanza_ranges(lines) if bounds[0] == "interfaces"
    ]
    tcp = next((bounds for bounds in ranges if bounds[1] == TCP_SECTION), None)
    if tcp is None:
        tcp = next(
            (
                bounds
                for bounds in ranges
                if _stanza_has_type(lines, bounds, "TCPClientInterface")
            ),
            None,
        )
    if tcp is not None:
        start = tcp[2] + 1
        end = tcp[3]
        _set_key(lines, start, end, "type", "TCPClientInterface")
        _set_key(lines, start, end, "enabled", _format_bool(cleaned["tcp_enabled"]))
        _set_key(lines, start, end, "target_host", cleaned["tcp_host"])
        _set_key(lines, start, end, "target_port", str(cleaned["tcp_port"]))
    else:
        _start, section_end = _top_section_range(lines, "interfaces")
        lines[section_end:section_end] = [
            "",
            "  [[{}]]".format(TCP_SECTION),
            "    type = TCPClientInterface",
            "    enabled = {}".format(_format_bool(cleaned["tcp_enabled"])),
            "    target_host = {}".format(cleaned["tcp_host"]),
            "    target_port = {}".format(cleaned["tcp_port"]),
            "",
        ]

    text = "\n".join(lines).rstrip() + "\n"
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except OSError as exc:
        return "config write failed: {}".format(exc), cleaned
    return "", cleaned
