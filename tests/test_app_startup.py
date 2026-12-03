import tempfile
import threading
import unittest
from unittest import mock

from rcchat.config import Config

try:
    from rcchat import app as app_module
except ImportError:  # Pillow/evdev are only available on the device.
    app_module = None


class FakeFramebuffer:
    width = 320
    height = 170
    events = []

    def __init__(self, _device=None):
        pass

    def open(self):
        FakeFramebuffer.events.append("fb.open")

    def show(self, _image):
        FakeFramebuffer.events.append("fb.show")

    def close(self):
        FakeFramebuffer.events.append("fb.close")


class FakeKeyboard:
    available = False
    events = []

    def poll(self):
        return []

    def close(self):
        FakeKeyboard.events.append("keyboard.close")


class FakeBackend:
    def __init__(self, chat_app):
        self.chat_app = chat_app

    def start(self):
        FakeFramebuffer.events.append("backend.start")
        self.chat_app.main_thread = (
            threading.current_thread() is threading.main_thread()
        )
        # Stop the UI loop after the single startup iteration.
        self.chat_app.running = False

    def stop(self):
        FakeFramebuffer.events.append("backend.stop")


@unittest.skipIf(app_module is None, "Pillow/evdev not installed")
class StartupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = Config(data_dir=self.tmp.name)
        FakeFramebuffer.events = []
        FakeKeyboard.events = []

    def tearDown(self):
        self.tmp.cleanup()

    def test_backend_starts_on_main_thread_after_first_frame(self):
        with mock.patch.object(app_module, "Framebuffer", FakeFramebuffer), \
                mock.patch.object(app_module, "Keyboard", FakeKeyboard), \
                mock.patch.object(app_module, "render", lambda *a, **k: object()):
            chat = app_module.ChatApp(self.config)
            chat.backend = FakeBackend(chat)
            chat.run()

        self.assertTrue(chat.main_thread)
        self.assertLess(
            FakeFramebuffer.events.index("fb.show"),
            FakeFramebuffer.events.index("backend.start"),
        )


if __name__ == "__main__":
    unittest.main()
