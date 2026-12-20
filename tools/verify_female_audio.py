#!/usr/bin/env python3
"""Check the rebuilt Hanzi female deck against a reference git tree, decoding both."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import hashlib
import statistics
import subprocess

import numpy as np
from render_audio import ROOT, tasks


def decode(b):
    p = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "mp3", "-i", "pipe:0",
                        "-t", "20", "-ar", "24000", "-ac", "1", "-f", "f32le", "pipe:1"],
                       input=b, capture_output=True, check=True)
    return np.frombuffer(p.stdout, dtype="<f4")


def envelope(y):
    hop = 240
    return np.sqrt(np.mean(y[:len(y)//hop*hop].reshape(-1, hop)**2, axis=1))


def activity(y):
    z = envelope(y)
    inds = np.flatnonzero(z >= max(.001, .04*z.max()))
    return (inds[-1]-inds[0]+1)/100, max(np.diff(inds), default=0)/100


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", default="HEAD", help="Reference git tree")
    args = ap.parse_args()
    female = [(rel, groups) for voice, rel, _, groups in tasks() if voice == "female"]
    assert len(set(rel for rel, _ in female)) == len(female)

    def verify(item):
        rel, groups = item
        path = "audio/" + rel + ".mp3"
        a = (ROOT / path).read_bytes()
        b = subprocess.check_output(["git", "-C", str(ROOT), "show", f"{args.base}:{path}"])
        assert hashlib.sha256(a).digest() != hashlib.sha256(b).digest(), path
        x, y = decode(a), decode(b)
        assert len(x)/24000 > .45 and np.isfinite(x).all(), path
        peak = np.max(abs(x))
        assert .04 < peak < .98, (path, peak)
        assert np.max(abs(x[:960])) < .003 and np.max(abs(x[-2640:])) < .003, path
        count = sum(map(len, groups))
        new, gap = activity(x)
        old, _ = activity(y)
        if count == 1:
            assert new >= .43, (path, new)
            assert gap <= .17, (path, gap)
        return count, old, new

    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(verify, female))
    for count in range(1, 6):
        samples = [(old, new) for n, old, new in rows if count == n]
        if samples:
            print(count, "syllables:", len(samples), "tracks; median active span",
                  round(statistics.median(old for old, _ in samples), 2), "→",
                  round(statistics.median(new for _, new in samples), 2), "s")
    print(f"Verified all {len(rows)} female recordings: decodable, changed, quiet edges, no clipping")


if __name__ == "__main__":
    main()
