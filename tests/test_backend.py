import os
import stat
import tempfile
import threading
import unittest

from rcchat.backend import ReticulumChat
from rcchat.config import Config
from rcchat.state import ChatState


class FakeIdentity:
    def to_file(self, path):
        with open(path, "wb") as handle:
            handle.write(b"k" * 64)


class FakeRNS:
    Identity = FakeIdentity


class IdentityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = Config(data_dir=self.tmp.name)
        self.state = ChatState(self.config)
        self.backend = ReticulumChat(self.config, self.state)
        self.backend._rns = FakeRNS

    def tearDown(self):
        self.state.close()
        self.tmp.cleanup()

    def test_missing_identity_is_created_private(self):
        identity = self.backend._load_identity()
        self.assertIsInstance(identity, FakeIdentity)
        path = self.config.identity_path
        self.assertTrue(os.path.isfile(path))
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), b"k" * 64)

    def test_start_is_rejected_outside_main_thread(self):
        errors = []

        def run():
            try:
                self.backend.start()
            except Exception as exc:
                errors.append(exc)

        thread = threading.Thread(target=run)
        thread.start()
        thread.join()
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], RuntimeError)

    def test_unreadable_identity_is_not_overwritten(self):
        path = self.config.identity_path
        with open(path, "wb") as handle:
            handle.write(b"do not replace")
        original = FakeRNS.Identity

        class InvalidIdentity:
            @classmethod
            def from_file(cls, _path):
                return None

        FakeRNS.Identity = InvalidIdentity
        try:
            with self.assertRaises(RuntimeError):
                self.backend._load_identity()
        finally:
            FakeRNS.Identity = original
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), b"do not replace")


if __name__ == "__main__":
    unittest.main()
