"""Render a bounded mono audition without touching the host audio thread."""
import numpy as np

RATE = 24000

def synth(midi):
    out = np.zeros(int(min(midi.length + .3, 60) * RATE))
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
        out[index:index+length] += signal * velocity/127 * np.minimum(1, (length/RATE-t)/.08)
    out[-480:] *= np.linspace(1, 0, min(len(out), 480))
    return (.32 * out / max(1., np.max(np.abs(out)))).astype("<f4")
