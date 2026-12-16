"""Versioned, offline-first multitrack MIDI composition."""
import argparse
import asyncio
import json
import re
from pathlib import Path
from typing import Literal

from mido import MidiFile, MidiTrack, Message, MetaMessage, bpm2tempo
from pydantic import Field

from agent import BRIDGE, Strict, ask, connect

STYLES = {
    # bpm, diatonic degrees, kick, snare, hat spacing, chord attacks
    "rnb": (86, (0, 5, 2, 6), (0, 7, 10), (4, 12), 2, (0, 7)),
    "edm": (128, (5, 6, 0, 2), (0, 4, 8, 12), (4, 12), 2, (2, 6, 10, 14)),
    "hiphop": (92, (0, 0, 3, 4), (0, 3, 9, 14), (4, 12), 1, (0, 10)),
    "ballad": (72, (0, 3, 5, 4), (0, 8), (12,), 4, (0,)),
}
KEYS = "C C# D D# E F F# G G# A A# B".split()
PARTS = {"piano": (0, 0), "bass": (1, 33), "melody": (2, 73), "drums": (9, None)}

class Region(Strict):
    part: Literal["piano", "bass", "melody", "drums"]
    start: int = Field(ge=1, le=64)
    end: int = Field(ge=1, le=64)
    enabled: bool

class Song(Strict):
    arranged: bool = False
    regions: list[Region] = Field(default_factory=list, max_length=128)
    style: Literal["rnb", "edm", "hiphop", "ballad"] = "rnb"
    key: str = Field(default="F", pattern=r"^[A-G]#?$")
    scale: Literal["minor", "major"] = "minor"
    bars: int = Field(default=8, ge=1, le=64)
    bpm: int = Field(default=86, ge=30, le=300)
    piano: bool = True
    bass: bool = True
    melody: bool = True
    drums: bool = True
    variation: int = Field(default=0, ge=0, le=3)

def offline(prompt):
    changes = {}
    if re.search("인트로|후렴|곡 구조|전체 편곡|arrange", prompt, re.I):
        changes["arranged"] = True
    if "구조 해제" in prompt:
        changes["arranged"] = False
    span = re.search(r"(\d+)\s*(?:마디)?\s*(?:부터|[~–-])\s*(\d+)\s*마디", prompt)
    if span:
        prompt = prompt[:span.start()] + prompt[span.end():]
    elif re.search(r"\d+마디(부터|에서|만)", prompt):
        raise ValueError("Use an explicit range, e.g. 3~5마디")

    for pattern, style in [(r"r&?b|알앤비", "rnb"), ("edm", "edm"),
                           ("hip.?hop|힙합", "hiphop"), ("ballad|발라드", "ballad")]:
        if re.search(pattern, prompt, re.I):
            changes["style"] = style
    for field, unit in [("bpm", "bpm"), ("bars", "마디|bars?")]:
        match = re.search(r"(\d+)\s*(?:" + unit + ")", prompt, re.I)
        if match:
            changes[field] = int(match[1])
    key = re.search(r"(?<![a-z])([a-g]#?)\s*(minor|major|단조|장조|마이너|메이저)", prompt, re.I)
    if key:
        changes.update(key=key[1].upper(), scale="minor" if key[2].lower() in
                       ("minor", "단조", "마이너") else "major")
    for part, name in zip(PARTS, ["피아노", "베이스", "멜로디", "드럼"]):
        match = re.search(name + r"[은는을를만 ]*(빼|빼줘|제외|삭제|없이|추가|넣|켜)", prompt)
        if match:
            enabled = match[1] in ("추가", "넣", "켜")
            if span:
                changes.setdefault("regions", []).append(dict(
                    part=part, start=int(span[1]), end=int(span[2]), enabled=enabled))
            else:
                changes[part] = enabled
    if span and "regions" not in changes:
        raise ValueError("Specify a part and add/remove action")
    return changes

