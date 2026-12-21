#!/usr/bin/env python3
"""Clean the released female tracks without changing the surviving pronunciation.

Pass a source checkout of the unmodified recordings. Write to this checkout's
active audio paths. Detached pre-consonant voicing is identified in the
decoded signal, not by using the same trim duration for all characters.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import re
import subprocess
from pathlib import Path

import numpy as np
from scipy.signal import correlate, find_peaks

from render_audio import ROOT, tasks
from verify_female_audio import decode

SR = 24_000
STEP = 120
# Boundaries checked separately in the original December 20 master. These
# longer artificial lead-ins need a wider search than the automatic pass.
MANUAL_MS = {
    "v3/female/word/shi2": 345,
    "v3/female/word/si4": 395,
}


def measure(y):
    window = 480
    frames = np.lib.stride_tricks.sliding_window_view(
        np.pad(y, (window//2, window//2)), window
    )[::STEP]
    rms = np.sqrt(np.mean(frames**2, axis=1))
    periodic = []
    for z in frames[:150]:
        z = z - np.mean(z)
        ac = correlate(z, z)[len(z)-1:]
        ac /= max(1e-8, ac[0])
        peaks, _ = find_peaks(ac[42:195])
        periodic.append(np.max(ac[peaks+42]) if len(peaks) else 0)
    return rms, np.array(periodic)


def find_boundary(y, initial, syllables):
    rms, periodic = measure(y)
    activity = np.flatnonzero(rms > max(.006, .04*rms.max()))
    assert len(activity)
    start = int(activity[0])
    boundary = max(0, start - 5)
    if not initial or not 8 <= start <= 30:
        return boundary, False
    sounding = rms[:len(periodic)] > max(.004, .028*rms.max())
    voiced = (periodic > .48) & sounding
    groups = np.flatnonzero(voiced)
    groups = np.split(groups, np.flatnonzero(np.diff(groups)>1)+1)
    first = next((r for r in groups if len(r)>=8 and start <= r[0] < start+10), None)
    if first is None or len(first)>47:
        return boundary, False
    end = int(first[-1])
    if end >= start+58:
        return boundary, False
    next_run = next((r for r in groups if len(r)>=8 and 5 <= r[0]-end <= 37), None)
    if next_run is None:
        return boundary, False
    resume = int(next_run[0])
    if resume > start+80 or np.sum(voiced[end+1:resume]) > max(3,(resume-end)*.30):
        return boundary, False
    if syllables==1 and len(y)-resume*STEP<9000 and sum(sounding[resume:])<25:
        return boundary, False
    # On a plain stop, choose the quiet closure before its release. For
    # fricatives or aspirated initials, keep their full unvoiced attack.
    if initial in {"b","d","g"}:
        boundary = end+1+int(np.argmin(rms[end+1:resume]))
    else:
        boundary = end+1
    return boundary, True


def master(y, boundary, artifact):
    # A little silent headroom prevents a transient when the device starts
    # the audio. Fade very briefly on exposed consonant attacks.
    body = y[boundary*STEP:].copy()
    fade_len = round(SR*(.008 if artifact else .020))
    body[:fade_len] *= .5-.5*np.cos(np.linspace(0,np.pi,fade_len))
    return np.pad(body, (SR*115//1000, 0)).astype("<f4")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=8)
    args = ap.parse_args()
    source = args.source.resolve()
    if source == ROOT:
        ap.error("Use an independent copy of the original audio")
    chosen = [(r,g) for v,r,_,g in tasks() if v=="female"]

    def one(pair):
        rel, groups = pair
        stem = "audio/"+rel+".mp3"
        y = decode((source/stem).read_bytes())
        phoneme = re.match(r"^(zh|ch|sh|[bpfdtgkhzcsjqx])", groups[0][0])
        boundary, artifact = find_boundary(
            y, phoneme.group(1) if phoneme else None, sum(map(len,groups))
        )
        if rel in MANUAL_MS:
            boundary, artifact = MANUAL_MS[rel]//5, True
        x = master(y,boundary,artifact)
        assert len(x) > .4*SR and np.isfinite(x).all()
        output = ROOT/stem
        tmp = output.with_suffix(".tmp")
        subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-f","f32le",
                        "-ar",str(SR),"-ac","1","-i","pipe:0","-c:a","libmp3lame",
                        "-q:a","3","-f","mp3",str(tmp)],input=x.tobytes(),check=True)
        tmp.replace(output)
        decoded = decode(output.read_bytes())
        assert np.max(abs(decoded))<.99 and np.max(abs(decoded[:SR//10]))<.004, rel
        # The tone curve and syllables after the boundary must stay in place.
        # Compare time-aligned PCM, excluding encoder delay and the fade.
        candidates=[]
        for delay in range(0,1200,24):
            a=x[4000:len(x)-1000]
            b=decoded[4000+delay:len(x)-1000+delay]
            if len(a)==len(b):
                candidates.append(np.corrcoef(a,b)[0,1])
        assert max(candidates)>.83, (rel,max(candidates))
        return rel,boundary*5,artifact,max(candidates)

    with ThreadPoolExecutor(args.jobs) as pool:
        rows=list(pool.map(one,chosen))
    for rel,ms,cut,corr in rows:
        if cut:
            print(f"{rel}: isolated lead-in removed at {ms} ms ({corr:.3f})")
    print(f"{len(rows)} female tracks mastered; {sum(r[2] for r in rows)} with a detached lead-in removed")
    print(f"Lowest tail correlation: {min(r[3] for r in rows):.4f}")


if __name__=="__main__":
    main()
