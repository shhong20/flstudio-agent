import json
import tempfile
import asyncio
import unittest
from pathlib import Path
from unittest.mock import patch, AsyncMock

from mido import MidiFile
from song import Song, render, revise
from studio import apply_part, plan_part, process

class StudioTests(unittest.TestCase):
    def test_chat_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp) / "inbox"
            inbox.mkdir()
            for i, prompt in enumerate(["16마디 전체 편곡", "5마디부터 8마디까지 베이스만 빼줘",
                                        "7~8마디 베이스 추가"]):
                req = inbox / (str(i)*32 + ".request")
                req.write_text(json.dumps(dict(session="a"*32, provider="offline", prompt=prompt)))
                process(req, {})
                self.assertIn("16 bars", req.with_suffix(".reply").read_text())
                midi = MidiFile(req.with_suffix(".mid"))
                self.assertEqual([m.text for m in midi.tracks[0] if m.type=="marker"],
                                 ["Intro", "Verse", "Chorus", "Bridge", "Chorus"])
                bars = {int(n.time_bars)+1 for n in plan_part(midi, "bass").notes}
                self.assertEqual(bars & {5,6,7,8}, [{5,6,7,8},set(),{7,8}][i])
                self.assertIn(9, bars)

    def test_reject_range(self):
        for prompt in ("7~3마디 드럼 빼줘","2~9마디 드럼 빼줘"):
            with self.assertRaises(ValueError):
                revise(Song(), prompt)

    @patch("studio.connect", new_callable=AsyncMock)
    @patch("builtins.input", return_value="APPLY")
    def test_change_aborts(self, answer, bridge):
        bridge.side_effect = [{"fl_get_channel_state":x} for x in [1,2]]
        with self.assertRaises(RuntimeError):
            asyncio.run(apply_part("bridge", render(Song()), "bass"))
        self.assertEqual(bridge.await_count, 2)

    @patch("studio.connect", new_callable=AsyncMock)
    @patch("builtins.input", return_value="APPLY")
    def test_append(self, answer, bridge):
        bridge.return_value = {"fl_get_channel_state": {"channels": []}, "fl_get_project_state": {"bpm": 95}}
        asyncio.run(apply_part("bridge", render(Song()), "melody"))
        self.assertEqual(bridge.await_args.args[1][0][1]["mode"], "append")

    @patch("studio.connect", new_callable=AsyncMock)
    @patch("builtins.input", return_value="cancel")
    def test_cancel(self, answer, bridge):
        asyncio.run(apply_part("bridge", render(Song()), "bass"))
        self.assertEqual(bridge.await_count, 1)

    def test_disabled_cloud(self):
        with tempfile.TemporaryDirectory() as tmp:
            req = Path(tmp) / ("a"*32 + ".request")
            req.write_text(json.dumps(dict(session="b"*32,provider="openai",prompt="test")))
            process(req,{})
            self.assertIn("disabled",req.with_suffix(".reply").read_text())
            self.assertFalse(req.with_suffix(".mid").exists())