def revise(song, prompt, provider=None, model=None, progress=None):
    if provider:
        instruction = ("Output only a JSON object of changed fields for the previous song. "
                       "Use arranged=true for song form. Return only NEW regions, 1-based inclusive. Unsupported: {}. variation 0..3 changes melody. Schema: "
                       + json.dumps(Song.model_json_schema()) + " Previous: " + song.model_dump_json())
        changes = json.loads(ask(provider, model, prompt, instruction, progress))
    else:
        changes = offline(prompt)
    return edit(song, changes)

def edit(song, changes):
    if not isinstance(changes, dict) or not changes:
        raise ValueError("No recognized edits. Specify style, BPM, bars, key or parts.")
    if "style" in changes and changes["style"] in STYLES and changes["style"] != song.style:
        changes.setdefault("bpm", STYLES[changes["style"]][0])
    incoming = Song.model_validate(changes)
    bars = changes.get("bars", song.bars)
    if any(r.start > r.end or r.end > bars for r in incoming.regions):
        raise ValueError("Range outside song")
    old = [dict(r.model_dump(), end=min(bars, r.end)) for r in song.regions
           if r.start <= bars and r.part not in changes]
    changes["regions"] = old + changes.get("regions", [])
    result = Song.model_validate(song.model_dump() | changes)
    if result.arranged and result.bars < 4:
        raise ValueError("Arrangement requires at least four bars")
    if result.key not in KEYS or not any(getattr(result, p) for p in PARTS):
        raise ValueError("Invalid key or empty arrangement")
    return result

