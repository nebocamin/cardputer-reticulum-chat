import os
import stat
import tempfile
import unittest

from rcchat.store import MessageStore


PEER_A = "a" * 32
PEER_B = "b" * 32


class MessageStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "messages.db")
        self.store = MessageStore(self.path)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_add_and_load_in_order(self):
        first = self.store.add(PEER_A, "in", "hello", "", 10.0)
        second = self.store.add(PEER_A, "out", "hi", "delivered", 11.0)
        self.store.add(PEER_B, "in", "other", "", 12.0)

        messages = self.store.load(PEER_A)
        self.assertEqual([message["id"] for message in messages], [first, second])
        self.assertEqual([message["text"] for message in messages], ["hello", "hi"])
        self.assertEqual(messages[1]["status"], "delivered")
        self.assertEqual(len(self.store.load(PEER_B)), 1)

    def test_update_status(self):
        message_id = self.store.add(PEER_A, "out", "hello", "sending", 10.0)
        self.store.update_status(message_id, "delivered")
        self.assertEqual(self.store.load(PEER_A)[0]["status"], "delivered")

    def test_clear_only_one_peer(self):
        self.store.add(PEER_A, "in", "a", "", 10.0)
        self.store.add(PEER_B, "in", "b", "", 11.0)
        self.store.clear(PEER_A)
        self.assertEqual(self.store.load(PEER_A), [])
        self.assertEqual(len(self.store.load(PEER_B)), 1)

    def test_limit_returns_newest(self):
        for index in range(20):
            self.store.add(PEER_A, "in", str(index), "", float(index))
        messages = self.store.load(PEER_A, limit=5)
        self.assertEqual([message["text"] for message in messages], ["15", "16", "17", "18", "19"])

    def test_persists_across_reopen(self):
        self.store.add(PEER_A, "in", "hello", "", 10.0)
        self.store.close()
        self.store = MessageStore(self.path)
        self.assertEqual(self.store.load(PEER_A)[0]["text"], "hello")

    def test_database_is_private(self):
        mode = stat.S_IMODE(os.stat(self.path).st_mode)
        self.assertEqual(mode & 0o077, 0)

    def test_unfinished_messages_are_failed_after_reopen(self):
        self.store.add(PEER_A, "out", "queued", "queued", 10.0)
        self.store.add(PEER_A, "out", "sending", "sending", 11.0)
        self.store.add(PEER_A, "out", "sent", "delivered", 12.0)
        self.store.close()
        self.store = MessageStore(self.path)
        statuses = [message["status"] for message in self.store.load(PEER_A)]
        self.assertEqual(statuses, ["failed", "failed", "delivered"])

    def test_uppercase_peer_is_normalized(self):
        self.store.add(PEER_A.upper(), "in", "hello", "", 10.0)
        self.assertEqual(len(self.store.load(PEER_A)), 1)


if __name__ == "__main__":
    unittest.main()
