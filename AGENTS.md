# Hanzi contributions

The published app is built directly from `main` on GitHub Pages.
Do not clear or rename existing `hanzi-v1-*` progress keys.

## Silent practice

The user requested removal of all pronunciation audio. Do not add playback, voice
controls, browser TTS, or audio to offline manifests, including for new vocabulary.
Existing recordings are historical assets only.

## Offline releases

Run `python tools/build_offline.py` after changing the app, and
`python tools/build_offline.py --check` before publishing. Commit the updated
`offline-release.json` with those changes. If new built-in writing characters
are missing, pass `--glyph-tar` with the official hanzi-writer-data 2.0.1 npm
tarball. Do not clear the saved offline pack on refresh; retain the old copy
until the replacement is complete. The glyph subset is under ARPHICPL.TXT.
