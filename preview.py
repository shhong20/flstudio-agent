"""Render a bounded mono audition without touching the host audio thread."""
import numpy as np

RATE = 24000

def stems(midi):
    out = np.zeros((int(min(midi.length + .3, 60) * RATE), 4), dtype=np.float32)
    rng = np.random.default_rng(42)
    pending = {}
    elapsed = 0
    for m in midi:
        elapsed += m.time
        if m.type not in ("note_on", "note_off"):
            continue
        key = (m.channel, m.note)
        if m.type == "note_on" and m.velocity:
            pending[key] = elapsed, m.velocity
            continue
        start, velocity = pending.pop(key)
        index = int(start * RATE)
        if index >= len(out):
            continue
        length = min(int((elapsed - start + .08) * RATE), len(out)-index)
        t = np.arange(length) / RATE
        if m.channel == 9:
            if m.note == 36:
                signal = np.sin(2*np.pi*(49*t+2.8*(1-np.exp(-34*t)))) * np.exp(-15*t)
            else:
                noise = rng.standard_normal(length)
                signal = np.diff(noise, prepend=0) * .24 * np.exp(-t*(30 if m.note==38 else 65))
        else:
            phase = 2*np.pi * 440 * 2**((m.note-69)/12) * t
            signal = (np.sin(phase) + .24*np.sin(2*phase) + .09*np.sin(3*phase))
            signal *= np.minimum(1, t*180) * np.exp(-t*[2.6, 1.4, .9][m.channel])
        out[index:index+length, 3 if m.channel == 9 else m.channel] += signal * velocity/127 * np.minimum(1, (length/RATE-t)/.08)
    out[-480:] *= np.linspace(1, 0, min(len(out), 480))[:, None]
    return (.32 * out / max(1., np.max(np.abs(out).sum(axis=1)))).astype("<f4")

def synth(midi):
    return stems(midi).sum(axis=1)

def analysis(samples):
    """Full preview, non-overlapping windowed 4096-sample FFTs."""
    audio = np.asarray(samples, dtype=float)
    count = len(audio)
    blocks = np.pad(audio, (0, (-count) % 4096)).reshape(-1, 4096)
    spectrum = (np.abs(np.fft.rfft(blocks * np.hanning(4096)))**2).sum(axis=0)
    hz = np.fft.rfftfreq(4096, 1/RATE)
    def db(value):
        return round(float(20*np.log10(max(value, 1e-8))), 1)
    def energy(a, b):
        return round(float(100*spectrum[(hz >= a) & (hz < b)].sum()/max(spectrum.sum(), 1e-12)), 1)
    return dict(peak=db(np.abs(audio).max()), rms=db(np.sqrt(np.mean(audio**2))),
                low=energy(0, 250), mid=energy(250, 2000), high=energy(2000, 12001))

def piano_roll(midi, velocity=False):
    rows = []
    for track in midi.tracks[1:]:
        tick = 0
        starts = {}
        for m in track:
            tick += m.time
            if m.type == "note_on" and m.velocity:
                starts[m.note] = tick, m.velocity
            elif m.type in ("note_off", "note_on"):
                begin, strength = starts.pop(m.note)
                unit = 4 * midi.ticks_per_beat
                rows.append([3 if m.channel == 9 else m.channel, begin/unit,
                             (tick-begin)/unit, m.note] + ([strength] if velocity else []))
    return rows
