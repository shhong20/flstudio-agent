import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, AsyncMock

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from fl_chat import Bearer, create_server, once


class ChatTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bridge = self.root / "dummy"
        self.server = create_server(self.root, bridge=self.bridge)

    async def call(self, tool, **args):
        return await once(self.server, tool, json.dumps(args))

    async def test_draft(self):
        a = await self.call("fl_compose", changes=dict(bpm=95, arranged=True))
        b = await self.call("fl_compose", base=a["revision"], changes=dict(
            regions=[dict(part="bass", start=3, end=4, enabled=False)]))
        self.assertEqual((a["notes"], b["notes"], b["bpm"]), (180,174,95))
        self.assertNotEqual(Path(a["midi"]).read_bytes(), Path(b["midi"]).read_bytes())
        self.assertFalse(a["live_change"])
        out = await self.call("fl_export", revision=b["revision"])
        self.assertEqual(Path(out["preview"]).read_bytes()[:4], b"RIFF")
        self.assertAlmostEqual(out["seconds"], 20.51, places=2)
        self.assertFalse(out["truncated"])

    async def test_custom_melody(self):
        base = (await self.call("fl_compose", changes={"style":"edm"}))["revision"]
        note = dict(start=0.5,length=0.25,pitch=66,velocity=90)
        new = await self.call("fl_edit_notes", base=base, part="melody", first=1,last=1,notes=[note])
        self.assertEqual(new["bpm"],128)
        for part in ("bass","melody"):
            args = dict(part=part, first=1,last=1)
            old = await self.call("fl_read_notes",revision=base,**args)
            current = await self.call("fl_read_notes",revision=new["revision"],**args)
            self.assertEqual(current, {"notes":[note],"bars":8} if part=="melody" else old)
        with self.assertRaisesRegex(Exception,"hand-edited"):
            await self.call("fl_compose",base=new["revision"],changes={"bpm":115})

    async def test_invalid(self):
        for name, args in [
            ("fl_export",dict(revision="../agent.py")), ("fl_compose",dict(changes={"bars":99})),
            ("fl_compose",dict(changes={"command":"stop"})), ("fl_apply",dict(ticket="f"*32)),
            ("fl_get_project",{}), ("fl_preview",dict(plan={"bpm":95})), ("exec",{})]:
            with self.subTest(name=name), self.assertRaises(Exception):
                await self.call(name, **args)
        self.assertFalse((await self.call("fl_status"))["fl_ready"])

    def enable(self):
        self.bridge.touch()
        self.server = create_server(self.root, live=True, bridge=self.bridge)
        return {"fl_get_project_state":{"bpm":100}, "fl_get_channel_state":{"channels":[]},
                "fl_get_mixer_state":{}}

    @patch("fl_chat.connect", new_callable=AsyncMock)
    async def test_apply_once(self, bridge):
        state = self.enable()
        bridge.side_effect=[state,state,{"fl_set_tempo":{"ok":True}}]
        p = await self.call("fl_preview",plan={"bpm":95})
        self.assertFalse(p["live_change"])
        self.assertEqual(bridge.await_count,1)
        results=await asyncio.gather(*(self.call("fl_apply",ticket=p["ticket"]) for _ in range(2)),
                                     return_exceptions=True)
        self.assertEqual(sum(isinstance(x,dict) for x in results),1)
        self.assertEqual(bridge.await_count,3)
        self.assertEqual(bridge.await_args.args[1],[["fl_set_tempo",{"bpm":95}]])

    @patch("fl_chat.connect", new_callable=AsyncMock)
    async def test_state_changed(self, bridge):
        state = self.enable()
        bridge.side_effect=[state,dict(state,fl_get_channel_state={"selected":2})]
        doc=await self.call("fl_compose",changes={"bars":4})
        p=await self.call("fl_write_notes",revision=doc["revision"],part="piano")
        with self.assertRaisesRegex(Exception,"state changed"):
            await self.call("fl_apply",ticket=p["ticket"])
        self.assertEqual(bridge.await_count,2)

    @patch("fl_chat.connect", new_callable=AsyncMock)
    async def test_expire(self, bridge):
        bridge.return_value=self.enable()
        with patch("fl_chat.time.time",return_value=100):
            p=await self.call("fl_preview",plan={"transport":"play"})
        with self.assertRaisesRegex(Exception,"expired"):
            await self.call("fl_apply",ticket=p["ticket"])
        self.assertEqual(bridge.await_count,1)
        for plan in [{"bpm":95,"transport":"play"},{"mix":[{"target":"mixer","index":0,"pan":0.2}]}]:
            with self.assertRaises(Exception):
                await self.call("fl_preview",plan=plan)

    @patch("fl_chat.connect", new_callable=AsyncMock)
    async def test_undo_preview(self, bridge):
        bridge.return_value=self.enable()
        p=await self.call("fl_preview",plan="undo")
        self.assertIn("another client",p["action"])
        self.assertTrue(all(k.startswith("fl_get") for k,_ in bridge.await_args.args[1]))

    async def test_http(self):
        app = self.server.streamable_http_app()
        with self.assertRaises(ValueError):
            Bearer(app,"")
        token="x"*40
        transport=httpx.ASGITransport(app=Bearer(app,token))
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=transport,base_url="http://127.0.0.1:8765") as c:
                headers={"Accept":"application/json, text/event-stream"}
                payload=dict(id=1,jsonrpc="2.0",method="tools/list")
                for value in ["", "Bearer wrong","Bearer "+token]:
                    headers["Authorization"]=value
                    r=await c.post("/mcp",headers=headers,json=payload)
                    self.assertEqual(r.status_code,200 if value.endswith(token) else 401)
                self.assertEqual(len(r.json()["result"]["tools"]),16)

    async def test_stdio(self):
        import shutil
        for name in ["fl_chat","windows_keys","instrument","piano_script","desktop_link","studio","agent","install","score","song","preview"]:
            shutil.copy(Path(__file__).with_name(name+".py"),self.root)
        args=StdioServerParameters(command=sys.executable,args=[str(self.root/"fl_chat.py")],
                                    env={"PYTHONPATH":os.environ.get("PYTHONPATH","")})
        async with stdio_client(args) as streams:
            async with ClientSession(*streams) as client:
                await client.initialize()
                tools=(await client.list_tools()).tools
                self.assertEqual(len(tools),16)
                self.assertTrue(next(t for t in tools if t.name=="fl_apply").annotations.destructiveHint)
                result=await client.call_tool("fl_compose",{"changes":{"bars":4,"bpm":92}})
                self.assertFalse(result.isError)
                self.assertEqual(result.structuredContent["bpm"],92)
