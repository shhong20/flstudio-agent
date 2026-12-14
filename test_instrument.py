import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from mcp import StdioServerParameters
from fl_chat import create_server, once
from instrument import inspect_target, apply_target, SELECT, WRITE


def state():
    return {"fl_get_project_state": dict(project_token="test:1", project_loading=False,
                pattern_number=2, channel_count=2, playing=False, recording=False, tempo_bpm=95),
            "fl_get_channel_state": dict(total=2, channels=[
                dict(i=0, name="Sampler", mute=False, vol_norm=.7),
                dict(i=1, name="FL Keys", mute=False, vol_norm=.8)]),
            "fl_plugin_preset": dict(plugin_name="FL Keys", track=1, slot=-1),
            SELECT: dict(ok=True, selected=1, channel=1, name="FL Keys", piano_roll_retargeted=True),
            WRITE: dict(ok=True, count=1, mode="append", triggered=True, focused=True,
                        piano_roll_ensured={"ok":True}),
            "fl_play": {"playing":True}, "fl_get_play_state":{"playing":True, "recording":False},
            "fl_get_track_level": {"track":0, "peak_db":-12}}


class InstrumentTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.data = state()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.server = create_server(self.root, live=True, bridge=Path(sys.executable))
        self.calls = []

    async def dispatch(self, calls):
        self.calls.extend(calls)
        return {name:json.loads(json.dumps(self.data[name])) for name, args in calls}

    async def apply(self):
        target = await inspect_target(self.dispatch, "FL Keys")
        return await apply_target(self.dispatch, target, [dict(pitch=64, velocity=.7, time_bars=0.,
                                  length_bars=.5)], True, time.time()+120)

    async def test_disambiguation(self):
        rack = self.data["fl_get_channel_state"]["channels"]
        rack[0]["name"] = "FL KEYS"
        with self.assertRaisesRegex(ValueError, "exact"):
            await inspect_target(self.dispatch, "fl keys")
        rack[1]["name"] = "My Piano"
        target = await inspect_target(self.dispatch, "FL Keys", 1)
        self.assertEqual(target["label"], "My Piano")
        self.assertEqual(self.calls[-1], ("fl_plugin_preset", {"track":1, "slot":-1, "op":"info"}))
        self.data["fl_plugin_preset"]["plugin_name"] = "Sampler"
        with self.assertRaisesRegex(ValueError, "mismatch"):
            await inspect_target(self.dispatch, "FL Keys", 1)

    async def test_reject_unsafe_state(self):
        for key, value in [("playing",True),("recording",True),("project_loading",True),
                           ("pattern_number",-1),("project_token",None),("channel_count",3)]:
            self.data = state()
            self.data["fl_get_project_state"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                await inspect_target(self.dispatch, "FL Keys")
        self.assertNotIn(SELECT, dict(self.calls))

    async def test_interlock(self):
        for method, field, value, blocked in [
                (SELECT, "piano_roll_retargeted", False, WRITE),
                (SELECT, "selected", 0, WRITE), (SELECT, "name", "Sampler", WRITE),
                (WRITE, "triggered", False, "fl_play"), (WRITE, "focused", False, "fl_play"),
                (WRITE, "count", 2, "fl_play"), (WRITE, "piano_roll_ensured", {}, "fl_play"),
                ("fl_get_play_state", "playing", False, "fl_get_track_level")]:
            self.data, self.calls = state(), []
            self.data[method][field] = value
            with self.subTest(field=field):
                report = await self.apply()
                self.assertIn("stopped_at", report)
                self.assertNotIn(blocked, dict(self.calls))
                self.assertFalse(report["playback_started"])

    async def test_channel_switch_between_steps(self):
        async def changed(calls):
            response = await self.dispatch(calls)
            if SELECT in response:
                self.data["fl_get_project_state"]["pattern_number"] += 1
            return response
        target = await inspect_target(self.dispatch, "FL Keys")
        result = await apply_target(changed, target, [1], False, time.time()+120)
        self.assertEqual(result["stopped_at"], "before_notes")
        self.assertNotIn(WRITE, dict(self.calls))
        with self.assertRaisesRegex(ValueError, "state changed"):
            await apply_target(self.dispatch, target, [], False, time.time()+120)

    async def test_select_only(self):
        target = await inspect_target(self.dispatch, "  fl keys ")
        self.data[SELECT]["piano_roll_retargeted"] = False
        report = await apply_target(self.dispatch, target, [], False, time.time()+120)
        self.assertTrue(report["selected"])
        self.assertNotIn(WRITE, dict(self.calls))
        self.assertNotIn("fl_play", dict(self.calls))

    async def test_live_gate_and_mute(self):
        disabled = create_server(self.root, bridge=Path(sys.executable))
        with self.assertRaisesRegex(Exception, "disabled"):
            await once(disabled, "fl_select_instrument", '{"name":"FL Keys"}')
        song = await once(self.server, "fl_compose", '{"changes":{"bars":4}}')
        self.data["fl_get_channel_state"]["channels"][1]["mute"] = True
        async def connect(_, calls):
            return await self.dispatch(calls)
        with patch("fl_chat.connect", connect), self.assertRaisesRegex(Exception, "mute"):
            await once(self.server, "fl_select_instrument",
                       json.dumps(dict(name="FL Keys",revision=song["revision"])))
        self.assertNotIn(SELECT, dict(self.calls))

    @patch("agent.log_event")
    async def test_mcp_stdio_full_workflow(self, log):
        # Real child process and FastMCP serialization on both sides.
        params = StdioServerParameters(command=sys.executable, args=[__file__, "--fake-fl"],
                                      env={"PYTHONPATH":os.environ.get("PYTHONPATH","")})
        song = await once(self.server, "fl_compose", '{"changes":{"bars":4,"bpm":95}}')
        args = dict(name="FL Keys",revision=song["revision"],play=True)
        with patch("mcp.StdioServerParameters", return_value=params):
            preview = await once(self.server, "fl_select_instrument", json.dumps(args))
            log.assert_not_called()
            self.assertEqual(preview["action"]["channel"], 1)
            self.assertGreater(preview["action"]["count"], 0)
            ticket = json.dumps({"ticket":preview["ticket"]})
            result = (await once(self.server, "fl_apply", ticket))["result"]
            self.assertTrue(result["playback_started"])
            self.assertTrue(result["notes_triggered"])
            self.assertFalse(result["notes_verified"])
            self.assertEqual(result["master_peak_db"], -12)
            self.assertEqual([a.args[0] for a in log.call_args_list if a.args[1]=="requested"],
                             [SELECT, WRITE, "fl_play"])
            with self.assertRaisesRegex(Exception, "consumed"):
                await once(self.server, "fl_apply", ticket)


def fake_server():
    from mcp.server.fastmcp import FastMCP
    mcp = FastMCP("fake-fl")
    data = state()

    def simple(name):
        def respond() -> dict:
            return data[name]
        mcp.tool(name=name)(respond)
    for name in ("fl_get_project_state","fl_get_channel_state","fl_get_play_state","fl_play"):
        simple(name)

    @mcp.tool()
    def fl_ping() -> dict:
        return {"status":"READY"}

    @mcp.tool()
    def fl_plugin_preset(track:int, slot:int, op:str) -> dict:
        assert (track, slot, op) == (1, -1, "info")
        return data["fl_plugin_preset"]

    @mcp.tool()
    def fl_arrange_select_channel(channel:int) -> dict:
        assert channel == 1
        return data[SELECT]

    @mcp.tool()
    def fl_write_piano_roll_notes(notes:list[dict], mode:str) -> dict:
        assert mode == "append" and notes
        return dict(data[WRITE], count=len(notes))

    @mcp.tool()
    def fl_get_track_level(track:int) -> dict:
        assert track == 0
        return data["fl_get_track_level"]

    mcp.run()


if __name__ == "__main__":
    if "--fake-fl" in sys.argv:
        fake_server()
    else:
        unittest.main()
