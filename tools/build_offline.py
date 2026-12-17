#!/usr/bin/env python3
"""Build the verified Hanzi offline release manifest; optionally refresh glyph data."""
import argparse
import hashlib
import json
import re
import tarfile
from pathlib import Path

from render_audio import ROOT, INITIAL, PHRASES, COFFEE, tasks

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--glyph-tar", type=Path, help="hanzi-writer-data 2.0.1 npm tarball")
parser.add_argument("--check", action="store_true")
args = parser.parse_args()
chars = sorted(set(re.findall(r"[\u3400-\u9fff]", "".join(
    [row[0] for row in INITIAL + PHRASES] + list(COFFEE)))))
glyph_path = ROOT / "offline-glyphs.json"
if args.glyph_tar:
    with tarfile.open(args.glyph_tar, "r:gz") as tar:
        glyphs = {c: json.load(tar.extractfile(f"package/{c}.json")) for c in chars}
        license_bytes = tar.extractfile("package/ARPHICPL.TXT").read()
    glyph_path.write_text(json.dumps({
        "_notice": "Unmodified glyph entries selected from hanzi-writer-data 2.0.1 (Make Me A Hanzi / Arphic). See ARPHICPL.TXT.",
        "glyphs": glyphs,
    }, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf8")
    (ROOT / "ARPHICPL.TXT").write_bytes(license_bytes)
glyphs = json.loads(glyph_path.read_text(encoding="utf8"))["glyphs"]
missing = set(chars) - set(glyphs)
assert not missing, f"Rebuild glyph bundle: missing {sorted(missing)}"
assert all(glyphs[c]["medians"] and len(glyphs[c]["medians"]) == len(glyphs[c]["strokes"]) for c in chars)
paths = ["index.html", "offline-glyphs.json", "ARPHICPL.TXT"]
paths += sorted({f"audio/{rel}.mp3" for _, rel, *_ in tasks()})
files = []
for path in paths:
    data = (ROOT / path).read_bytes()
    assert data, path
    files.append([path, hashlib.sha256(data).hexdigest(), len(data)])
encoded = json.dumps(files, separators=(",", ":"))
version = hashlib.sha256(encoded.encode()).hexdigest()[:24]
manifest = json.dumps({"version": version, "files": files}, separators=(",", ":")) + "\n"
out = ROOT / "offline-release.json"
if args.check:
    assert out.read_text(encoding="utf8") == manifest, "Run python tools/build_offline.py"
else:
    out.write_text(manifest, encoding="utf8")
print(f"{version}: {len(chars)} glyphs; {len(files)} assets; {sum(f[2] for f in files):,} bytes")
