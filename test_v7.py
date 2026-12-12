import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from conductor import conduct
from song import Song
from studio import process
from mix import plan

def response(provider, i, name, arguments):
    call = {"id":str(i)}
    if provider=="openai":
        call.update(type="function",function=dict(name=name,arguments=json.dumps(arguments)))
        data = {"choices":[{"message":{"tool_calls":[call]}}]}
    else:
        call.update(type="tool_use",name=name,input=arguments)
        data = {"content":[call]}
    return io.BytesIO(json.dumps(data).encode())

class V7(unittest.TestCase):
    @patch.dict("os.environ", OPENAI_API_KEY="stub", ANTHROPIC_API_KEY="stub")
    def test_loop(self):
        for provider in ("openai","anthropic"):
            steps = [("audition",{"bpm":90}),("audition",{"bpm":94}),("select",{"id":2})]
            replies = [response(provider,i,*action) for i,action in enumerate(steps)]
            with patch("urllib.request.urlopen",side_effect=replies) as http:
                song,trace = conduct(Song(),"edit",provider,"test",print)
                self.assertEqual(song.bpm,94)
                self.assertEqual(trace[-1]["selected"],2)
                self.assertEqual(http.call_count,3)
                body = json.loads(http.call_args_list[1].args[0].data)
                self.assertIn("rms",json.dumps(body["messages"][-1]))
                self.assertIn("tool_result" if provider=="anthropic" else "tool_call_id",
                              json.dumps(body["messages"][-1]))

    @patch("conductor.request_tool",return_value=("1","fl_play",{}))
    def test_block_write(self, tool):
        with self.assertRaises(ValueError):
            conduct(Song(),"test","openai","test",print)

    @patch("conductor.request_tool",side_effect=[
        ("1","audition",{"bpm":110}),("2","select",{"id":1})])
    def test_project_tempo(self, tool):
        song,_ = conduct(Song(),"test","openai","test",print,{"bpm":101})
        self.assertEqual(song.bpm,101)

    def test_prefs(self):
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp)/"inbox"
            inbox.mkdir()
            for i in range(3):
                req = inbox / (str(i)*32+".request")
                req.write_text(json.dumps(dict(provider="offline", session=str(i)*32,
                               prompt="110 BPM" if i==0 else "4마디",remember=i==0,recall=i==1)))
                process(req,{})
                msg = json.loads(req.with_suffix(".reply").read_bytes())["message"]
                self.assertIn("110 BPM" if i<2 else "86 BPM",msg)

    def test_mix(self):
        for plugin,intent in [("Fruity Parametric EQ 2","remove_mud"),
                              ("Fruity Limiter","gentle_compression"),
                              ("Fruity Reeverb 2","more_space")]:
            slots = [{"name":plugin,"slot":2}]
            self.assertEqual(plan(slots,1,intent,.4)[1]["slot"],2)
            for invalid in [[],slots+slots]:
                with self.assertRaises(ValueError):
                    plan(invalid,1,intent,.4)
            with self.assertRaises(ValueError):
                plan(slots,0,intent,.4)

class MixerTests(unittest.IsolatedAsyncioTestCase):
    @patch("builtins.input",return_value="APPLY")
    async def test_slot_change(self,answer):
        from argparse import Namespace
        from unittest.mock import AsyncMock
        from mix import run
        args=Namespace(track=2,slot=None,bridge="stub",intent="add_air",intensity=.4,apply=True)
        state={"fl_get_project_state":{"bpm":90},"fl_plugin_list":{
            "slots":[{"name":"Fruity Parametric EQ 2","slot":1}]}}
        params={"fl_plugin_get_params":{"params":[]}}
        changed=state | params | {"fl_plugin_list":{"slots":[]}}
        with patch("mix.connect",new_callable=AsyncMock,side_effect=[state,params,changed]) as bridge:
            with self.assertRaises(RuntimeError):
                await run(args)
            self.assertEqual(bridge.await_count,3)
            self.assertTrue(all(not name.startswith("fl_apply") for call in bridge.await_args_list
                                for name,_ in call.args[1]))

    @patch("builtins.input",return_value="APPLY")
    async def test_readback(self,answer):
        from argparse import Namespace
        from unittest.mock import AsyncMock
        from mix import run
        args=Namespace(track=2,slot=None,bridge="stub",intent="more_space",intensity=.4,apply=True)
        state={"fl_get_project_state":{"bpm":90},"fl_plugin_list":{
            "slots":[{"name":"Fruity Reeverb 2","slot":1}]}}
        def params(v):
            return {"fl_plugin_get_params":{"params":[{"i":3,"name":"Size","v":v}]}}
        with patch("mix.connect",new_callable=AsyncMock,
                   side_effect=[state,params(.2),state|params(.2),{},params(.4)]) as bridge:
            await run(args)
            self.assertEqual(bridge.await_args_list[3].args[1][0][0],"fl_apply_reverb_intent")
            self.assertEqual(bridge.await_args_list[4].args[1][0][0],"fl_plugin_get_params")
