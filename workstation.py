"""Local-only mix proposals, analysis and non-destructive sample exports."""
import asyncio
import hashlib
import json
import os
import re
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from agent import BRIDGE, connect, ask
from mix import plan, INTENTS
from preview import stems, RATE
from mastering import features, finish, loudness, peak

WORDS = {
    "remove_mud": ("먹먹", "탁한", "탁함", "저중역"),
    "add_air": ("맑게", "공기감", "고역"),
    "add_presence": ("존재감", "선명"),
    "remove_harshness": ("쏘는", "날카로"),
    "gentle_compression": ("압축", "컴프", "compress"),
    "more_space": ("공간감",),
    "less_reverb": ("잔향 줄", "리버브 줄", "리버브를 줄", "less reverb"),
    "more_reverb": ("잔향 늘", "리버브 늘", "리버브를 늘", "more reverb"),
}

def parse_mix(text, channels):
    text = text.lower()
    if re.search(r"하지\s*마|말고|금지|don't|do not",text):
        raise ValueError("Use one positive request")
    intents = {k for k in INTENTS if k in text}
    if not intents:
        intents = {k for k, terms in WORDS.items() if any(word in text for word in terms)}
    tracks = re.findall(r"(?:믹서|트랙|track)\s*(\d+)|(\d+)\s*번\s*(?:믹서|트랙)",text)
    ids = {int(a or b) for a,b in tracks}
    if not ids:
        for c in channels:
            for key in ("name","target_name"):
                label = str(c.get(key) or "").strip().lower()
                if label and re.search(r"(?<![a-z0-9가-힣])"+re.escape(label)+r"(?=\s|$|에|을|를|의)",text):
                    ids.add(c.get("target_mixer_track"))
    slots = re.findall(r"(?:slot|슬롯)\s*(\d+)",text)
    if len(ids)!=1 or len(intents)!=1 or len(slots)>1:
        raise ValueError("Specify one mixer track, one intent and optionally one slot")
    track = ids.pop()
    if type(track) is not int or track < 1:
        raise ValueError("Master or unmapped track")
    return track, intents.pop(), .65 if "강하게" in text else .3, int(slots[0]) if slots else None

async def inspect(text):
    command = str(BRIDGE)
    routing = (await connect(command,[("fl_get_channel_routing",{})]))["fl_get_channel_routing"]
    track,intent,intensity,slot = parse_mix(text,routing["channels"])
    args = {"track":track}
    snapshot = await connect(command,[("fl_get_project_state",{}),("fl_plugin_list",args)])
    slots = snapshot["fl_plugin_list"]["slots"]
    action = plan(slots,track,intent,intensity,slot)
    slot = action[1]["slot"]
    read = ("fl_plugin_get_params",dict(track=track,slot=slot))
    params = (await connect(command,[read]))[read[0]]["params"]
    signature = hashlib.sha256(json.dumps([routing,snapshot,params,action],sort_keys=True).encode()).hexdigest()
    name = next(s["name"] for s in slots if s["slot"]==slot)
    return signature,action,read,params,f"Track {track} / slot {slot} / {name} / {intent} / {intensity}"

async def mixing(req, directory, uid):
    if req["mode"]=="mix":
        text = req["prompt"]
        signature,_,_,_,label = await inspect(text)
        (directory/(uid+".plan")).write_text(json.dumps(dict(text=text,signature=signature,
                                                               expires=time.time()+90)),encoding="utf8")
        return dict(message=label+" — Apply within 90s",ticket=uid)
    ticket = req["ticket"]
    if not re.fullmatch("[a-f0-9]{32}",ticket):
        raise ValueError("Invalid ticket")
    file = directory/(ticket+".plan")
    # Atomically consume the approval before any attempt to write.
    consumed = directory/(uid+".used")
    file.rename(consumed)
    saved = json.loads(consumed.read_bytes())
    consumed.unlink()
    if time.time()>saved["expires"]:
        raise ValueError("Expired. Preview again.")
    sig,action,read,params,label = await inspect(saved["text"])
    if sig!=saved["signature"] or time.time()>saved["expires"]:
        raise ValueError("FL state changed or expired. Preview again.")
    try:
        await connect(str(BRIDGE), [action])
        after = (await connect(str(BRIDGE),[read]))[read[0]]["params"]
    except Exception as exc:
        raise ValueError("Write or readback failed. Check FL before retrying.") from exc
    old = {p["i"]:p["v"] for p in params}
    changed = [str(p["name"]) for p in after if p["i"] in old and old[p["i"]]!=p["v"]]
    return dict(message=label+" | Changed: "+(", ".join(changed) or "none detected"))

