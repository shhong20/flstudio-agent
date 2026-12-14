import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mido import MidiFile
from song import Song, STYLES, render, revise, save, project_defaults

class CompositionTests(unittest.TestCase):
    def test_midi(self):
        for style in STYLES:
            for scale in ("major", "minor"):
                song = Song(style=style, scale=scale, key="B", bars=5)
                data = io.BytesIO()
                render(song).save(file=data)
                data.seek(0)
                midi = MidiFile(file=data)
                self.assertEqual(len(midi.tracks), 5)
                self.assertAlmostEqual(midi.length, 60 * 20 / song.bpm, places=4)
                for track in midi.tracks[1:]:
                    active = set()
                    for msg in track:
                        if msg.type == "note_on":
                            self.assertNotIn(msg.note, active)
                            active.add(msg.note)
                        elif msg.type == "note_off":
                            active.remove(msg.note)
                    self.assertFalse(active)
                    self.assertEqual(sum(m.time for m in track), 9600)

    def test_edit(self):
        first = revise(Song(), "새벽 R&B 95BPM F minor 8마디")
        second = revise(first, "베이스만 빼줘")
        self.assertEqual(second.bpm, 95)
        self.assertFalse(second.bass)
        before = {t.name:list(t) for t in render(first).tracks}
        with tempfile.TemporaryDirectory() as root:
            one = save(Path(root), first)
            two = save(Path(root), second)
            self.assertNotEqual(one, two)
            self.assertTrue((one/"song.mid").exists())
            after = MidiFile(two/"song.mid")
            self.assertEqual(len(after.tracks), 4)
            for track in after.tracks:
                self.assertEqual(before[track.name], list(track))

    def test_invalid(self):
        for text in ("0마디", "500bpm", "무관한 요청", "B# minor"):
            with self.assertRaises(ValueError):
                revise(Song(), text)

    @patch("urllib.request.urlopen")
    def test_ollama(self, call):
        call.return_value = io.BytesIO(b'{"message":{"content":"{\\"variation\\":2}"}}')
        self.assertEqual(revise(Song(), "change", "ollama", "test").variation, 2)
        self.assertEqual(call.call_args.args[0].full_url, "http://127.0.0.1:11434/api/chat")

    def test_bridge_project_fields(self):
        state = {"fl_get_project_state":{"tempo_bpm":95}, "fl_get_channel_state":{
            "channels":[{"i":0,"name":"FL Keys"}]}}
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(project_defaults(state), 95)
            self.assertIn("piano 0", out.getvalue())

    def test_project(self):
        state = {"fl_get_project_state":{"tempo":123}, "fl_get_channel_state":{
            "channels":[{"index":1,"name":"Grand Piano"}]}}
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(project_defaults(state), 123)
            self.assertIn("piano 1", out.getvalue())
