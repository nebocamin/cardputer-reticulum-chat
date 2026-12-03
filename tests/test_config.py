import json
import os
import stat
import tempfile
import unittest

from rcchat.config import Config, MAX_CONTACTS, MAX_PEERS


PEER_A = "a" * 32
PEER_B = "b" * 32
PEER_C = "c" * 32


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_round_trip(self):
        config = Config(data_dir=self.data_dir)
        self.assertEqual(config.add_contact("Alice", PEER_A), "")
        config.peer = PEER_B
        config.interfaces["tcp_enabled"] = True
        config.interfaces["tcp_host"] = "example.net"
        config.save()

        loaded = Config(data_dir=self.data_dir)
        self.assertEqual(loaded.contact_by_address(PEER_A)["name"], "Alice")
        self.assertEqual(loaded.peer, PEER_B)
        self.assertTrue(loaded.interfaces["tcp_enabled"])
        self.assertEqual(loaded.interfaces["tcp_host"], "example.net")

    def test_files_are_private(self):
        config = Config(data_dir=self.data_dir)
        config.save()
        mode = stat.S_IMODE(os.stat(config.path).st_mode)
        self.assertEqual(mode, 0o600)
        mode = stat.S_IMODE(os.stat(self.data_dir).st_mode)
        self.assertEqual(mode, 0o700)

    def test_legacy_contacts_move_to_discovered_peers(self):
        config = Config(data_dir=self.data_dir)
        config.ensure_dirs()
        legacy = {
            "display_name": "Cardputer",
            "peer": PEER_A,
            "contacts": [
                {"name": "alice", "address": PEER_A},
                {"name": "peer-b", "address": PEER_B},
                {"name": "peer-c", "address": PEER_C},
            ],
        }
        with open(config.path, "w", encoding="utf-8") as handle:
            json.dump(legacy, handle)

        loaded = Config(data_dir=self.data_dir)
        self.assertEqual([contact["name"] for contact in loaded.contacts], ["alice"])
        self.assertEqual(
            {peer["address"] for peer in loaded.peers}, {PEER_B, PEER_C}
        )
        self.assertEqual(loaded.peer, PEER_A)
        self.assertTrue(os.path.exists(config.path + ".pre-peers.bak"))

        entries = loaded.picker_entries("")
        self.assertEqual(entries[0]["kind"], "contact")
        self.assertEqual(entries[0]["address"], PEER_A)
        self.assertTrue(any(entry["address"] == PEER_B for entry in entries))

    def test_corrupt_config_is_backed_up_and_reported(self):
        config = Config(data_dir=self.data_dir)
        config.ensure_dirs()
        with open(config.path, "w", encoding="utf-8") as handle:
            handle.write("{not json")
        loaded = Config(data_dir=self.data_dir)
        self.assertIn("invalid", loaded.load_error)
        self.assertTrue(os.path.exists(config.path + ".corrupt.bak"))

    def test_contact_limit(self):
        config = Config(data_dir=self.data_dir)
        for index in range(MAX_CONTACTS):
            address = "{:032x}".format(index + 1)
            self.assertEqual(config.add_contact("c{}".format(index), address), "")
        error = config.add_contact("overflow", "f" * 32)
        self.assertEqual(error, "contact list is full")
        self.assertEqual(len(config.contacts), MAX_CONTACTS)

    def test_peer_cache_is_bounded(self):
        config = Config(data_dir=self.data_dir)
        for index in range(MAX_PEERS + 10):
            config.add_peer("p{}".format(index), "{:032x}".format(index + 1))
        self.assertEqual(len(config.peers), MAX_PEERS)

    def test_search_and_resolution(self):
        config = Config(data_dir=self.data_dir)
        config.add_contact("Alice", PEER_A)
        config.add_peer("Bob", PEER_B, source="announce")
        self.assertEqual(config.resolve_contact("alice"), PEER_A)
        self.assertEqual(config.resolve_contact("Bob"), PEER_B)
        self.assertEqual(config.resolve_contact(PEER_A.upper()), PEER_A)
        entries = config.picker_entries("bo")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["address"], PEER_B)

    def test_name_collision(self):
        config = Config(data_dir=self.data_dir)
        self.assertEqual(config.add_contact("Alice", PEER_A), "")
        error = config.add_contact("alice", PEER_B)
        self.assertIn("name already used", error)
        self.assertIsNone(config.contact_by_address(PEER_B))

    def test_removing_a_discovered_peer(self):
        config = Config(data_dir=self.data_dir)
        config.add_peer("Bob", PEER_B)
        removed = config.remove_contact("bob")
        self.assertIsNotNone(removed)
        self.assertIsNone(config.known_by_address(PEER_B))


if __name__ == "__main__":
    unittest.main()
