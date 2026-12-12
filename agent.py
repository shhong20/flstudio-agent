"""FL Studio Agent. Generate a plan locally or via a provider, then preview it."""
import argparse
import asyncio
import json
import os
import urllib.request
from typing import Literal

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

class Plan(Strict):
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

def generate(provider, model, prompt):
    instruction = (
        "Return ONLY a JSON object, no markdown. Compose for one open FL piano roll, "
        "4/4, MIDI 60 = middle C, times in bars from zero. Only add requested actions. "
        "Do not set tempo or start playback unless requested. Unsupported request: {}. "
        "Schema: " + json.dumps(Plan.model_json_schema()))
    messages = [{"role": "user", "content": prompt}]
    headers = {"Content-Type": "application/json"}
    body = {"model": model, "messages": messages}
    if provider == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        headers["Authorization"] = "Bearer " + os.environ["OPENAI_API_KEY"]
        messages.insert(0, {"role": "system", "content": instruction})
        body["response_format"] = {"type": "json_object"}
    else:
        url = "https://api.anthropic.com/v1/messages"
        headers.update({"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                        "anthropic-version": "2023-06-01"})
        body.update(system=instruction, max_tokens=8192)
    request = urllib.request.Request(url, json.dumps(body).encode(), headers)
    with urllib.request.urlopen(request, timeout=90) as response:
        data = json.load(response)
    if provider == "openai":
        raw = data["choices"][0]["message"]["content"]
    else:
        raw = "".join(b["text"] for b in data["content"] if b["type"] == "text")
    return Plan.model_validate_json(raw)

async def execute(session, calls):
    for name, args in calls:
        result = await session.call_tool(name, args)
        print(name, result.content, flush=True)
        if result.isError:
            raise RuntimeError(f"{name} failed. Check FL before retrying.")

async def connect(command, calls):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    async with stdio_client(StdioServerParameters(command=command)) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            await execute(session, calls)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("prompt", nargs="?")
    parser.add_argument("--provider", choices=["openai", "anthropic"])
    parser.add_argument("--model")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--bridge", default="fl-studio-mcp")
    args = parser.parse_args()
    if args.demo and not (args.prompt or args.provider or args.model):
        plan = demo()
    elif not args.demo and args.prompt and args.provider and args.model:
        plan = generate(args.provider, args.model, args.prompt)
    else:
        parser.error("Use --demo or --provider PROVIDER --model MODEL PROMPT")
    calls = plan.calls()
    print(json.dumps(calls, indent=2))
    if args.apply:
        if input("Check active project and piano roll. Type APPLY to proceed: ") == "APPLY":
            asyncio.run(connect(args.bridge, calls))
        else:
            print("Cancelled")
    else:
        print("Preview only. FL Studio unchanged.")

if __name__ == "__main__":
    main()
