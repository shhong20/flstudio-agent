"""Discover loaded effects, inspect levels, preview and confirm a single mix edit."""
import argparse
import asyncio
import json
import math
from agent import BRIDGE, connect

TOOLS = {
    "eq": (("fruity parametric eq 2",), ("remove_mud", "add_air", "remove_harshness",
                                        "add_presence", "high_pass")),
    "compression": (("fruity limiter", "fabfilter pro-c"), ("heavy_vocal_compression",
                         "gentle_compression", "glue_drums", "punch")),
    "reverb": (("fruity reeverb 2",), ("more_space", "tighten_reverb", "darker_reverb",
                        "brighter_reverb", "more_reverb", "less_reverb")),
}
INTENTS = {intent: tool for tool, (_, intents) in TOOLS.items() for intent in intents}

def plan(slots, track, intent, intensity, slot=None):
    if track < 1 or not math.isfinite(intensity) or not 0 <= intensity <= 1:
        raise ValueError("Choose non-master track and intensity 0..1")
    tool = INTENTS[intent]
    matches = [s for s in slots if (slot is None or s["slot"] == slot)
               and 0 <= s["slot"] <= 9 and any(s["name"].lower().startswith(name)
                                               for name in TOOLS[tool][0])]
    if len(matches) != 1:
        raise ValueError("Expected one compatible loaded effect. Check --slot and track.")
    return ("fl_apply_"+tool+"_intent",
            dict(track=track,slot=matches[0]["slot"],intent=intent,intensity=intensity))

async def run(args):
    if args.track < 1 or (args.apply and not args.intent):
        raise ValueError("Choose a non-master track and specify intent for --apply")
    track = {"track": args.track}
    snapshot = [("fl_get_project_state",{}),("fl_plugin_list", track)]
    state = await connect(args.bridge, snapshot + [
        ("fl_get_channel_state",{}), ("fl_get_track_level",track)])
    if not args.intent:
        return
    action = plan(state["fl_plugin_list"]["slots"],args.track,args.intent,args.intensity,args.slot)
    read = ("fl_plugin_get_params", dict(track,slot=action[1]["slot"]))
    params = await connect(args.bridge,[read])
    print(json.dumps(action))
    if not args.apply or input("Review effect, slot and levels. Type APPLY: ") != "APPLY":
        return
    current = await connect(args.bridge,snapshot+[read])
    if any(current[k]!=state[k] for k,_ in snapshot) or current[read[0]]!=params[read[0]]:
        raise RuntimeError("Project, slots or effect parameters changed. Stopped.")
    await connect(args.bridge,[action])
    after = await connect(args.bridge,[read,("fl_get_track_level",track)])
    old = {p["i"]:p["v"] for p in params[read[0]]["params"]}
    changed = [p["name"] for p in after[read[0]]["params"]
               if p["i"] in old and old[p["i"]]!=p["v"]]
    print("Changed parameters:",changed or "No change detected. Check FL.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("track",type=int)
    parser.add_argument("--intent",choices=sorted(INTENTS))
    parser.add_argument("--slot",type=int)
    parser.add_argument("--intensity",type=float,default=.35)
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--bridge",default=str(BRIDGE) if BRIDGE.exists() else "fl-studio-mcp")
    asyncio.run(run(parser.parse_args()))
