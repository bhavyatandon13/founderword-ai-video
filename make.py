#!/usr/bin/env python3
"""FounderWord: one command in, one 9:16 short video out.

    python make.py "runway"

Pipeline: topic -> script (claude -p, with offline fallback) -> voice (edge-tts)
-> visuals (Pexels stock video, or generated cards if no key) -> burned captions
-> output/<topic>.mp4
"""
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import edge_tts
import imageio_ffmpeg
import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROOT = Path(__file__).parent
WORK = ROOT / "work"
OUT = ROOT / "output"
FFMPEG = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
VOICE = os.getenv("TTS_VOICE", "en-US-AndrewNeural")
W, H, FPS = 1080, 1920, 30
PEXELS_KEY = os.getenv("PEXELS_API_KEY", "")
MUSIC = ROOT / "assets" / "music.mp3"  # optional, royalty-free only
TOPIC = ""
TITLE = ""
PAGE_NAME = os.getenv("PAGE_NAME", "FOUNDERWORD")
TAGLINE = os.getenv("TAGLINE", "WORD OF THE DAY")
PALETTE = ["0x1b1b3a", "0x693668", "0xa74482", "0x0f3d3e", "0x2d4a7a"]


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"command failed: {' '.join(map(str, cmd[:4]))}...\n{r.stderr[-1500:]}")
    return r.stderr


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "video"


# ---------- 1. script ----------
PROMPT = """You write 25-second vertical video scripts for a page called FounderWord:
one startup word a day, explained for first-time founders.
Word: "{topic}"
Return ONLY JSON: {{"lines":[{{"text":"...","search":"..."}}]}}
Rules: 5 or 6 lines. Line 1 is a hook (max 9 words) that stops the scroll, e.g. a
surprising claim or question. Lines 2-4 explain ONE idea in plain English with one
concrete example. Last line is a payoff, then "Follow for tomorrow's word." Each line
max 14 words, no emojis. "search" = 2-3 word stock-video query for that line,
literal and visual (e.g. "coffee shop owner")."""


def make_script(topic):
    f = ROOT / "scripts" / f"{slug(topic)}.json"  # hand-approved script wins
    if f.exists():
        d = json.loads(f.read_text(encoding="utf-8"))
        global TITLE
        TITLE = d.get("title", TITLE)
        return d["lines"]
    try:
        r = subprocess.run([shutil.which("claude") or "claude", "-p"], input=PROMPT.format(topic=topic),
                           capture_output=True, text=True, timeout=120, encoding="utf-8")
        m = re.search(r"\{.*\}", r.stdout, re.S)
        data = json.loads(m.group(0))
        assert 3 <= len(data["lines"]) <= 8
        return data["lines"]
    except Exception as e:  # keep pipeline alive offline
        print(f"[script] claude -p failed ({e}); using template")
        return [
            {"text": f"Do you know what {topic} means?", "search": "startup office"},
            {"text": f"{topic.capitalize()} is a word founders use every single day.", "search": "founder laptop"},
            {"text": "Learn it once and every pitch meeting makes more sense.", "search": "business meeting"},
            {"text": "Follow for tomorrow's word.", "search": "city skyline"},
        ]


# ---------- 2. voice ----------
def duration(path):
    err = run([FFMPEG, "-i", str(path)]) if False else subprocess.run(
        [FFMPEG, "-i", str(path)], capture_output=True, text=True).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


async def tts(text, mp3):
    words = []
    comm = edge_tts.Communicate(text, VOICE, rate="+8%", boundary="WordBoundary")
    with open(mp3, "wb") as f:
        async for ch in comm.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append((ch["text"], ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7))
    return words


def make_voice(lines):
    """Returns (wav path, scenes) where scene = dict(start, end, words)."""
    wavs, scenes, t = [], [], 0.0
    for i, ln in enumerate(lines):
        mp3, wav = WORK / f"v{i}.mp3", WORK / f"v{i}.wav"
        words = asyncio.run(tts(ln["text"], mp3))
        if not words:  # no boundaries: spread evenly
            words = [(w, 0, 0) for w in ln["text"].split()]
        run([FFMPEG, "-y", "-i", mp3, "-ar", "44100", "-ac", "1", wav])
        d = duration(wav) + 0.25  # small gap between lines
        run([FFMPEG, "-y", "-i", wav, "-af", "apad=pad_dur=0.25", "-t", f"{d:.3f}", WORK / f"p{i}.wav"])
        wavs.append(WORK / f"p{i}.wav")
        scenes.append({"start": t, "end": t + d,
                       "words": [(w, t + a, t + b) for w, a, b in words], "search": ln["search"]})
        t += d
    lst = WORK / "audio.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in wavs))
    run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", "audio.txt", "-c", "copy", "voice.wav"], cwd=WORK)
    return WORK / "voice.wav", scenes


# ---------- 3. visuals ----------
def fetch_pexels(query, i):
    if not PEXELS_KEY:
        return None
    try:
        r = requests.get("https://api.pexels.com/videos/search", timeout=20,
                         headers={"Authorization": PEXELS_KEY},
                         params={"query": query, "orientation": "portrait", "per_page": 5, "size": "medium"})
        for v in r.json().get("videos", []):
            files = [f for f in v["video_files"] if f.get("width") and f["width"] >= 540 and f["height"] > f["width"]]
            if files:
                f = min(files, key=lambda f: abs(f["width"] - 1080))
                dst = WORK / f"clip{i}_src.mp4"
                dst.write_bytes(requests.get(f["link"], timeout=60).content)
                return dst
    except Exception as e:
        print(f"[pexels] {query}: {e}")
    return None


