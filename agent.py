"""FL Studio Agent. Generate a plan locally or via a provider, then preview it."""
import argparse
from contextlib import asynccontextmanager
import asyncio
import json
import os
import sys
import urllib.request
from typing import Literal
from pathlib import Path
from datetime import datetime, timezone
from install import BRIDGE

from pydantic import BaseModel, ConfigDict, Field, model_validator

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

class Note(Strict):
    pitch: int = Field(ge=0, le=127)
    time_bars: float = Field(ge=0, lt=64)
    length_bars: float = Field(gt=0, le=64)
    velocity: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def check_end(self):
        if self.time_bars + self.length_bars > 64:
            raise ValueError("Note exceeds 64 bars")
        return self

class Mix(Strict):
    target: Literal["channel", "mixer"]
    index: int = Field(ge=0, le=999)
    volume: float | None = Field(default=None, ge=0, le=1)
    pan: float | None = Field(default=None, ge=-1, le=1)
    mute: bool | None = None

    def calls(self):
        key = "channel" if self.target == "channel" else "track"
        if key == "track" and self.index == 0:
            raise ValueError("Master edits disabled")
        actions = []
        for field in ("volume", "pan", "mute"):
            value = getattr(self, field)
            if value is not None:
                args = {key: self.index, "state" if field == "mute" else "value": value}
                actions.append((f"fl_set_{self.target}_{field}", args))
        if not actions:
            raise ValueError("Empty mix edit")
        return actions

class Grid(Strict):
    channel: int = Field(ge=0, le=999)
    pattern: str = Field(pattern=r"^[x.]{16}$")

class Effect(Strict):
    track: int = Field(ge=1, le=999)
    slot: int = Field(ge=0, le=9)
    param: int = Field(ge=0, le=65535)
    value: float = Field(ge=0, le=1)

class Plan(Strict):
    effect: Effect | None = None
    mix: list[Mix] = Field(default_factory=list, max_length=16)
    drums: list[Grid] = Field(default_factory=list, max_length=8)
    bpm: int | None = Field(default=None, ge=30, le=300)
    notes: list[Note] = Field(default_factory=list, max_length=512)
    transport: Literal["play", "stop"] | None = None

    def calls(self):
        result = []
        if self.bpm is not None:
            result.append(("fl_set_tempo", {"bpm": self.bpm}))
        if self.notes:
            result.append(("fl_write_piano_roll_notes",
                           {"notes": self.model_dump()["notes"], "mode": "append"}))
        for edit in self.mix:
            result.extend(edit.calls())
        if len({g.channel for g in self.drums}) != len(self.drums):
            raise ValueError("Duplicate drum channel")
        for grid in self.drums:
            result.append(("fl_set_step_grid", {**grid.model_dump(), "length": 16}))
        if self.effect:
            result.append(("fl_plugin_set_param", self.effect.model_dump()))
        if self.transport:
            result.append(("fl_" + self.transport, {}))
        if not result:
            raise ValueError("No supported action")
        return result

def demo():
    # Fm9, Dbmaj7, Abmaj7, Eb9. Close voicings with a separate low root.
    chords = [[41, 56, 60, 63, 67], [37, 56, 60, 65],
              [44, 55, 60, 63], [39, 55, 58, 61, 65]]
    return Plan(bpm=95, notes=[
        Note(pitch=p, time_bars=i, length_bars=0.94, velocity=0.68 if j else 0.77)
        for i, chord in enumerate(chords) for j, p in enumerate(chord)])

