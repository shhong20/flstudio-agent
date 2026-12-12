"""Integrated loudness, oversampled peak and heuristic reference features."""
import math
import numpy as np
import pyloudnorm as pyln
from scipy.signal import resample_poly, find_peaks, correlate

def loudness(x, rate):
    if len(x) < .4*rate:
        return None
    with np.errstate(divide="ignore",invalid="ignore"):
        level=pyln.Meter(rate).integrated_loudness(x.astype(float))
    return round(float(level),2) if np.isfinite(level) else None

def peak(x):
    highest=0.
    for channel in x.T:
        highest=max(highest,float(abs(resample_poly(channel,4,1,window=("kaiser",8.6))).max()))
    return 20*math.log10(max(highest,1e-10))

def finish(x,rate,target=-14):
    x=x.astype(float)-np.mean(x,axis=0)
    level=loudness(x,rate)
    if level is None:
        raise ValueError("Signal too short or too quiet to measure LUFS")
    gain=min(12.,target-level,-1.2-peak(x))
    return x*10**(gain/20)

NAMES="C C# D D# E F F# G G# A A# B".split()

def features(x,rate):
    if len(x)<rate*2:
        return "Insufficient reference duration"
    g=math.gcd(rate,12000)
    audio=resample_poly(x[:,np.argmax(np.mean(x*x,axis=0))],12000//g,rate//g)
    def frames(n,hop):
        view=np.lib.stride_tricks.sliding_window_view(audio,n)[::hop]
        return abs(np.fft.rfft(view*np.hanning(n)))
    mag=frames(1024,120)
    flux=np.maximum(np.diff(np.log1p(mag),axis=0),0).sum(axis=1)
    flux-=flux.mean()
    ac=correlate(flux,flux,method="fft")[len(flux)-1:]
    lag=32+int(np.argmax(ac[32:101]))
    bpm=str(round(6000/lag)) if ac[lag]>.2*max(ac[0],1e-10) else "?"
    mag=frames(8192,1200)
    freq=np.fft.rfftfreq(8192,1/12000)
    chroma=np.zeros((len(mag),12))
    for i,row in enumerate(mag):
        bins=find_peaks(row,height=row.max()*.1)[0]
        bins=bins[(freq[bins]>55)&(freq[bins]<1800)]
        for b in bins:
            chroma[i,round(69+12*np.log2(freq[b]/440))%12]+=row[b]
    chroma/=np.maximum(chroma.sum(axis=1,keepdims=True),1e-10)
    profiles=[np.array(a) for a in (
        [6.35,2.23,3.48,2.33,4.38,4.09,2.52,5.19,2.39,3.66,2.29,2.88],
        [6.33,2.68,3.52,5.38,2.60,3.53,2.54,4.75,3.98,2.69,3.34,3.17])]
    avg=chroma.mean(axis=0)
    scores=[]
    for r,root in enumerate(NAMES):
        for j,profile in enumerate(profiles):
            score=np.dot(avg-avg.mean(),np.roll(profile-profile.mean(),r))
            norm=np.linalg.norm(avg-avg.mean())*np.linalg.norm(profile-profile.mean())
            scores.append((score/max(norm,1e-9),root+(" minor" if j else " major")))
    best,key=max(scores)
    if best<.45 or (avg>.05).sum()<3:
        key="?"
    chords=[]
    for i in range(0,len(chroma),10):
        c=chroma[i:i+10].mean(axis=0)
        candidates=[]
        for r,name in enumerate(NAMES):
            for third,suffix in ((4,""),(3,"m")):
                triad=c[[r,(r+third)%12,(r+7)%12]]
                if triad.min()>.06:
                    candidates.append((triad.sum(),name+suffix))
        strength,label=max(candidates,default=(0,"?"))
        label=label if strength>.56 else "?"
        if not chords or chords[-1]!=label:
            chords.append(label)
    return f"~{bpm} BPM | {key} | "+ " / ".join(chords)
