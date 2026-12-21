# Hanzi voice assets

Hanzi serves pre-rendered, same-origin MP3 files. It does not upload or synthesize
private entries on a server, and the built-in phrases work offline.

- Female: Kokoro v1.0 `zf_xiaoxiao`, explicit pinyin and classroom pace.
  For the December 20 source master, remove any detached synthetic onset
  with `python tools/clean_female_onsets.py --source /path/to/original-checkout`.
  Do not use its manually reviewed timestamps on a different render.
- Male: Qwen3-TTS 0.6B CustomVoice `Uncle_Fu`, selected for clear Mandarin.
  The approved standalone 是 / 十 and 我是老师 should not be resynthesized
  unless they are being explicitly reviewed again.
- Some male variants use [ZipVoice-Distill](https://huggingface.co/k2-fsa/ZipVoice) with only the approved synthetic teacher sentence as a reference. A few particles and polyphonic characters use checked same-voice contextual takes.
- Female coffee words and menus have their existing `coffee-v2` paths.
- The male model is [Qwen3-TTS, Apache-2.0](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice).
  The female model is [Kokoro-82M, Apache-2.0](https://huggingface.co/hexgrad/Kokoro-82M).
  Private reference recordings are not included in this repository.

Keep current MP3s as an input snapshot; render replacements to a fresh staging
directory. Verify the active clip inventory with `python tools/render_audio.py --check`;
this verifies paths, not pronunciation or that bytes changed. For a voice
refresh, compare the staging hashes against the old release and check audible
tones for short and long prompts before publishing. Only then rebuild the offline
manifest with `python tools/build_offline.py` and confirm the new pack plays both
voices while offline without clearing learner progress.

Run `python tools/render_male_audio.py --help` or
`python tools/render_female_audio.py --help` for renderer options. Male models
pinned for this release: `Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice` revision
`85e237c12c027371202489a0ec509ded67b5e4b5`, qwen-tts `0.1.1`, PyTorch CPU
`2.6.0` (bfloat16 capable CPU); Python and FFmpeg required. Short recordings
are cleaned and padded but are not pitch-shifted or time-stretched. A generated
male clip rejected by the quality checks is left absent in staging; rerender
it with a new seed and verify, rather than copying an outdated voice.

For the alternative male renderer, supply the pinned Sherpa ZipVoice-Distill
ONNX package and Vocos-24kHz vocoder, together with the approved synthetic
teacher sentence (not a contributed human reference). Confirm pronunciation and
check the resulting pitch contour rather than selecting on duration alone.
