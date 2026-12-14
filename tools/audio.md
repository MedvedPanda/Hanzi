# Hanzi voice assets

Female: Kokoro v1.0 `zf_xiaoxiao`. Male: Kokoro v1.0 `zm_yunxi`.
Both use speed 0.93, explicit Mandarin pinyin via Misaki, and normalized mono
24 kHz 40 kb/s MP3 clips. The approved original female Coffee clips are reused
unchanged. No model or external audio service is loaded in the browser.

Set up Python, FFmpeg and the model once:
```sh
python -m pip install 'kokoro-onnx==0.6.1' 'misaki[zh]==0.9.4'
mkdir -p /tmp/hanzi-model
base=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
curl -fL "$base/kokoro-v1.0.int8.onnx" -o /tmp/hanzi-model/kokoro.onnx
curl -fL "$base/voices-v1.0.bin" -o /tmp/hanzi-model/voices.bin
python tools/render_audio.py --model-dir /tmp/hanzi-model
python tools/render_audio.py --check
```

The renderer creates missing recordings only. If a published recording's text or
pronunciation changes, regenerate its corresponding MP3; when editing a menu
item also check its segmentation in `lexicon` and `drinks`. Preview in the app
before publishing. [Model and license](https://huggingface.co/hexgrad/Kokoro-82M).

Private browser-only entries can reuse a recording with the same pinyin and tone.
Otherwise the app can use a visibly labeled, installed Mandarin system voice when
the browser exposes one. It never sends those entries to a speech service.
