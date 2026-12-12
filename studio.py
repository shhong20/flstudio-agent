"""Local Studio Agent companion. No network unless a provider is enabled."""
import argparse
import asyncio
import json
import os
import re
import shutil
import time
from pathlib import Path

from agent import BRIDGE, Note, Plan, connect
from song import project_defaults, PARTS, Song, render, revise, save

ROOT = Path.home() / ".flstudio-agent"
INBOX = ROOT / "inbox"
READS = [(f"fl_get_{name}_state", {}) for name in ("project", "channel", "mixer")]

def latest(directory):
    files = [p for p in directory.glob("*/song.json") if p.parent.name.isdigit()]
    if not files:
        return Song()
    return Song.model_validate_json(max(files, key=lambda p: int(p.parent.name)).read_bytes())

def arrange(prior, prompt, provider, model, progress, bpm=None):
    # Only retry a malformed plan, never an API transport failure or DAW mutation.
    for attempt in range(2):
        progress("Planning arrangement" if not attempt else "Correcting invalid arrangement")
        try:
            song = revise(prior, prompt, None if provider == "offline" else provider,
                          model, progress)
            if bpm is not None:
                song.bpm = bpm
            render(song)
            return song
        except ValueError as exc:
            if provider == "offline" or attempt or str(exc).startswith("No recognized"):
                raise
            prompt += (" Return corrected JSON only. Check field types, inclusive ranges, "
                       "bars 1..64, key, and non-empty arrangement. Error type: "
                       + type(exc).__name__)

def smooth_melody(song, progress):
    """Audition alternatives as MIDI and penalize leaps larger than a fifth."""
    def cost(candidate):
        pitches = [m.note for t in render(candidate).tracks if t.name == "melody"
                   for m in t if m.type == "note_on" and m.velocity]
        return sum(abs(a-b) + 3*max(0, abs(a-b)-7) for a, b in zip(pitches,pitches[1:]))
    best = song
    score = cost(song)
    for v in range(4):
        if v == song.variation or not score:
            continue
        progress(f"Checking melody variation {v}")
        candidate = song.model_copy(update={"variation": v})
        current = cost(candidate)
        if current < score:
            best, score = candidate, current
    return best

def process(path, models, plugin=False):
    if not re.fullmatch("[a-f0-9]{32}", path.stem) or path.is_symlink():
        return
    work = path.with_suffix(".work")
    try:
        path.rename(work)
    except FileNotFoundError:
        return
    info = {}
    directory = None
    try:
        if work.stat().st_size > 2000000 or time.time() - work.stat().st_mtime > 120:
            raise ValueError("Expired or oversized request")
        request = json.loads(work.read_bytes())
        session = request["session"]
        if not re.fullmatch("[a-f0-9]{32}", session):
            raise ValueError("Invalid session")
        directory = path.parent.parent / "sessions" / session
        mode = request.get("mode","compose")
        if mode not in ("compose","edit","load"):
            from workstation import handle
            info = handle(request,path,directory)
            message = info.pop("message")
        else:
            def progress(text):
                path.with_suffix(".progress").write_text(text, encoding="utf8")
    
            profile = directory.parent.parent / "preferences.json"
            trace = []
            progress("Reading session")
            version = request.get("restore", 0)
            from score import build, portable, load_score
            rows = None
            if mode == "load":
                song,rows = load_score(Path(request["source"]))
            elif mode == "edit":
                source = directory / f"{int(request['base']):04d}" / "song.json"
                song = Song.model_validate_json(source.read_bytes())
                rows = request["notes"]
            elif version:
                if type(version) is not int or not 1 <= version <= 999999:
                    raise ValueError("Invalid version")
                source = directory / f"{version:04d}" / "song.json"
                if not source.exists():
                    raise ValueError("Version not found")
                song = Song.model_validate_json(source.read_bytes())
                if source.with_suffix(".studio").exists():
                    song,rows = load_score(source.with_suffix(".studio"))
            else:
                provider = request["provider"]
                if provider not in ("offline", "openai", "anthropic", "ollama"):
                    raise ValueError("Unsupported provider")
                model = request.get("model") if plugin else models.get(provider)
                if provider != "offline" and not model:
                    raise ValueError("Provider disabled or model ID missing")
                if plugin and provider in ("openai", "anthropic"):
                    import keyring
                    key = keyring.get_password("StudioAgent", provider)
                    if not key:
                        raise ValueError("Set API key first")
                    os.environ[provider.upper()+"_API_KEY"] = key
                prior = latest(directory)
                if request.get("recall"):
                    if not profile.is_file():
                        raise ValueError("No saved preferences")
                    prior = Song.model_validate(prior.model_dump() | json.loads(profile.read_bytes()))
                bpm = None
                if request.get("project"):
                    progress("Reading FL Studio")
                    state = asyncio.run(connect(str(BRIDGE), READS + [
                        ("fl_pattern_list", {}), ("fl_get_routing_all", {})]))
                    info["project"] = {"patterns": state["fl_pattern_list"].get("total"),
                                       "routes": state["fl_get_routing_all"].get("total")}
                    bpm = project_defaults(state)
                    prior.bpm = bpm
                if request.get("agent"):
                    from conductor import conduct
                    summary = None
                    if bpm is not None:
                        summary = dict(info["project"], bpm=bpm,
                                       channels=len(state["fl_get_channel_state"].get("channels", [])))
                    song, trace = conduct(prior,request["prompt"],provider,model,progress,summary)
                else:
                    song = arrange(prior, request["prompt"], provider, model, progress, bpm)
                if request.get("smooth") and not trace:
                    song = smooth_melody(song, progress)
            progress("Rendering preview")
            from preview import stems, analysis, piano_roll
            midi = build(song,rows)
            audio = stems(midi)
            metrics = analysis(audio.sum(axis=1))
            info.update(notes=piano_roll(midi,True), bars=song.bars, metrics=metrics,
                        analysis=("Mix   Peak {peak} dBFS   RMS {rms} dBFS   |   "
                                  "Low {low}%   Mid {mid}%   High {high}%").format(**metrics))
            target = save(directory, song, midi)
            info["base"] = int(target.name)
            doc = target / "song.studio"
            doc.write_text(json.dumps(portable(song,midi),separators=(",",":")),encoding="utf8")
            shutil.copyfile(doc,path.with_suffix(".studio"))
            if trace:
                (target / "agent.json").write_text(json.dumps(trace), encoding="utf8")
            if request.get("remember") and not version:
                prefs = song.model_dump(include={"style","bpm","scale","key","variation"})
                temp_profile = profile.with_suffix("." + path.stem)
                temp_profile.write_text(json.dumps(prefs), encoding="utf8")
                temp_profile.replace(profile)
            audio.tofile(path.with_suffix(".pcm"))
            shutil.copyfile(target / "song.mid", path.with_suffix(".mid"))
            if "project" in info:
                (target / "project.json").write_text(json.dumps(state, ensure_ascii=False), encoding="utf8")
            message = (f"v{target.name} | {song.style} | {song.key} {song.scale} | "
                       f"{song.bpm} BPM | {song.bars} bars | "
                       + ", ".join(t.name for t in render(song).tracks[1:])
                       + (" | arranged" if song.arranged else "")
                       + "".join(f" | {r.part} {r.start}-{r.end} {'on' if r.enabled else 'off'}"
                                 for r in song.regions[-4:]))
            if trace:
                message += f" | {len(trace)} calls, selected #{trace[-1]['selected']}"
            if request.get("remember") and not version:
                message += " | Preferences saved"
            if "project" in info:
                message += " | FL patterns {patterns}, mixer tracks {routes}".format(**info["project"])
    except Exception as exc:
        info = {}
        message = f"Error: {type(exc).__name__}. Check prompt, model and worker configuration."
        if type(exc) is ValueError:
            message = str(exc)
    finally:
        work.unlink(missing_ok=True)
        path.with_suffix(".raw").unlink(missing_ok=True)
    if directory is not None:
        directory.mkdir(parents=True,exist_ok=True)
        history = directory / "chat.txt"
        with history.open("a",encoding="utf8") as out:
            out.write(f"You   /   {request.get('prompt','')}\nAgent   /   {message}\n\n")
    temp = path.with_suffix(".answer")
    temp.write_text(json.dumps({"message": message, **info}), encoding="utf8")
    temp.replace(path.with_suffix(".reply"))
    path.with_suffix(".progress").unlink(missing_ok=True)

