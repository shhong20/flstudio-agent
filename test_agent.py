import asyncio
import io
import json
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

    def test_stdio(self):
        import sys
        from mcp import StdioServerParameters
        from unittest.mock import patch
        with patch("mcp.StdioServerParameters", return_value=StdioServerParameters(
                command=sys.executable, args=["mock_bridge.py"])):
            asyncio.run(connect("mock", demo().calls()))
            with self.assertRaises(ExceptionGroup):
                asyncio.run(connect("mock", [("unknown", {})]))
