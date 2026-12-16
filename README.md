# FounderWord - AI videos, one startup word a day

One command in, one short 9:16 video out (1080x1920).

```
pip install -r requirements.txt
python make.py "runway"      # -> output/runway.mp4
```

## Pipeline
1. **Script**: `claude -p` writes a hook + one idea + payoff/CTA (offline template fallback).
2. **Voice**: edge-tts (free), per-line with word timings.
3. **Visuals**: Pexels portrait stock video per line (set `PEXELS_API_KEY`); without a key it renders generated colour cards.
4. **Captions**: word-timed, 3 words at a time, burned in with ffmpeg/libass.
5. **Music** (optional): drop a royalty-free `assets/music.mp3` and it mixes under the voice.

## Setup
- Python 3.11+. ffmpeg is bundled via `imageio-ffmpeg` (a system ffmpeg is used if present).
- Copy `.env.example` to `.env`, add your own free Pexels key. `.env` is gitignored.
- Optional: `claude` CLI on PATH for scripts.

## Daily schedule
`.github/workflows/daily.yml` can run `make.py` on a cron; see PLAN.md.
