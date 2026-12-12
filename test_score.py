import io
import tempfile
import unittest
from pathlib import Path
import json
import numpy as np
from song import Song,render
from mastering import loudness, peak, finish, features
from score import build, portable
from studio import process

def midi_bytes(midi):
    out=io.BytesIO()
    midi.save(file=out)
    return out.getvalue()

class ScoreTests(unittest.TestCase):
    def test_exact(self):
        for style in ("edm","hiphop","rnb","ballad"):
            song=Song(style=style,arranged=True)
            midi=render(song)
            self.assertEqual(midi_bytes(midi),midi_bytes(build(song,portable(song,midi)["notes"])))

    def test_bounds(self):
        note=[0,0,.2,64,88]
        for rows in ([],[note,note],[[1,7.9,.2,45,90]],[[5,0,.1,42,70]],[[0,0,.1,130,90]]):
            with self.assertRaises(ValueError):
                build(Song(),rows)

    def test_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/"inbox"
            folder.mkdir()
            midis=[]
            for i,request in enumerate([dict(prompt="8마디",provider="offline"),
                         dict(mode="edit",base=1,notes=[[1,0,.25,40,80],[2,1,.25,75,90]]),
                         dict(mode="load",source=str(folder/("1"*32+".studio"))),
                         dict(restore=2)]):
                path=folder/(str(i)*32+".request")
                path.write_text(json.dumps(dict(request,session="f"*32)))
                process(path,{},True)
                midis.append(path.with_suffix(".mid").read_bytes())
            self.assertNotEqual(midis[0],midis[1])
            self.assertEqual(midis[1],midis[2])
            self.assertEqual(midis[1],midis[3])

class AudioTests(unittest.TestCase):
    def test_loudness(self):
        t=np.arange(96000)/48000
        signal=.1*np.sin(2*np.pi*1000*t)[:,None]
        self.assertAlmostEqual(loudness(signal,48000),-23,delta=.15)
        self.assertAlmostEqual(loudness(finish(signal,48000),48000),-14,delta=.15)
        self.assertLessEqual(peak(finish(signal,48000)), -1.19)

    def test_inter_sample(self):
        x=np.tile([.7,.7,-.7,-.7],12000)[:,None]
        self.assertGreater(peak(x),20*np.log10(.7)+2)
        burst=x.copy()
        burst[100:]*=.08
        self.assertLessEqual(peak(finish(burst,48000)), -1.19)

    def test_features(self):
        t=np.arange(48000*8)/48000
        x=sum(.1*np.sin(2*np.pi*f*t) for f in [261.63,329.63,392])[:,None]
        x[::24000]+=.5
        self.assertIn("120 BPM | C major | C",features(x,48000))
