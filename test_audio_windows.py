import asyncio
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import audio_windows as win
import desktop_link as link
from fl_chat import create_server, once


class AudioCheckTests(unittest.TestCase):
    def test_readback_private_and_fresh(self):
        with tempfile.TemporaryDirectory() as root:
            box = Path(root)
            path = box / "audio.json"
            data = dict(checked_at=time.time(), output="unmuted", fl_session="signal",
                        fl_verified=True, extra="omit")
            link.write(path, data)
            report = link.audio_status(box)
            self.assertEqual(set(report), {"output","fl_session","fl_verified","age_seconds"})
            with patch("desktop_link.audio_status", return_value=report), patch(
                    "desktop_link.status", return_value={"connected":False, "running":None}):
                state = asyncio.run(once(create_server(box), "fl_desktop_status", "{}"))
                self.assertFalse(state["connected"])
                self.assertEqual(state["windows_audio_check"], report)
            for change in [dict(checked_at=time.time()-301),dict(checked_at=time.time()+30),
                           dict(fl_verified=1),dict(output="unexpected"),dict(fl_session="unexpected")]:
                link.write(path, dict(data, **change))
                self.assertIsNone(link.audio_status(box))
            path.write_text("{")
            self.assertIsNone(link.audio_status(box))

    @patch("audio_windows.probe",return_value=("unmuted","unobserved"))
    @patch("desktop_win.Windows")
    def test_only_verified(self, windows, probe):
        windows.return_value.pids.return_value = [42, 43, 44]
        windows.return_value.classify.side_effect = ["verified", "other_window", PermissionError()]
        self.assertTrue(win.diagnose()["fl_verified"])
        probe.assert_called_once_with({42})

    def test_session_classification(self):
        def run(verified, muted=0, volume=.7, signal=.2):
            values = {3:1, 14:22, 6:muted, 4:volume}
            def read(obj, slot, kind):
                return signal if obj == win.METER and slot == 3 else values[slot]
            with patch.object(win,"guid",side_effect=lambda x:x), patch.object(
                    win,"interface",side_effect=lambda *args:args[-1]), patch.object(
                    win,"get",side_effect=read), patch("audio_windows.time.sleep"):
                return win.inspect_sessions(None, None, verified)
        self.assertEqual(run({23}), "unobserved")
        self.assertEqual(run({22}), "signal")
        self.assertEqual(run({22}, muted=1), "muted_or_zero")
        self.assertEqual(run({22}, volume=0), "muted_or_zero")
        self.assertEqual(run({22}, signal=0), "no_signal_observed")

    @unittest.skipUnless(sys.platform == "win32", "Windows Core Audio required")
    def test_native_default_endpoint(self):
        # A headless runner can legitimately lack any render device.
        output, session = win.probe(set())
        self.assertIn(output, {"unavailable","muted_or_zero","unmuted"})
        self.assertEqual(session,"unobserved")
