"""Bounded local acoustic descriptors, not an emotion or identity classifier."""
import math
import os
import re

RATE = 16000
FRAME = 640


def enabled():
    return os.getenv("ZOEOS_SPEECH_PROSODY", "0") == "1"


def analyse(pcm, text=""):
    import numpy as np
    if not isinstance(pcm, bytes) or len(pcm) % 2 or not 2*FRAME <= len(pcm) <= 2*RATE*60:
        raise ValueError("invalid_prosody_pcm")
    x = np.frombuffer(pcm, dtype="<i2").astype(np.float64)/32768
    frames = x[:len(x)//FRAME*FRAME].reshape(-1,FRAME)
    rms = np.sqrt(np.mean(frames**2, axis=1))
    active = rms >= .012
    indices = np.flatnonzero(active)
    duration = len(x)/RATE
    pitches = []
    for f in frames[active]:
        f = f - f.mean()
        corr = np.fft.irfft(abs(np.fft.rfft(f, 2048))**2, 2048)[:FRAME]
        energy = np.r_[0., np.cumsum(f*f)]
        lags = np.arange(40, 268)
        denom = np.sqrt(energy[FRAME-lags]*(energy[FRAME]-energy[lags]))
        values = corr[lags]/np.maximum(denom, 1e-12)
        peaks = np.flatnonzero((values[1:-1]>values[:-2]) & (values[1:-1]>=values[2:]))+1
        if len(peaks):
            best = float(values[peaks].max())
            candidates = peaks[values[peaks]>=max(.75,best*.92)]
            if len(candidates):
                pitches.append(RATE/float(lags[candidates[0]]))
    pauses = 0
    if len(indices):
        pauses = int(np.sum(np.diff(indices)-1 >= 5))
    words = len(re.findall(r"\b[\w]+(?:['’][\w]+)*\b", text)) if isinstance(text,str) else 0
    output = {"duration_s":round(duration,3),"active_fraction":round(float(active.mean()),3),
              "rms_dbfs":round(20*math.log10(max(float(np.sqrt(np.mean(x*x))),1e-6)),1),
              "pause_count":pauses,"words_per_min":round(words*60/duration,1) if words else None,
              "pitch_hz":None,"pitch_spread_hz":None}
    if len(pitches)>=5 and len(pitches)>=len(indices)*.35:
        output["pitch_hz"]=round(float(np.median(pitches)),1)
        output["pitch_spread_hz"]=round(float(np.percentile(pitches,90)-np.percentile(pitches,10)),1)
    return output


def validated(value):
    """Client-carried descriptors are untrusted; discard malformed data."""
    bounds={"duration_s":(.04,4.01),"active_fraction":(0,1),"rms_dbfs":(-120,0),
            "pause_count":(0,20),"words_per_min":(0,1000),"pitch_hz":(59,400),"pitch_spread_hz":(0,341)}
    if not isinstance(value,dict) or set(value)!=set(bounds):
        return None
    clean={}
    for key,(lo,hi) in bounds.items():
        v=value[key]
        if v is None and key in {"words_per_min","pitch_hz","pitch_spread_hz"}:
            clean[key]=None
            continue
        if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:
            return None
        clean[key]=round(v,3)
    if (clean["pitch_hz"] is None)!=(clean["pitch_spread_hz"] is None):
        return None
    return clean