def measure(audio, rate):
    if not len(audio) or not np.isfinite(audio).all() or np.max(abs(audio))<1e-6:
        raise ValueError("No usable signal")
    energy = np.zeros(2049)
    window = np.hanning(4096)
    for samples in audio.T:
        blocks = np.pad(samples,(0,(-len(samples))%4096)).reshape(-1,4096)
        energy += (abs(np.fft.rfft(blocks*window))**2).sum(axis=0)
    freqs = np.fft.rfftfreq(4096,1/rate)
    def band(lo,hi):
        return round(float(100*energy[(freqs>=lo)&(freqs<hi)].sum()/max(1e-15,energy.sum())),1)
    return dict(lufs=loudness(audio,rate),dbtp=round(peak(audio),2),peak=round(float(20*np.log10(np.max(abs(audio)))),1),
                rms=round(float(10*np.log10(np.mean(audio.astype(float)**2))),1),
                low=band(0,250),mid=band(250,2000),high=band(2000,rate))

def master(audio, target=-16):
    x = audio.astype(float)-audio.mean(axis=0)
    rms = float(np.sqrt(np.mean(x*x)))
    gain = min(4., 10**(target/20)/max(rms,1e-8))
    # Linked stereo soft knee preserves stereo image and bounds sample peaks.
    x *= gain
    peak = abs(x).max(axis=1,keepdims=True)
    out = .65+.23*np.tanh(np.maximum(0,peak-.65)/.23)
    return x*np.minimum(1,out/np.maximum(peak,1e-10))

def report(req, path, directory, *, midi=None):
    reference = None
    if req.get("reference"):
        with sf.SoundFile(req["reference"]) as f:
            if f.channels not in (1,2) or not 8000<=f.samplerate<=192000:
                raise ValueError("Use a mono or stereo reference WAV")
            ref=f.read(10*f.samplerate,always_2d=True)
            reference = measure(ref,f.samplerate)
            ref_features=features(ref,f.samplerate)
    if req["mode"]=="capture":
        rate = req["rate"]
        raw = path.with_suffix(".raw")
        if type(rate)!=int or not 8000<=rate<=192000 or raw.stat().st_size!=rate*5*8:
            raise ValueError("Expected five seconds of stereo input")
        audio = np.fromfile(raw,dtype="<f4").reshape(-1,2)
    else:
        if midi is None:
            versions = [p for p in directory.glob("*/song.json") if p.parent.name.isdigit()]
            if not versions:
                raise ValueError("Compose a song first")
            from mido import MidiFile
            source = max(versions,key=lambda p:int(p.parent.name))
            midi = MidiFile(source.with_suffix(".mid"))
        rate = RATE
        mix = stems(midi)
        levels = np.sqrt(np.mean(mix**2,axis=0))
        gains = np.clip(np.array([.06,.052,.067,.05])/np.maximum(levels,.0001),.5,2)
        audio = (mix*gains).sum(axis=1,keepdims=True)
    before = measure(audio,rate)
    target = min(-12,max(-20,reference["lufs"])) if reference and reference["lufs"] is not None else -14
    result = finish(audio,rate,target)
    after = measure(result,rate)
    sf.write(path.with_suffix(".wav"),result,rate,subtype="PCM_24")
    message = ("Local export | Input peak {peak} / RMS {rms} dBFS | L/M/H "
               "{low}/{mid}/{high}%").format(**before)
    if reference:
        message += " | Ref RMS {rms} / L/M/H {low}/{mid}/{high}%".format(**reference)
        message += " | Reference estimate: "+ref_features
    message += f" | Output {after['lufs']} LUFS / {after['dbtp']} dBTP (est.)"
    if req.get("review"):
        try:
            provider = req["provider"]
            if provider not in ("openai","anthropic","ollama") or not req.get("model"):
                raise ValueError("Provider and model required")
            if provider != "ollama":
                import keyring
                key = keyring.get_password("StudioAgent",provider)
                if not key:
                    raise ValueError("API key required")
                os.environ[provider.upper()+"_API_KEY"] = key
            summary = json.dumps(dict(input=before,reference=reference,output=after))
            raw = ask(provider,req["model"],summary,
                      'Return JSON {"review":"..."} in Korean. Give two concise suggestions '
                      'based only on peak/RMS dBFS and spectral energy percentages below 250 Hz, '
                      '250 to 2000 Hz, above 2000 Hz. Do not claim you heard the audio.')
            message += " | AI: " + str(json.loads(raw)["review"])[:600]
        except Exception:
            message += " | AI review unavailable. Local export completed."
    return dict(message=message,wav=True,
                before=before,after=after,reference=reference)

def handle(req,path,directory):
    directory.mkdir(parents=True,exist_ok=True)
    if req["mode"] in ("mix","apply"):
        return asyncio.run(mixing(req,directory,path.stem))
    if req["mode"] in ("capture","master"):
        return report(req,path,directory)
    raise ValueError("Invalid operation")
