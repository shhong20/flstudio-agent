"""Portable score documents. No file references, executable data or credentials."""
import json
import math
from mido import Message, MetaMessage, MidiTrack
from song import Song, PARTS, render
from preview import piano_roll

def load_score(path):
    if path.suffix != ".studio" or path.stat().st_size > 2_000_000:
        raise ValueError("Expected a Studio Agent .studio file under 2 MB")
    data = json.loads(path.read_bytes())
    if data["format"] != 1 or set(data) != {"format","song","notes"}:
        raise ValueError("Unsupported file")
    return Song.model_validate(data["song"]), data["notes"]

def portable(song, midi):
    return dict(format=1, song=song.model_dump(), notes=piano_roll(midi, True))

def build(song, rows):
    if rows is None:
        return render(song)
    if not isinstance(rows,list) or not 1 <= len(rows) <= 8192:
        raise ValueError("Use 1 to 8192 notes")
    # Keep the original tempo map and section markers.
    midi = render(song)
    del midi.tracks[1:]
    events = [[] for _ in PARTS]
    for row in rows:
        if not isinstance(row,list) or len(row)!=5:
            raise ValueError("Invalid note")
        lane, start, length, pitch, velocity = row
        if (any(type(x) not in (float,int) or not math.isfinite(x) for x in row)
                or any(type(x) is not int for x in (lane,pitch,velocity))
                or not (0<=lane<4 and 0<=pitch<=127 and 1<=velocity<=127)
                or not (0<=start<song.bars and 0<length<=song.bars)):
            raise ValueError("Check note bounds")
        tick, duration = round(start*1920), round(length*1920)
        if duration<1 or tick+duration>song.bars*1920:
            raise ValueError("Note outside arrangement")
        events[lane].extend([(tick,pitch,velocity),(tick+duration,pitch,0)])
    for data, (name,(channel,program)) in zip(events,PARTS.items()):
        if not data:
            continue
        track=midi.add_track(name)
        if program is not None:
            track.append(Message("program_change",channel=channel,program=program))
        active=set()
        last=0
        for tick,pitch,velocity in sorted(data):
            if velocity and pitch in active:
                raise ValueError(f"Overlapping pitch {pitch} on {name}")
            if velocity:
                active.add(pitch)
            else:
                active.remove(pitch)
            track.append(Message("note_on" if velocity else "note_off",channel=channel,
                                 note=pitch,velocity=velocity,time=tick-last))
            last=tick
        track.append(MetaMessage("end_of_track",time=song.bars*1920-last))
    return midi