def compose(root, part):
    # Natural minor, i7 - VImaj7 - IIImaj7 - VII7
    scale = [0, 2, 3, 5, 7, 8, 10]
    def pitch(degree):
        return root + 12 * (degree // 7) + scale[degree % 7]
    notes = []
    for bar, degree in enumerate([0, 5, 2, 6]):
        if part == "chords":
            for offset in (0, 2, 4, 6):
                notes.append(Note(pitch=pitch(degree + offset), time_bars=bar,
                                  length_bars=0.94, velocity=0.7))
        else:
            for beat, offset in enumerate([2, 4, 3, 0]):
                notes.append(Note(pitch=pitch(degree + offset + 7),
                                  time_bars=bar + beat / 4, length_bars=0.21,
                                  velocity=0.78 if beat == 0 else 0.64))
    return Plan(notes=notes)

def generate(provider, model, prompt):
    instruction = (
        "Return ONLY a JSON object, no markdown. Compose for one open FL piano roll, "
        "4/4, MIDI 60 = middle C, times in bars from zero. Only add requested actions. "
        "Do not set tempo or start playback unless requested. Unsupported request: {}. "
        "Mix and drums require explicit numeric channel or track IDs, never guess. "
        "Effect needs explicit numeric non-master track, slot 0-9, parameter index, absolute 0..1 value. "
        "Volume is absolute normalized 0..1. Drum grid replaces 16 steps, x hit, . rest. "
        "Schema: " + json.dumps(Plan.model_json_schema()))
    return Plan.model_validate_json(ask(provider, model, prompt, instruction))

def streamed(response, provider, progress):
    text = ""
    for line in response:
        line = line.decode("utf8").strip()
        if provider != "ollama":
            if not line.startswith("data:"):
                continue
            line = line[5:].strip()
        if not line or line == "[DONE]":
            continue
        event = json.loads(line)
        if event.get("error"):
            raise RuntimeError("Model stream failed")
        if provider == "openai":
            choices = event.get("choices")
            delta = choices[0]["delta"].get("content") if choices else None
        elif provider == "anthropic":
            delta = event.get("delta", {}).get("text")
        else:
            delta = event.get("message", {}).get("content")
        if delta:
            text += delta
            if len(text) > 32768:
                raise ValueError("Response too long")
            progress(text[-120:])
    return text

def ask(provider, model, prompt, instruction, progress=None):
    messages = [{"role": "user", "content": prompt}]
    headers = {"Content-Type": "application/json"}
    body = {"model": model, "messages": messages}
    if provider == "ollama":
        url = "http://127.0.0.1:11434/api/chat"
        messages.insert(0, {"role": "system", "content": instruction})
        body.update(format="json", stream=False)
    elif provider == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        headers["Authorization"] = "Bearer " + os.environ["OPENAI_API_KEY"]
        messages.insert(0, {"role": "system", "content": instruction})
        body["response_format"] = {"type": "json_object"}
    else:
        url = "https://api.anthropic.com/v1/messages"
        headers.update({"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                        "anthropic-version": "2023-06-01"})
        body.update(system=instruction, max_tokens=8192)
    if progress:
        body["stream"] = True
    secrets = {k:headers.pop(k) for k in ("Authorization","x-api-key") if k in headers}
    request = urllib.request.Request(url, json.dumps(body).encode(), headers)
    for key,value in secrets.items():
        request.add_unredirected_header(key,value)
    with urllib.request.urlopen(request, timeout=90) as response:
        if progress:
            return streamed(response, provider, progress)
        data = json.load(response)
    if provider == "ollama":
        raw = data["message"]["content"]
    elif provider == "openai":
        raw = data["choices"][0]["message"]["content"]
    else:
        raw = "".join(b["text"] for b in data["content"] if b["type"] == "text")
    return raw

HISTORY = Path.home() / ".flstudio-agent" / "history.jsonl"

def log_event(name, state):
    HISTORY.parent.mkdir(exist_ok=True, mode=0o700)
    with HISTORY.open("a", encoding="utf8") as out:
        print(json.dumps({"time": datetime.now(timezone.utc).isoformat(),
                          "tool": name, "state": state}), file=out)

async def invoke(session, name, args):
    result = await asyncio.wait_for(session.call_tool(name, args), timeout=60)
    data = getattr(result, "structuredContent", None)
    if data is None:
        data = [getattr(item, "text", "") for item in result.content]
        if len(data) == 1:
            try:
                data = json.loads(data[0])
            except ValueError:
                data = data[0]
    print(name, json.dumps(data, ensure_ascii=False), file=sys.stderr, flush=True)
    if result.isError or (isinstance(data, dict) and
                          (data.get("ok") is False or data.get("error"))):
        raise RuntimeError(f"{name} failed. Check FL before retrying.")
    return data

async def execute(session, calls):
    ping = await invoke(session, "fl_ping", {})
    if not isinstance(ping, dict) or ping.get("status") != "READY":
        raise RuntimeError("Bridge is not ready. Follow the printed next step.")
    results = {}
    for name, args in calls:
        write = not (name.startswith("fl_get_") or
                     (name == "fl_plugin_preset" and args.get("op") == "info") or name in {
            "fl_plugin_list", "fl_plugin_get_params", "fl_pattern_list"})
        if write:
            log_event(name, "requested")
        results[name] = await invoke(session, name, args)
        if name == "fl_plugin_set_param" and not (
                isinstance(results[name], dict) and results[name].get("verified") is True):
            log_event(name, "unverified")
            raise RuntimeError("Effect change unverified. Inspect the actual value in FL.")
        if write:
            log_event(name, "returned")

    return results

@asynccontextmanager
async def bridge_session(command):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    async with stdio_client(StdioServerParameters(command=command)) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            yield session

async def connect(command, calls):
    async with bridge_session(command) as session:
        return await execute(session, calls)

async def inspect_fx(command, args):
    state = await connect(command, [
        ("fl_plugin_list", {"track": args["track"]}),
        ("fl_plugin_get_params", {"track": args["track"], "slot": args["slot"]})])
    candidates = [p for p in state["fl_plugin_get_params"]["params"] if p["i"] == args["param"]]
    if len(candidates) != 1:
        raise ValueError("Parameter missing or ambiguous")
    return state["fl_plugin_list"], candidates[0]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("prompt", nargs="?")
    parser.add_argument("--provider", choices=["openai", "anthropic", "ollama"])
    parser.add_argument("--model")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--fx", nargs=2, type=int, metavar=("TRACK", "SLOT"))
    mode.add_argument("--status", action="store_true")
    mode.add_argument("--history", action="store_true")
    mode.add_argument("--undo", action="store_true")
    mode.add_argument("--compose", choices=["chords", "melody"])
    mode.add_argument("--drums", nargs=3, type=int, metavar=("KICK", "SNARE", "HAT"))
    parser.add_argument("--root", type=int, choices=range(36, 61))
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--bridge", default=str(BRIDGE) if BRIDGE.exists() else "fl-studio-mcp")
    args = parser.parse_args()
    if args.root is not None and not args.compose:
        parser.error("--root requires --compose")
    if args.prompt or args.provider or args.model:
        if not all((args.prompt, args.provider, args.model)) or any((
                args.demo, args.status, args.history, args.undo, args.compose, args.drums, args.fx)):
            parser.error("Use --provider PROVIDER --model MODEL PROMPT alone")
        calls = generate(args.provider, args.model, args.prompt).calls()
    elif args.fx:
        track, slot = args.fx
        if track < 1 or not 0 <= slot <= 9:
            parser.error("Select a non-master track and slot 0..9")
        return asyncio.run(connect(args.bridge, [
            ("fl_plugin_list", {"track":track}),
            ("fl_plugin_get_params", {"track":track, "slot":slot})]))
    elif args.status:
        return asyncio.run(connect(args.bridge, [(f"fl_get_{k}_state", {})
                            for k in ("project", "channel", "mixer")] +
                            [("fl_pattern_list", {}), ("fl_get_routing_all", {})]))
    elif args.history:
        if HISTORY.exists():
            print(HISTORY.read_text(encoding="utf8"))
        return
    elif args.undo:
        calls = [("fl_rollback_last_change", {})]
        print("Roll back the bridge's latest eligible change, possibly from another client.")
    elif args.drums:
        patterns = ("x...x...x...x...", "....x.......x...", "x.x.x.x.x.x.x.x.")
        calls = Plan(drums=[Grid(channel=i, pattern=p)
                            for i, p in zip(args.drums, patterns)]).calls()
    elif args.compose:
        calls = compose(args.root or 53, args.compose).calls()
    elif args.demo:
        calls = demo().calls()
    else:
        parser.error("Select a mode. See --help")
    if any(name == "fl_set_step_grid" for name, _ in calls):
        print("WARNING: Replaces steps 1-16 on the listed channels in the current pattern.")
    print(json.dumps(calls, indent=2))
    if args.apply:
        fx = dict(calls).get("fl_plugin_set_param")
        if fx:
            before = asyncio.run(inspect_fx(args.bridge, fx))
            print("Selected effect parameter", before[1], "target", fx["value"])
        if input("Check active project and piano roll. Type APPLY to proceed: ") == "APPLY":
            if fx and before != asyncio.run(inspect_fx(args.bridge, fx)):
                raise RuntimeError("Effect or parameter changed. Aborted.")
            asyncio.run(connect(args.bridge, calls))
        else:
            print("Cancelled")
    else:
        print("Preview only. FL Studio unchanged.")

if __name__ == "__main__":
    main()
