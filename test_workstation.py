import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, AsyncMock

import numpy as np
import soundfile as sf

from workstation import parse_mix, mixing, measure, master
from studio import process

class Audio(unittest.TestCase):
    def test_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            inbox=Path(tmp)/"inbox"
            inbox.mkdir()
            file=inbox/("a"*32+".request")
            rate=44100
            x=np.arange(5*rate)/rate
            signal=np.column_stack([.5*np.sin(2*np.pi*440*x),-.5*np.sin(2*np.pi*440*x)])
            signal.astype("<f4").tofile(file.with_suffix(".raw"))
            ref=inbox/"ref.wav"
            sf.write(ref,.12*np.sin(2*np.pi*100*x),rate)
            file.write_text(json.dumps(dict(session="f"*32,mode="capture",rate=rate,
                            reference=str(ref),review=True,provider="ollama",model="stub")))
            with patch("workstation.ask",return_value='{"review":"OK"}') as ai:
                process(file,{},True)
                sent=json.loads(ai.call_args.args[2])
                self.assertEqual(set(sent),{"input","reference","output"})
            reply=json.loads(file.with_suffix(".reply").read_bytes())
            self.assertGreater(reply["before"]["mid"],99)
            self.assertGreater(reply["reference"]["low"],99)
            self.assertFalse(file.with_suffix(".raw").exists())
            out,hz=sf.read(file.with_suffix(".wav"))
            self.assertEqual(hz,rate)
            self.assertEqual(out.shape,signal.shape)
            self.assertLessEqual(abs(out).max(),.881)

    def test_invalid_signal(self):
        for data in [np.zeros((999,2)),np.full((999,2),np.nan)]:
            with self.assertRaises(ValueError):
                measure(data,44100)
        self.assertLessEqual(abs(master(np.array([[12.,-2.],[-8.,.1]]))).max(),.881)

    def test_mix_match(self):
        channel = dict(name="피아노",target_name="keys",target_mixer_track=3)
        self.assertEqual(parse_mix("피아노 리버브 줄여줘",[channel])[:2],(3,"less_reverb"))
        self.assertEqual(parse_mix("트랙 2 슬롯 1 선명하게",[]),(2,"add_presence",.3,1))
        for request in ["트랙 0 선명", "트랙 1 트랙 2 선명", "트랙 1 압축하지 마"]:
            with self.assertRaises(ValueError):
                parse_mix(request,[])

class Approval(unittest.IsolatedAsyncioTestCase):
    @patch("workstation.connect",new_callable=AsyncMock)
    @patch("workstation.inspect",new_callable=AsyncMock)
    async def test_stale_and_replay(self,inspect,connect):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            inspect.side_effect=[("a",None,None,None,"label"),("b",None,None,None,"label")]
            token="a"*32
            await mixing(dict(mode="mix",prompt="request"),folder,token)
            req=dict(mode="apply",ticket=token)
            with self.assertRaises(ValueError):
                await mixing(req,folder,"b"*32)
            with self.assertRaises(FileNotFoundError):
                await mixing(req,folder,"c"*32)
            connect.assert_not_called()

    @patch("workstation.connect",new_callable=AsyncMock)
    async def test_confirm(self,connect):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            slots={"fl_plugin_list":{"slots":[{"name":"Fruity Reeverb 2","slot":1}]}}
            route={"fl_get_channel_routing":{"channels":[]}}
            def params(v):
                return {"fl_plugin_get_params":{"params":[dict(i=0,name="Wet",v=v)]}}
            connect.side_effect=[route,slots,params(.5)]*2+[{},params(.3)]
            ticket="a"*32
            await mixing(dict(mode="mix",prompt="트랙 2 리버브 줄여줘"),folder,ticket)
            self.assertEqual(connect.await_count,3)
            answer=await mixing(dict(mode="apply",ticket=ticket),folder,"b"*32)
            self.assertIn("Wet",answer["message"])
            self.assertEqual(connect.await_args_list[6].args[1][0][0],"fl_apply_reverb_intent")
