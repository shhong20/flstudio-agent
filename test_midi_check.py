import json
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import midi_check as mc


class TestMidiCheck(unittest.TestCase):
    def test_status(self):
        for tx, rx, expected in [
            ("silent", "silent", "TX_NO_SYSEX"),
            ("silent", "heartbeat", "HEARTBEAT_ON_RX"),
            ("heartbeat", "silent", "TX_HEARTBEAT_AFTER_CHECK"),
            ("sysex", "silent", "TX_SYSEX_WITHOUT_HEARTBEAT"),
            ("open_failed", "silent", "TX_UNAVAILABLE"),
        ]:
            self.assertEqual(mc.classify({"TX": tx, "RX": rx}), expected)

    @patch("midi_check.subprocess.run")
    def test_ping_and_privacy(self, run):
        data = {"status": "NO_HEARTBEAT", "checks": [
            {"check": "Heartbeat from FL Studio", "ok": True, "detail": "private"},
            {"check": "Ping round trip", "ok": False}, {"check": "private", "ok": True}]}
        run.return_value = SimpleNamespace(stdout=json.dumps(data), returncode=1)
        result = mc.check("bridge")
        self.assertEqual(result["result"], "PING_FAILED")
        self.assertEqual(result["checks"], {"heartbeat": True, "ping": False})
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual(run.call_args.args[0], ["bridge", "doctor", "--json"])

    @patch("midi_check.subprocess.run")
    def test_fail_closed(self, run):
        run.return_value = SimpleNamespace(stdout='{"status":"READY"}', returncode=1)
        with self.assertRaises(ValueError):
            mc.check("bridge")
        run.return_value.returncode = 0
        self.assertEqual(mc.check("bridge")["result"], "READY")

    @patch("midi_check.time.monotonic", side_effect=[0, 1, 2, 5])
    def test_receive_only(self, clock):
        midi = MagicMock()
        midi.get_input_names.return_value = ["FLStudioMCP TX 1", "FLStudioMCP RX extra", "private"]
        port = midi.open_input.return_value.__enter__.return_value
        port.poll.side_effect = [SimpleNamespace(type="sysex", data=(1,)), None]
        protocol = MagicMock(DIR_HEARTBEAT=3)
        protocol.decode_message.return_value = (3, "00000000", {})
        self.assertEqual(mc.listen(midi, protocol), {"TX": "heartbeat", "RX": "missing"})
        midi.open_input.assert_called_once_with("FLStudioMCP TX 1")
        midi.open_output.assert_not_called()
        midi.open_input.return_value.__exit__.assert_called_once()

    def test_busy_and_duplicate(self):
        midi = MagicMock()
        midi.get_input_names.return_value = ["FLStudioMCP RX", "FLStudioMCP TX 1", "FLStudioMCP TX 2"]
        midi.open_input.side_effect = OSError("private")
        self.assertEqual(mc.listen(midi, None), {"TX": "ambiguous", "RX": "open_failed"})

    @patch("midi_check.subprocess.run")
    def test_no_heartbeat_listens(self, run):
        run.return_value = SimpleNamespace(returncode=1, stdout=json.dumps({
            "status": "NO_HEARTBEAT", "checks": [{"check": "Heartbeat from FL Studio", "ok": False}]}))
        pkg = MagicMock()
        pkg.protocol.port_names_overridden.return_value = False
        with patch.dict("sys.modules", {"fl_studio_mcp": pkg, "mido": MagicMock()}), \
                patch("midi_check.listen", return_value={"TX": "silent", "RX": "heartbeat"}) as listen:
            self.assertEqual(mc.check("bridge")["result"], "HEARTBEAT_ON_RX")
            pkg.protocol.port_names_overridden.return_value = True
            self.assertEqual(mc.check("bridge")["result"], "CUSTOM_PORTS")
            listen.assert_called_once()
