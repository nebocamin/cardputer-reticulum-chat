import os
import tempfile
import unittest

from rcchat import interfaces
from rcchat.config import Config


CONFIG_TEXT = """# keep this comment
[reticulum]
  enable_transport = False
  share_instance = Yes

[interfaces]
  # my local mesh
  [[My LAN]]
    type = AutoInterface
    enabled = Yes
    group_id = abcdef

  [[RNode LoRa]]
    type = RNodeInterface
    interface_enabled = true
    port = /dev/ttyACM0

  [[My TCP]]
    type = TCPClientInterface
    interface_enabled = Yes
    target_host = 2001:db8::1
    target_port = 4242
"""


class InterfaceSettingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = Config(data_dir=self.tmp.name)
        self.path = os.path.join(self.config.rns_dir, "config")
        self.config.ensure_dirs()
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(CONFIG_TEXT)

    def tearDown(self):
        self.tmp.cleanup()

    def read(self):
        with open(self.path, "r", encoding="utf-8") as handle:
            return handle.read()

    def test_load_accepts_interface_enabled(self):
        values = interfaces.load_interface_settings(self.config)
        self.assertTrue(values["tcp_enabled"])
        self.assertTrue(values["auto_enabled"])
        self.assertEqual(values["tcp_host"], "2001:db8::1")
        self.assertEqual(values["tcp_port"], 4242)

    def test_save_preserves_comments_and_unrelated_interfaces(self):
        values = interfaces.load_interface_settings(self.config)
        values["tcp_enabled"] = False
        values["auto_enabled"] = False
        values["tcp_host"] = "example.net"
        values["tcp_port"] = 1234
        error, cleaned = interfaces.save_interface_settings(self.config, values)
        self.assertEqual(error, "")
        text = self.read()
        self.assertIn("# keep this comment", text)
        self.assertIn("# my local mesh", text)
        self.assertIn("[[RNode LoRa]]", text)
        self.assertIn("group_id = abcdef", text)
        self.assertIn("target_host = example.net", text)
        self.assertIn("target_port = 1234", text)

        reloaded = interfaces.load_interface_settings(self.config)
        self.assertFalse(reloaded["tcp_enabled"])
        self.assertFalse(reloaded["auto_enabled"])
        self.assertEqual(reloaded["tcp_host"], "example.net")

    def test_save_creates_missing_sections(self):
        os.unlink(self.path)
        values = interfaces.default_interface_settings()
        values["tcp_enabled"] = True
        values["tcp_host"] = "10.0.0.1"
        values["tcp_port"] = 4242
        error, _cleaned = interfaces.save_interface_settings(self.config, values)
        self.assertEqual(error, "")
        reloaded = interfaces.load_interface_settings(self.config)
        self.assertTrue(reloaded["tcp_enabled"])
        self.assertEqual(reloaded["tcp_host"], "10.0.0.1")

    def test_validation(self):
        values = interfaces.default_interface_settings()
        values["tcp_enabled"] = True
        values["tcp_host"] = ""
        _cleaned, error = interfaces.clean_interface_values(values)
        self.assertEqual(error, "TCP host required")

        values["tcp_host"] = "host"
        values["tcp_port"] = 70000
        _cleaned, error = interfaces.clean_interface_values(values)
        self.assertEqual(error, "port must be 1-65535")

    def test_host_filtering(self):
        self.assertEqual(interfaces.clean_host(" host name\n"), "hostname")
        self.assertEqual(interfaces.clean_host("2001:db8::1"), "2001:db8::1")
        self.assertEqual(interfaces.clean_host("[::1]"), "[::1]")


if __name__ == "__main__":
    unittest.main()
