import asyncio
import io
import json
import os
import unittest
from unittest.mock import patch

from agent import Plan, connect, demo, generate, main

class Tests(unittest.TestCase):
    def test_chords(self):
        tempo, notes = demo().calls()
        self.assertEqual(tempo, ("fl_set_tempo", {"bpm": 95}))
        self.assertEqual(notes[1]["mode"], "append")
        self.assertEqual(len(notes[1]["notes"]), 18)

    def test_reject(self):
        for obj in [{}, {"bpm": True}, {"bpm": 999}, {"transport": "record"},
                    {"mode": "replace"}, {"notes": [dict(pitch=128, time_bars=0,
                     length_bars=1, velocity=1)]}]:
            with self.assertRaises(ValueError):
                Plan.model_validate(obj).calls()

    @patch.dict("os.environ", OPENAI_API_KEY="test", ANTHROPIC_API_KEY="test")
    @patch("urllib.request.urlopen")
    def test_providers(self, urlopen):
        for provider, data in [
            ("openai", {"choices": [{"message": {"content": '{"bpm":95}'}}]}),
            ("anthropic", {"content": [{"type":"text","text":'{"bpm":95}'}]})]:
            urlopen.return_value = io.BytesIO(json.dumps(data).encode())
            self.assertEqual(generate(provider, "test", "95로 설정").bpm, 95)

    @patch("agent.connect")
    @patch("builtins.input", return_value="no")
    @patch("sys.stdout", new_callable=io.StringIO)
    def test_preview_and_cancel(self, output, ask, bridge):
        for extra in [[], ["--apply"]]:
            with patch("sys.argv", ["agent.py", "--demo"] + extra):
                main()
        ask.assert_called_once()
        bridge.assert_not_called()

    @patch("agent.log_event")
    def test_stdio(self, log):
        import sys
        from pathlib import Path
        from mcp import StdioServerParameters
        from unittest.mock import patch
        with patch("mcp.StdioServerParameters", return_value=StdioServerParameters(
                command=sys.executable, args=[str(Path(__file__).with_name("mock_bridge.py"))],
                env={"PYTHONPATH": os.environ.get("PYTHONPATH", "")})):
            asyncio.run(connect("mock", demo().calls()))
            with self.assertRaises(ExceptionGroup):
                asyncio.run(connect("mock", [("unknown", {})]))

class Extensions(unittest.TestCase):
    def test_mix(self):
        plan = Plan.model_validate({"mix": [
            {"target": "channel", "index": 0, "mute": False},
            {"target": "mixer", "index": 2, "pan": 0, "volume": 0.6}]})
        self.assertEqual(plan.calls(), [
            ("fl_set_channel_mute", {"channel": 0, "state": False}),
            ("fl_set_mixer_volume", {"track": 2, "value": 0.6}),
            ("fl_set_mixer_pan", {"track": 2, "value": 0})])

    def test_master_and_invalid_grid(self):
        grid = {"channel": 0, "pattern": "x..." * 4}
        for obj in [{"mix": [{"target":"mixer","index":0,"mute":True}]},
                    {"drums":[grid, grid]}, {"drums":[dict(grid, pattern="x")]}]:
            with self.assertRaises(ValueError):
                Plan.model_validate(obj).calls()

    def test_composition(self):
        from agent import compose
        for root in range(36, 61):
            for part in ("melody", "chords"):
                plan = compose(root, part)
                self.assertEqual(len(plan.notes), 16)
                for note in plan.notes:
                    self.assertIn((note.pitch-root)%12, [0,2,3,5,7,8,10])
                    self.assertLessEqual(note.time_bars+note.length_bars, 4)

    @patch("sys.stdout", new_callable=io.StringIO)
    @patch("agent.connect")
    def test_drum_preview(self, bridge, out):
        with patch("sys.argv", ["agent.py","--drums","1","2","3"]):
            main()
        self.assertEqual(out.getvalue().count("fl_set_step_grid"), 3)
        self.assertIn("WARNING", out.getvalue())
        bridge.assert_not_called()

    @patch("agent.log_event")
    def test_not_ready_and_failure(self, log):
        from agent import execute
        from unittest.mock import AsyncMock, Mock
        def response(data):
            return Mock(isError=False, structuredContent=data)
        for replies in [[response({"status":"OFFLINE"})],
                        [response({"status":"READY"}), response({"ok":False})]]:
            session = Mock(call_tool=AsyncMock(side_effect=replies))
            with self.assertRaises(RuntimeError):
                asyncio.run(execute(session, demo().calls()))
            self.assertEqual(session.call_tool.await_count, len(replies))

    def test_local_history(self):
        import tempfile
        from pathlib import Path
        from agent import log_event
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "history.jsonl"
            with patch("agent.HISTORY", path):
                log_event("fl_set_tempo", "requested")
                self.assertEqual(json.loads(path.read_text())["tool"], "fl_set_tempo")
