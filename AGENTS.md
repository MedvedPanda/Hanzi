# Hanzi contributions

The published app is built directly from `main` on GitHub Pages.
Do not clear or rename existing `hanzi-v1-*` progress keys.

## Audio for new vocabulary

Whenever adding built-in words, phrases, or drinks, include both voice recordings
in the same update. Use explicit accented pinyin with spaces between syllables.
See [tools/audio.md](tools/audio.md). Run `python tools/render_audio.py --check`
before publishing. Do not replace missing approved recordings with browser TTS or
random web clips. For menu edits keep the existing track IDs stable: append new
drinks, or move/regenerate the assets when changing the order.
