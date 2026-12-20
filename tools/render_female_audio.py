#!/usr/bin/env python3
"""Regenerate the female Hanzi recordings at the learning tempo (all active decks)."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess

from render_audio import ROOT, tasks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--match", help="Regex for active female paths; defaults to all")
    args = parser.parse_args()
    chosen = [(rel, zh, groups) for voice, rel, zh, groups in tasks()
              if voice == "female" and (not args.match or re.search(args.match, rel))]
    if not chosen:
        parser.error("No female tracks selected")

    import numpy as np
    import onnxruntime as ort
    from kokoro_onnx import Kokoro
    from misaki.zh import ZHG2P

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = opts.inter_op_num_threads = 1
    engine = Kokoro.from_session(
        ort.InferenceSession(str(args.model_dir / "kokoro.onnx"), opts,
                             providers=["CPUExecutionProvider"]),
        str(args.model_dir / "voices.bin"),
    )

    def render(item):
        rel, zh, groups = item
        groups = [g.copy() for g in groups]
        flat = [(g, i) for g in groups for i in range(len(g))]
        for (g, i), (n, j) in zip(flat, flat[1:]):
            if g[i].endswith("3") and n[j].endswith("3"):
                g[i] = g[i][:-1] + "2"
        phonemes = " ".join("".join(ZHG2P.py2ipa(x) if re.fullmatch(r"[a-z]+[1-5]", x) else x
                                    for x in group) for group in groups).replace(chr(815), "")
        assert phonemes, item
        syllables = sum(map(len, groups))
        speed = .70 if syllables <= 2 else .76 if syllables <= 5 else .80
        if rel.endswith(("/word/shi4", "/word/bu4")):
            # Sentence-final phrasing removes detached bursts and preserves a clear fall.
            phonemes += "!"
            speed = .82
        elif rel.endswith("/word/shi2"):
            phonemes += ","
            speed = .53
        wave, sr = engine.create(phonemes, voice="zf_xiaoxiao", speed=speed,
                                 is_phonemes=True, trim=False)
        wave = np.asarray(wave, dtype=np.float32)
        assert np.isfinite(wave).all() and np.max(abs(wave)) > .01, item
        hop = sr // 100
        rms = np.sqrt(np.mean(wave[:len(wave)//hop*hop].reshape(-1, hop)**2, axis=1))
        hot = np.flatnonzero(rms >= max(.0015, .025 * np.max(rms)))
        runs = np.split(hot, np.flatnonzero(np.diff(hot) > 1) + 1)
        keep = [r for r in runs if len(r) >= 4]
        assert keep, item
        begin, end = int(keep[0][0]), int(keep[-1][-1]) + 1
        # Preserve neighbouring sh and other quiet consonants, not stray isolated clicks.
        for r in reversed(runs):
            if len(r) >= 2 and r[-1] < begin and begin-r[-1] <= 5:
                begin = int(r[0])
        for r in runs:
            if len(r) >= 2 and r[0] >= end and r[0]-end <= 5:
                end = int(r[-1])+1
        wave = wave[max(0, (begin-1)*hop):min(len(wave), (end+1)*hop)].copy()
        filters = ["highpass=f=65"]
        if syllables == 1 and len(wave)/sr < .60:
            filters.append(f"rubberband=tempo={max(.52, len(wave)/sr/.62):.5f}:transients=smooth:phase=independent:formant=preserved")
        cleaned = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-f", "f32le", "-ar", str(sr),
             "-ac", "1", "-i", "pipe:0", "-af", ",".join(filters), "-f", "f32le", "pipe:1"],
            input=wave.astype("<f4").tobytes(), capture_output=True, check=True).stdout
        wave = np.frombuffer(cleaned, dtype="<f4").copy()
        assert len(wave) > sr*.28, item
        for sl, opening in [(slice(None, sr//83), True), (slice(-sr//50, None), False)]:
            fade = .5 - .5*np.cos(np.linspace(0, np.pi, len(wave[sl])))
            wave[sl] *= fade if opening else fade[::-1]
        gain = min(.84/np.max(abs(wave)), .091/max(.001, np.sqrt(np.mean(wave**2))))
        wave = np.pad(wave*gain, (sr*65//1000, sr*155//1000)).astype("<f4")
        output = ROOT / "audio" / (rel + ".mp3")
        output.parent.mkdir(parents=True, exist_ok=True)
        temp = output.with_suffix(".tmp")
        subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr),
             "-ac", "1", "-i", "pipe:0", "-c:a", "libmp3lame", "-b:a", "48k", "-f", "mp3", str(temp)],
            input=wave.tobytes(), check=True)
        temp.replace(output)
        return rel, zh, round(len(wave)/sr, 2)

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for report in pool.map(render, chosen):
            print(*report, flush=True)


if __name__ == "__main__":
    main()