def plan_part(midi, part):
    track = next((t for t in midi.tracks if t.name == part), None)
    if track is None:
        raise ValueError("Missing part")
    pending, notes = {}, []
    tick = 0
    unit = 4 * midi.ticks_per_beat
    for msg in track:
        tick += msg.time
        if msg.type == "note_on" and msg.velocity:
            pending[msg.note] = tick, msg.velocity
        elif msg.type in ("note_off", "note_on"):
            start, velocity = pending.pop(msg.note)
            notes.append(Note(pitch=msg.note, time_bars=start/unit,
                              length_bars=(tick-start)/unit, velocity=velocity/127))
    if pending or not notes:
        raise ValueError("Invalid track")
    return Plan(notes=notes)

async def apply_part(command, midi, part):
    calls = plan_part(midi, part).calls()
    before = await connect(command, READS)
    print(f"Append {len(calls[0][1]['notes'])} {part} notes to the OPEN piano roll. "
          "Tempo remains unchanged. Verify instrument and empty pattern.")
    if input("Type APPLY: ") != "APPLY":
        return
    # Recheck channel identities, not changing levels or transport position.
    after = await connect(command, READS)
    if (before["fl_get_channel_state"] != after["fl_get_channel_state"]
            or before["fl_get_project_state"] != after["fl_get_project_state"]):
        raise RuntimeError("Project or channel state changed. Aborted.")
    await connect(command, calls)

def main():
    parser = argparse.ArgumentParser()
    for key in ("openai", "anthropic", "ollama"):
        parser.add_argument("--" + key, metavar="MODEL")
    parser.add_argument("--apply-part", choices=PARTS)
    parser.add_argument("--midi", type=Path)
    parser.add_argument("--bridge", default=str(BRIDGE) if BRIDGE.exists() else "fl-studio-mcp")
    args = parser.parse_args()
    if args.apply_part or args.midi:
        from mido import MidiFile
        if not args.apply_part or not args.midi:
            parser.error("Provide --apply-part and --midi together")
        return asyncio.run(apply_part(args.bridge, MidiFile(args.midi), args.apply_part))
    models = {p: getattr(args, p) for p in ("openai", "anthropic", "ollama") if getattr(args, p)}
    ROOT.mkdir(mode=0o700, exist_ok=True)
    INBOX.mkdir(mode=0o700, exist_ok=True)
    print("Studio Agent ready:", INBOX, "offline", *models, flush=True)
    while True:
        for path in sorted(INBOX.glob("*.request")):
            process(path, models)
        time.sleep(0.3)

if __name__ == "__main__":
    main()
