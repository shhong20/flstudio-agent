import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import windows_keys as wk
from fl_chat import create_server, once


class WindowsKeys(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.server = create_server(self.root)
        draft = await once(self.server, "fl_compose",
                           '{"changes":{"bars":4,"bpm":95,"bass":false,"drums":false,"melody":false}}')
        self.args = json.dumps(dict(revision=draft["revision"], play=True))
        stage = await once(self.server, "fl_stage_windows_keys", self.args)
        self.assertEqual(stage["count"], 32)
        self.assertFalse(stage["live_change"])
        self.item = wk.pending(self.root)
        self.preview = dict(action=dict(channel=0, pattern=2, count=32, play=True), ticket="a"*32)

    async def test_duplicate_and_changed_score(self):
        with self.assertRaisesRegex(Exception,"already staged"):
            await once(self.server, "fl_stage_windows_keys", self.args)
        (self.root / self.item["revision"] / "song.studio").write_text("{}")
        with self.assertRaisesRegex(ValueError,"changed"):
            wk.pending(self.root)

    async def test_no_implicit_confirmation(self):
        call = AsyncMock(return_value=self.preview)
        await wk.perform(self.root, self.item, call, lambda _: "")
        self.assertEqual(call.await_count, 1)
        self.assertEqual(wk.status(self.root)["state"],"CANCELLED")
        self.assertFalse((self.root / wk.PENDING).exists())

    @patch("windows_keys.asyncio.sleep",new_callable=AsyncMock)
    async def test_confirm_once(self, sleep):
        call = AsyncMock(side_effect=[self.preview, {"result":dict(selected=True, notes_triggered=True,
                                                 playback_started=True, master_peak_db=-9, unrelated="x")}])
        await wk.perform(self.root, self.item, call, lambda _: "YES")
        self.assertEqual(call.await_args_list[0].args[1]["name"],"FL Keys")
        self.assertEqual(call.await_args.args, ("fl_apply",{"ticket":"a"*32}))
        report = (await once(self.server,"fl_desktop_status","{}"))["windows_keys"]
        self.assertEqual(report["master_peak_db"], -9)
        self.assertFalse(report["notes_verified"])
        self.assertNotIn("unrelated",report)
        with self.assertRaises(FileNotFoundError):
            wk.claim(self.root,self.item)

    def test_legacy_console(self):
        data = io.BytesIO()
        with io.TextIOWrapper(data, encoding="cp1252", write_through=True) as out:
            with patch("sys.stdout", out):
                wk.console("FL Keys", "피아노", 32)
            self.assertIn(b"FL Keys", data.getvalue())
            self.assertIn(b"32", data.getvalue())

    def test_reject_path_escape(self):
        with self.assertRaisesRegex(ValueError, "Redirected"):
            wk.install_files(self.root, self.root / ".." / "outside", b"controller",
                             self.root / "seed", b"seed", self.root / "receipt")

    async def test_install_exclusive(self):
        control = self.root / "Hardware/FLStudioMCP/device_FLStudioMCP.py"
        script = self.root / "Piano roll scripts/MCP_Apply.pyscript"
        args = (self.root, control, b"ctrl", script, b"seed",self.root/"receipt")
        self.assertTrue(wk.install_files(*args))
        self.assertFalse(wk.install_files(*args))
        script.write_bytes(b"existing")
        with self.assertRaisesRegex(ValueError, "Existing MCP"):
            wk.install_files(*args)
        self.assertEqual(script.read_bytes(), b"existing")
        control.write_bytes(b"custom")
        with self.assertRaisesRegex(ValueError,"Existing controller"):
            wk.install_files(*args)
        self.assertEqual(control.read_bytes(), b"custom")

    @patch("windows_keys.midi_ports", return_value={"rx":True, "tx":False})
    @patch("windows_keys.subprocess.run")
    def test_diagnostic_result(self, run, ports):
        run.return_value = wk.subprocess.CompletedProcess([], 1,
            b'{"status":"PORTS_MISSING","next":"private device name"}', b"")
        self.assertFalse(wk.connection_check(self.root, self.item, "bridge"))
        result = wk.status(self.root)
        self.assertTrue(result["rx"])
        self.assertFalse(result["tx"])
        self.assertEqual(result["state"], "PORTS_MISSING")
        self.assertNotIn("private", (self.root / wk.REPORT).read_text())
        self.assertEqual(run.call_args.kwargs["env"]["PYTHONUTF8"], "0")
        run.return_value = wk.subprocess.CompletedProcess([], 0, b'{"status":"READY"}', b"")
        self.assertTrue(wk.connection_check(self.root, self.item, "bridge"))

    @patch("windows_keys.subprocess.run")
    def test_diagnostic_errors(self, run):
        for code, stdout, stderr, expected in [
                (1,b"",b"UnicodeDecodeError", "DOCTOR_ENCODING_ERROR"),
                (1,b"",b"fail", "DOCTOR_EMPTY"),
                (1,b'{"status":"READY"}',b"", "DOCTOR_INVALID"),
                (0,b"READY",b"", "DOCTOR_INVALID"),
                (1,b'{"status":"NO_HEARTBEAT"}',b"", "NO_HEARTBEAT")]:
            run.return_value = wk.subprocess.CompletedProcess([], code, stdout, stderr)
            self.assertEqual(wk.diagnose("bridge")[0], expected)
        run.side_effect = wk.subprocess.TimeoutExpired("doctor", 40)
        self.assertEqual(wk.diagnose("bridge")[0], "DOCTOR_TIMEOUT")

    def test_error_phase(self):
        error = ValueError("Need one exact rack match. secret")
        self.assertEqual(wk.failure_code("PREVIEW", error), "FL_KEYS_NOT_UNIQUE")
        self.assertEqual(wk.failure_code("APPLY", error), "APPLY_FAILED")
