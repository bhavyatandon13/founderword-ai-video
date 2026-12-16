# Plan of Action (Build-a-thon, deadline 3:25 PM)

**Niche:** one startup word a day, for first-time founders. **Page:** FounderWord (rename if you like).

## Done means (from the brief)
1. Pipeline in a GitHub repo: topic in, finished short video out, one command.
2. One video posted on a real public page (Reels / Shorts).
3. Final MP4 committed in `output/`.
4. Repo shared with `bansalparth` (public is fine).

## Judging weights
Niche/identity 15, Story 20, Visual craft 25, Voice/audio 15, Automation 25.

## Timeline
| Time | Goal |
|------|------|
| 2:22-2:45 | Script (claude -p) + voice (edge-tts) working, audible |
| 2:45-3:05 | First full ugly video: Pexels clips + ffmpeg + burned captions, 1080x1920 |
| 3:05-3:15 | Create page, post video, commit MP4 to output/, push, fill portal form |
| 3:15-3:25 | Polish, update submission. Portal closes 3:25 sharp |
| Stretch | Background music (royalty-free only), GitHub Actions daily schedule |

## Pipeline
`python make.py "word"` -> script.json -> voice.mp3 + word timings -> Pexels clips -> ffmpeg stitch 1080x1920 -> burned captions -> output/<word>.mp4

## Script structure (Story = 20 pts)
Hook in first 2s -> one idea -> payoff / "follow for tomorrow's word".

## Rules to remember
No API keys in repo (.env is gitignored). Free tiers only. No copyrighted music. Submit early, update often.
