#!/usr/bin/env python3
"""Enumerate and check the recordings used by the Hanzi app."""
import argparse
import json
import re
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
VOICES = ("female", "male")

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
    parser.add_argument("--check", action="store_true", help="Check the complete published inventory")
    args = parser.parse_args()
    if not args.check:
        parser.error("Use --check; see tools/audio.md for voice-specific renderers")
    deck = list(tasks())
    missing = []
    for _, rel, zh, _ in deck:
        path = ROOT / "audio" / (rel + ".mp3")
        if not path.is_file() or path.stat().st_size < 512:
            missing.append((rel, zh))
    print(f"{len(deck) - len(missing)}/{len(deck)} audio files present")
    for rel, zh in missing:
        print(rel, zh)
    raise SystemExit(bool(missing))


if __name__ == "__main__":
    main()
