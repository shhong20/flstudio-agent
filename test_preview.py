import io
import unittest
from unittest.mock import patch
import numpy as np
from agent import streamed
from song import Song, render
from preview import synth, RATE
from studio import arrange

class PreviewTests(unittest.TestCase):
    def test_preview(self):
        data = synth(render(Song(bars=1, bpm=120)))
        self.assertEqual(data.dtype, np.dtype("<f4"))
        self.assertTrue(2*RATE <= len(data) < 3*RATE)
        self.assertTrue(0.1 < np.max(np.abs(data)) < 0.4)
        self.assertTrue(np.isfinite(data).all())

    def test_streams(self):
        for provider, line in [
            ("openai", 'data: {"choices":[{"delta":{"content":"a"}}]}'),
            ("anthropic", 'data: {"delta":{"text":"a"}}'),
            ("ollama", '{"message":{"content":"a"}}')]:
            seen = []
            response = io.BytesIO(((line+"\n")*2).encode())
            self.assertEqual(streamed(response, provider, seen.append), "aa")
            self.assertEqual(seen, ["a","aa"])

    @patch("studio.revise", side_effect=[ValueError("bad"), Song()])
    def test_correction(self, revise):
        song = arrange(Song(), "test", "openai", "model", lambda x: None, 122)
        self.assertEqual(song.bpm, 122)
        self.assertEqual(revise.call_count, 2)

    @patch("studio.revise", side_effect=TimeoutError())
    def test_no_retry_on_timeout(self, revise):
        with self.assertRaises(TimeoutError):
            arrange(Song(), "test", "openai", "model", lambda x: None)
        self.assertEqual(revise.call_count, 1)
