#!/usr/bin/env python3
"""Render missing Hanzi audio with the voices used by the published app."""
import argparse
import concurrent.futures
import json
import re
import subprocess
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "index.html").read_text(encoding="utf8")
DECODE = json.JSONDecoder().raw_decode
INITIAL = DECODE(SOURCE.split("const initial=", 1)[1].lstrip())[0]
SENTENCES = DECODE(SOURCE.split("const sentenceDeck=", 1)[1].lstrip())[0]
PHRASES = DECODE(SOURCE.split("const phrases=", 1)[1].lstrip())[0]
LEXICON = DECODE(SOURCE.split("const lexicon=", 1)[1].lstrip())[0]
COFFEE = DECODE(SOURCE.split("const coffeeWords=new Set(", 1)[1].lstrip())[0]
DRINKS = DECODE(SOURCE.split("const drinks=(", 1)[1].lstrip())[0]
TONE = {"\u0304": 1, "\u0301": 2, "\u030c": 3, "\u0300": 4}
VOICES = {"female": "zf_xiaoxiao", "male": "zm_yunxi"}

def pinyin_key(p, fallback=None):
    out = []
    for s in re.split(r"[\s·'’\-]+", p.lower().strip()):
        raw = unicodedata.normalize("NFD", s).replace("u\u0308", "v").replace("u:", "v")
        digits = re.fullmatch(r"([a-z]+)([0-5])", raw)
        if digits:
            out.append(digits[1] + ("5" if digits[2] == "0" else digits[2]))
            continue
        reading = "".join(x for x in raw if x not in TONE)
        assert re.fullmatch(r"[a-z]+", reading), (p, reading)
        number = next((TONE[x] for x in raw if x in TONE), fallback or 5)
        out.append(reading + str(number))
    return "".join(out)

digits = lambda key: re.findall(r"[a-z]+[1-5]", key)
special = {
    "SOE": ["ˌɛsˌoʊˈi"], "Dirty": ["dˈɜɹɾi"],
    "330ml": digits("san1bai3san1shi2hao2sheng1"), "500ml": digits("wu3bai3hao2sheng1"),
}

def tasks():
    coffee_keys = {LEXICON[w][2] for w in COFFEE}
    entries = {pinyin_key(p, t): zh for zh, p, _, t, *_ in INITIAL if p}
    entries.update({k: zh for zh, _, _, k in PHRASES})
    entries.update({LEXICON[w][2]: w for w in COFFEE})
    for voice in VOICES:
        for key, zh in entries.items():
            rel = (f"coffee-v2/word/{key}" if voice == "female" and key in coffee_keys
                   else f"v3/{voice}/word/{key}")
            yield voice, rel, zh, [digits(key)]
        for i, group in enumerate(SENTENCES, 1):
            for j, (_, zh, pinyin, _) in enumerate(group, 1):
                yield voice, f"v3/{voice}/sentence/{i}-{j}", zh, [digits(pinyin_key(pinyin))]
        for i, (zh, _, parts) in enumerate(DRINKS, 1):
            rel = (f"coffee-v2/menu/{i:02d}" if voice == "female" else f"v3/male/menu/{i:02d}")
            yield voice, rel, zh, [digits(LEXICON[w][2]) if LEXICON[w][2] else special[w] for w in parts]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    all_tasks = list(tasks())
    path = lambda rel: ROOT / "audio" / (rel + ".mp3")
    missing = [x for x in all_tasks if not path(x[1]).is_file()]
    if args.check or not missing:
        print(f"{len(all_tasks) - len(missing)}/{len(all_tasks)} audio files present")
        for x in missing:
            print(x[1], x[2])
        raise SystemExit(bool(missing))
    if not args.model_dir:
        parser.error("--model-dir is required to render missing files")
    import numpy as np
    import onnxruntime as ort
    from kokoro_onnx import Kokoro
    from misaki.zh import ZHG2P

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = opts.inter_op_num_threads = 1
    engine = Kokoro.from_session(
        ort.InferenceSession(str(args.model_dir / "kokoro.onnx"), opts, providers=["CPUExecutionProvider"]),
        str(args.model_dir / "voices.bin"),
    )
    def render(item):
        voice, rel, zh, groups = item
        groups = [g.copy() for g in groups]
        flat = [(g, i) for g in groups for i in range(len(g))]
        for (g, i), (n, j) in zip(flat, flat[1:]):
            if g[i].endswith("3") and n[j].endswith("3"):
                g[i] = g[i][:-1] + "2"
        phonemes = " ".join("".join(ZHG2P.py2ipa(x) if re.fullmatch(r"[a-z]+[1-5]", x) else x
                                    for x in group) for group in groups).replace(chr(815), "")
        assert phonemes, item
        wave, sr = engine.create(phonemes, voice=VOICES[voice], speed=0.93, is_phonemes=True, trim=False)
        wave = np.asarray(wave, dtype=np.float32)
        assert np.isfinite(wave).all() and np.max(abs(wave)) > .01, item
        active = np.flatnonzero(abs(wave) > .001)
        wave = wave[max(0, active[0]-sr//50):min(len(wave), active[-1]+1+sr//32)].copy()
        n = sr//250
        fade = np.linspace(0, 1, n)
        wave[:n] *= fade
        wave[-n:] *= fade[::-1]
        gain = min(.82/np.max(abs(wave)), .105/max(.001, np.sqrt(np.mean(wave**2))))
        wave = np.pad(wave*gain, (sr//28, sr//9)).astype("<f4")
        output = path(rel)
        output.parent.mkdir(parents=True, exist_ok=True)
        temp = output.with_suffix(".tmp")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "f32le",
                        "-ar", str(sr), "-ac", "1", "-i", "pipe:0", "-c:a", "libmp3lame",
                        "-b:a", "40k", "-f", "mp3", str(temp)], input=wave.tobytes(), check=True)
        temp.replace(output)
        return rel, zh, round(len(wave)/sr, 2)

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for report in pool.map(render, missing):
            print(*report, flush=True)

if __name__ == "__main__":
    main()
