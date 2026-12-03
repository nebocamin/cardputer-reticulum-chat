#!/usr/bin/env python3
import argparse
import os
import sys

APP_DIR = os.path.dirname(os.path.abspath(__file__))
VENDOR_DIR = os.path.join(APP_DIR, "vendor")
if os.path.isdir(VENDOR_DIR) and VENDOR_DIR not in sys.path:
    sys.path.insert(0, VENDOR_DIR)
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from rcchat import __version__
from rcchat.config import Config, is_valid_peer, normalize_peer


def build_parser():
    parser = argparse.ArgumentParser(
        prog="reticulum-chat",
        description="Minimal Reticulum/LXMF chat for the M5 CardputerZero.",
    )
    parser.add_argument("--name", help="display name announced to peers")
    parser.add_argument("--peer", help="peer LXMF address (32 hex characters)")
    parser.add_argument("--config", help="path to config.json")
    parser.add_argument("--data-dir", help="directory for identity and config")
    parser.add_argument("--fb", help="framebuffer device (default /dev/fb0)")
    parser.add_argument("--headless", action="store_true", help="run a terminal chat")
    parser.add_argument(
        "--screenshot", metavar="PATH", help="render a demo frame to a PNG and exit"
    )
    parser.add_argument(
        "--make-icon", metavar="PATH", help="render the app icon to a PNG and exit"
    )
    parser.add_argument("--version", action="version", version=__version__)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    config = Config(path=args.config, data_dir=args.data_dir)

    if args.name:
        config.display_name = args.name.strip()[:24] or config.display_name
    if args.peer:
        peer = normalize_peer(args.peer)
        if not is_valid_peer(peer):
            print("invalid peer address: expected 32 hex characters", file=sys.stderr)
            return 2
        config.peer = peer
        if config.contact_by_address(peer) is None:
            config.add_contact(config.default_contact_name(peer), peer)
    if args.name or args.peer:
        config.ensure_dirs()
        config.save()

    if args.make_icon:
        from rcchat.screenshot import make_icon

        make_icon(args.make_icon)
        return 0

    if args.screenshot:
        from rcchat.screenshot import make_screenshot

        make_screenshot(args.screenshot)
        return 0

    if args.headless:
        from rcchat.headless import run_headless

        run_headless(config)
        return 0

    from rcchat.app import ChatApp

    try:
        ChatApp(config, fb_device=args.fb).run()
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError) as exc:
        print("cannot start UI: {}".format(exc), file=sys.stderr)
        print("try --headless, or check framebuffer/keyboard permissions", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
