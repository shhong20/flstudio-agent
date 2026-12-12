import unittest
from unittest.mock import Mock, AsyncMock, patch
import numpy as np
from agent import Plan, execute
from preview import stems, piano_roll, analysis, RATE
from song import Song, render, STYLES
from studio import smooth_melody

class Engine(unittest.TestCase):
    def test_stems(self):
        data = stems(render(Song(bars=2)))
        self.assertEqual(data.shape[1],4)
        self.assertTrue((abs(data).max(axis=0)>0).all())
        self.assertLessEqual(abs(data).sum(axis=1).max(), .321)
        self.assertFalse(stems(render(Song(bars=2,bass=False)))[:,1].any())

    def test_fft(self):
        for freq, key in [(80,"low"),(440,"mid"),(5000,"high")]:
            result = analysis(.5*np.sin(2*np.pi*freq*np.arange(RATE)/RATE))
            self.assertGreater(result[key],99)
            self.assertAlmostEqual(result["peak"],-6,places=1)
            self.assertAlmostEqual(result["rms"],-9,places=1)

    def test_roll(self):
        midi = render(Song())
        notes = piano_roll(midi)
        self.assertEqual(len(notes),sum(m.type=="note_on" for m in midi))
        self.assertEqual({n[0] for n in notes},{0,1,2,3})
        self.assertTrue(all(0<=t<t+d<=8 for _,t,d,_ in notes))

    def test_smooth(self):
        for style in STYLES:
            song = Song(style=style)
            best = smooth_melody(song, lambda _: None)
            def cost(s):
                x = [n[3] for n in piano_roll(render(s)) if n[0]==2]
                return sum(abs(a-b)+3*max(0,abs(a-b)-7) for a,b in zip(x,x[1:]))
            self.assertEqual(cost(best),min(cost(Song(style=style,variation=i)) for i in range(4)))

    def test_effect(self):
        fx = dict(track=1,slot=0,param=2,value=.5)
        self.assertEqual(Plan(effect=fx).calls(),[("fl_plugin_set_param",fx)])
        for invalid in [dict(track=0),dict(slot=10),dict(value=1.1),dict(param=-1)]:
            with self.assertRaises(ValueError):
                Plan(effect=fx|invalid)

class FxTest(unittest.IsolatedAsyncioTestCase):
    @patch("agent.log_event")
    async def test_failed_verification(self, log):
        def answer(d):
            return Mock(isError=False,structuredContent=d)
        session=Mock(call_tool=AsyncMock(side_effect=[answer({"status":"READY"}),
                                                       answer({"verified":False})]))
        with self.assertRaises(RuntimeError):
            await execute(session,[("fl_plugin_set_param",{}),("fl_play",{})])
        self.assertEqual(session.call_tool.await_count,2)