def section(song, bar):
    if not song.arranged:
        return "Loop"
    if song.bars < 8:
        return ("Intro", "Verse", "Chorus", "Bridge")[bar * 4 // song.bars]
    return ("Intro", "Verse", "Verse", "Chorus", "Chorus", "Bridge", "Chorus", "Chorus")[bar * 8 // song.bars]

def active(song, part, bar):
    name = section(song, bar)
    on = getattr(song, part)
    if name == "Intro" and part != "piano":
        on = False
    if name == "Verse" and part == "melody":
        on = False
    if name == "Bridge" and part in ("drums", "bass"):
        on = False
    for r in song.regions:
        if part == r.part and r.start <= bar + 1 <= r.end:
            on = r.enabled
    return on

def render(song):
    midi = MidiFile(type=1, ticks_per_beat=480)
    end = song.bars * 1920
    midi.tracks.append(MidiTrack([MetaMessage("set_tempo", tempo=bpm2tempo(song.bpm)),
                                  MetaMessage("time_signature", numerator=4, denominator=4),
                                  MetaMessage("end_of_track", time=end)]))
    if song.arranged:
        conductor = midi.tracks[0]
        conductor.pop()
        last_marker = 0
        for bar in range(song.bars):
            if not bar or section(song, bar) != section(song, bar-1):
                conductor.append(MetaMessage("marker", text=section(song, bar),
                                             time=(bar-last_marker)*1920))
                last_marker = bar
        conductor.append(MetaMessage("end_of_track", time=end-last_marker*1920))
    _, progression, kicks, snares, hats, attacks = STYLES[song.style]
    scale = (0, 2, 3, 5, 7, 8, 10) if song.scale == "minor" else (0, 2, 4, 5, 7, 9, 11)

    def pitch(d):
        return 48 + KEYS.index(song.key) + scale[d % 7] + 12 * (d // 7)

    for part, (channel, program) in PARTS.items():
        if not any(active(song, part, i) for i in range(song.bars)):
            continue
        track = midi.add_track(part)
        if program is not None:
            track.append(Message("program_change", channel=channel, program=program))
        events = []
        def note(step, length, key, velocity):
            start = bar * 1920 + step * 120
            events.extend([(start, key, velocity), (start + length * 120 - 12, key, 0)])

        for bar in range(song.bars):
            if not active(song, part, bar):
                continue
            degree = progression[(bar + (2 if section(song, bar) == "Bridge" else 0)) % 4]
            if part == "piano":
                for i, step in enumerate(attacks):
                    duration = (attacks + (16,))[i + 1] - step
                    for offset in (0, 2, 4, 6):
                        key = pitch(degree + offset)
                        note(step, duration, 55 + (key - 55) % 12, 76 if i == 0 else 62)
            elif part == "bass":
                for i, step in enumerate(kicks):
                    duration = (kicks + (16,))[i + 1] - step
                    note(step, min(duration, 6), pitch(degree) - 12, 88)
            elif part == "melody":
                motifs = {"rnb": ((4,2,3,0), (2,4,6,4), (0,3,6,10)),
                          "hiphop": ((0,0,2,4), (4,2,0,2), (0,3,8,11)),
                          "edm": ((0,4,7,4), (2,4,6,7), (2,6,10,14)),
                          "ballad": ((2,4,3,2), (4,3,2,0), (0,4,8,12))}
                phrase = motifs[song.style]
                motif = phrase[bar % 2]
                steps = phrase[2]
                for i, step in enumerate(steps):
                    offset = motif[(i + song.variation) % 4]
                    if bar == song.bars - 1 and i == 3:
                        offset = 0
                    note(step, min((steps+(16,))[i+1]-step, (2, 2, 3, 5)[i]), pitch(degree + offset) + 12, 84 - i * 4)
            else:
                for step in kicks:
                    note(step, 1, 36, 103)
                for step in snares:
                    note(step, 1, 38, 94)
                for step in range(0, 16, hats):
                    note(step, 1, 42, 66 if step % 4 == 0 else 45)
        last = 0
        for tick, key, velocity in sorted(events):
            track.append(Message("note_on" if velocity else "note_off", channel=channel,
                                 note=key, velocity=velocity, time=tick-last))
            last = tick
        track.append(MetaMessage("end_of_track", time=end-last))
    if len(midi.tracks) == 1:
        raise ValueError("No audible parts")
    return midi

def project_defaults(state):
    project = state["fl_get_project_state"]
    channels = state["fl_get_channel_state"]
    tempo = project.get("tempo_bpm", project.get("bpm", project.get("tempo")))
    if not isinstance(tempo, (int, float)) or not 30 <= tempo <= 300:
        raise ValueError("Could not read project BPM")
    print("Channel suggestions (local only)")
    for ch in channels.get("channels", []):
        name = str(ch.get("name", "")).lower()
        for part, pattern in zip(PARTS, ("keys|piano|피아노", "bass|베이스",
                                        "lead|flute|멜로디", "drum|kick|드럼")):
            if re.search(pattern, name):
                print(part, ch.get("i", ch.get("index")), name)
    return round(tempo)

def save(directory, song, midi=None):
    directory.mkdir(parents=True, exist_ok=True)
    if midi is None:
        midi = render(song)
    version = 1 + max((int(p.name) for p in directory.iterdir() if p.name.isdigit()), default=0)
    target = directory / f"{version:04d}"
    target.mkdir()
    midi.save(target / "song.mid")
    (target / "song.json").write_text(song.model_dump_json(indent=2), encoding="utf8")
    return target

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("session", help="ASCII letters, digits, underscore or hyphen")
    parser.add_argument("prompt")
    parser.add_argument("--provider", choices=["openai", "anthropic", "ollama"])
    parser.add_argument("--model")
    parser.add_argument("--project", action="store_true", help="Lock BPM to current FL project")
    parser.add_argument("--bridge", default=str(BRIDGE) if BRIDGE.exists() else "fl-studio-mcp")
    args = parser.parse_args()
    if not re.fullmatch("[a-zA-Z0-9_-]{1,64}", args.session) or bool(args.provider) != bool(args.model):
        parser.error("Invalid session or missing provider/model pair")
    directory = Path(".songs") / args.session
    versions = [p for p in directory.glob("*/song.json") if p.parent.name.isdigit()]
    song = Song()
    if versions:
        latest = max(versions, key=lambda p: int(p.parent.name))
        song = Song.model_validate_json(latest.read_text(encoding="utf8"))
    updated = revise(song, args.prompt, args.provider, args.model)
    if args.project:
        state = asyncio.run(connect(args.bridge, [("fl_get_project_state", {}),
                                                  ("fl_get_channel_state", {})]))
        updated.bpm = project_defaults(state)
    print(updated.model_dump_json())
    print(save(directory, updated) / "song.mid")

if __name__ == "__main__":
    main()
