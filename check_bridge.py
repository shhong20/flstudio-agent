"""Check the actual upstream stdio tool catalog without writing to FL Studio."""
import asyncio
from install import PYTHON
import subprocess
import sys

async def check():
    from install import BRIDGE
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    expected = {"fl_ping": [], "fl_get_project_state": [], "fl_get_mixer_state": [],
                "fl_get_channel_state": [], "fl_set_tempo": ["bpm"], "fl_play": [],
                "fl_stop": [], "fl_rollback_last_change": [],
                "fl_set_step_grid": ["channel", "pattern", "length"],
                "fl_write_piano_roll_notes": ["notes", "mode"]}
    expected.update(fl_pattern_list=[], fl_get_routing_all=[], fl_plugin_list=["track"],
                    fl_plugin_get_params=["track", "slot"],
                    fl_plugin_set_param=["track", "slot", "param", "value"])
    expected.update(fl_arrange_select_channel=["channel"], fl_get_play_state=[],
                    fl_plugin_preset=["track", "slot", "op"])
    expected["fl_get_channel_routing"] = []
    expected["fl_get_track_level"] = ["track"]
    for kind in ("eq", "compression", "reverb"):
        expected[f"fl_apply_{kind}_intent"] = ["track", "slot", "intent", "intensity"]
    for target, key in [("channel", "channel"), ("mixer", "track")]:
        for field in ["pan", "volume", "mute"]:
            expected[f"fl_set_{target}_{field}"] = [key, "state" if field == "mute" else "value"]
    async with stdio_client(StdioServerParameters(command=str(BRIDGE))) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            catalog = {}
            cursor = None
            while True:
                page = await session.list_tools(cursor=cursor)
                catalog.update({t.name: t.inputSchema for t in page.tools})
                cursor = page.nextCursor
                if not cursor:
                    break
            for name, params in expected.items():
                schema = catalog[name]
                if set(params) - schema["properties"].keys() or set(schema.get("required", [])) - set(params):
                    raise ValueError(f"Incompatible bridge tool: {name}")
            print(f"Verified {len(expected)} tool signatures")

if __name__ == "__main__":
    if sys.prefix != str(PYTHON.parent.parent) and "--child" not in sys.argv:
        subprocess.run([str(PYTHON), __file__, "--child"], timeout=90, check=True)
    else:
        asyncio.run(asyncio.wait_for(check(), 60))
