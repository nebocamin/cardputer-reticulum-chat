import tempfile
import unittest

from rcchat.config import Config
from rcchat.state import IN, OUT, SYS, ChatState


PEER_A = "a" * 32
PEER_B = "b" * 32


class ChatStateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = Config(data_dir=self.tmp.name)
        self.config.add_contact("Alice", PEER_A)
        self.config.add_peer("Bob", PEER_B)
        self.config.peer = PEER_A
        self.config.save()
        self.state = ChatState(self.config)

    def tearDown(self):
        self.state.close()
        self.tmp.cleanup()

    def test_conversations_are_isolated(self):
        self.state.add(IN, "from alice", peer=PEER_A)
        self.state.add(IN, "from bob", peer=PEER_B)
        snapshot = self.state.snapshot()
        self.assertEqual([message["text"] for message in snapshot["messages"]], ["from alice"])
        self.assertNotIn("from bob", [m["text"] for m in snapshot["messages"]])

    def test_unread_tracks_other_peers(self):
        self.state.add(IN, "from bob", peer=PEER_B)
        self.assertEqual(self.state.snapshot()["unread"], {PEER_B: 1})
        self.state.set_peer(PEER_B)
        self.assertEqual(self.state.snapshot()["unread"], {})
        self.assertEqual(
            self.state.snapshot()["messages"][-1]["text"], "from bob"
        )

    def test_global_notices_appear_in_every_conversation(self):
        self.state.add(SYS, "starting")
        self.state.set_peer(PEER_B)
        texts = [message["text"] for message in self.state.snapshot()["messages"]]
        self.assertIn("starting", texts)
        self.assertEqual(
            [message["text"] for message in self.state.messages_for("")],
            ["starting"],
        )

    def test_status_round_trip(self):
        message_id = self.state.add(OUT, "hello", status="sending", peer=PEER_A)
        self.state.update_status(message_id, "delivered")
        self.assertEqual(self.state.messages_for(PEER_A)[-1]["status"], "delivered")

    def test_history_persists_and_reloads_per_peer(self):
        self.state.add(IN, "from alice", peer=PEER_A)
        self.state.add(IN, "from bob", peer=PEER_B)
        self.state.close()

        state = ChatState(self.config)
        try:
            self.assertEqual(
                [m["text"] for m in state.messages_for(PEER_A)], ["from alice"]
            )
            self.assertEqual(
                [m["text"] for m in state.messages_for(PEER_B)], ["from bob"]
            )
        finally:
            state.close()

    def test_clear_only_current_conversation(self):
        self.state.add(IN, "from alice", peer=PEER_A)
        self.state.add(IN, "from bob", peer=PEER_B)
        self.state.clear()
        self.assertEqual(self.state.messages_for(PEER_A), [])
        self.assertEqual(
            [m["text"] for m in self.state.messages_for(PEER_B)], ["from bob"]
        )

    def test_system_messages_are_not_persisted(self):
        self.state.add(SYS, "notice")
        self.state.close()
        state = ChatState(self.config)
        try:
            self.assertEqual(state.messages_for(PEER_A), [])
        finally:
            state.close()


if __name__ == "__main__":
    unittest.main()