def make_scene_clip(i, sc):
    dur = sc["end"] - sc["start"]
    out = WORK / f"scene{i}.mp4"
    scene_name = f"scene{i}.mp4"
    src = fetch_pexels(sc["search"], i)
    vf_fit = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1"
    enc = ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]
    if src:
        # slow push-in for motion, darken slightly so captions pop
        vf = vf_fit + f",eq=brightness=-0.08,zoompan=z='min(zoom+0.0006,1.12)':d=1:s={W}x{H}:fps={FPS}"
        run([FFMPEG, "-y", "-stream_loop", "-1", "-i", src, "-t", f"{dur:.3f}", "-vf", vf, *enc, out])
    else:
        c = PALETTE[i % len(PALETTE)]
        for f in ("ariblk.ttf",):
            if (Path("C:/Windows/Fonts") / f).exists():
                shutil.copy(Path("C:/Windows/Fonts") / f, WORK / f)
        word = re.sub(r"[^A-Za-z0-9 =]", "", TITLE or TOPIC).upper()
        fs = min(150, int(940 / (0.78 * max(len(word), 1))))
        dt = "fontfile=ariblk.ttf:fontcolor=white:x=(w-text_w)/2"
        vf = (f"format=yuv420p,vignette=PI/4,"
              f"drawtext={dt}:text='{PAGE_NAME}':fontsize=54:y=130:alpha=0.85,"
              f"drawtext={dt}:text='{TAGLINE}':fontsize=40:y=210:alpha=0.6,"
              f"drawtext={dt}:text='{word}':fontsize={fs}:y=560:shadowx=6:shadowy=6,"
              f"drawbox=x=90:y=760:w='(iw-180)*min(t/{dur:.2f}\\,1)':h=14:color=0xffd166@0.95:t=fill")
        run([FFMPEG, "-y", "-f", "lavfi", "-i", f"color=c={c}:s={W}x{H}:r={FPS}", "-t", f"{dur:.3f}",
             "-vf", vf, *enc, scene_name], cwd=WORK)
    return out


# ---------- 4. captions ----------
def ts(t):
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def make_ass(scenes):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Cap,Arial Black,96,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,9,3,5,60,60,0,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    ev = []
    for sc in scenes:
        words = sc["words"]
        for k in range(0, len(words), 3):  # 3 words per caption, big and fast
            grp = words[k:k + 3]
            start = grp[0][1]
            end = words[k + 3][1] if k + 3 < len(words) else sc["end"] - 0.05
            txt = " ".join(w for w, _, _ in grp).upper()
            ev.append(f"Dialogue: 0,{ts(start)},{ts(end)},Cap,,0,0,0,,{{\\an5\\pos({W//2},{int(H*0.62)})}}{txt}")
    (WORK / "captions.ass").write_text(head + "\n".join(ev), encoding="utf-8")


# ---------- 5. assemble ----------
def assemble(topic, voice, n, total):
    lst = WORK / "scenes.txt"
    lst.write_text("".join(f"file 'scene{i}.mp4'\n" for i in range(n)))
    run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", "scenes.txt", "-c", "copy", "silent.mp4"], cwd=WORK)
    out = OUT / f"{slug(topic)}.mp4"
    OUT.mkdir(exist_ok=True)
    for f in ("ariblk.ttf", "impact.ttf"):  # font next to the .ass so libass finds it
        src = Path("C:/Windows/Fonts") / f
        if src.exists():
            shutil.copy(src, WORK / f)
    vf = "subtitles=captions.ass:fontsdir=."
    cmd = [FFMPEG, "-y", "-i", "silent.mp4", "-i", "voice.wav"]
    if MUSIC.exists():
        cmd += ["-stream_loop", "-1", "-i", str(MUSIC)]
        af = "[2:a]volume=0.12[m];[1:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]"
    else:
        af = "[1:a]anull[a]"
    cmd += ["-filter_complex", f"[0:v]{vf}[v];{af}", "-map", "[v]", "-map", "[a]",
            "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]
    run(cmd, cwd=WORK)
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit('usage: python make.py "topic word"')
    topic = " ".join(sys.argv[1:])
    global TOPIC
    TOPIC = topic
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(exist_ok=True)
    print(f"[1/5] script for '{topic}'")
    lines = make_script(topic)
    for ln in lines:
        print("   ", ln["text"])
    print("[2/5] voice")
    voice, scenes = make_voice(lines)
    print("[3/5] visuals" + ("" if PEXELS_KEY else " (no PEXELS_API_KEY: generated cards)"))
    for i, sc in enumerate(scenes):
        make_scene_clip(i, sc)
    print("[4/5] captions")
    make_ass(scenes)
    print("[5/5] render")
    out = assemble(topic, voice, len(scenes), scenes[-1]["end"])
    print(f"done: {out}")


if __name__ == "__main__":
    main()
