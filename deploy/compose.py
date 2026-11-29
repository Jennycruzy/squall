"""Builds the demo video from real recordings: one voiceover line per cue, burned captions, no music.
Usage: python compose.py cues.json out.mp4   (run with the Kokoro venv; needs ffmpeg with libass)

cues.json: {"sources": {"live": "...webm", "desktop": "...webm", "phone": "...webm"},
            "cues": [{"key": "c1", "text": "...", "src": "live", "start": 12.0, "speed": 1, "label": ""}, ...]}
A cue's clip is taken from its source at `start`, played at `speed` (labelled on screen when not 1x),
and lasts as long as its voiceover plus 0.5 s.
"""
import json
import os
import subprocess
import sys

import soundfile as sf

W, H, FPS = 1280, 720, 30
KOKORO = os.environ.get("SQUALL_TTS_DIR", "tts")  # folder with kokoro-v1.0.onnx and voices-v1.0.bin


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"FAILED: {' '.join(cmd)[:300]}\n{r.stderr[-1500:]}")
    return r


def ts(t):
    h, m = int(t // 3600), int(t % 3600 // 60)
    return f"{h}:{m:02d}:{t % 60:05.2f}"


def wrap(text, n=64):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    return lines


def main(cfg_path, out):
    cfg = json.load(open(cfg_path))
    work = os.path.join(os.path.dirname(os.path.abspath(out)), "build")
    os.makedirs(work, exist_ok=True)
    from kokoro_onnx import Kokoro
    k = Kokoro(f"{KOKORO}/kokoro-v1.0.onnx", f"{KOKORO}/voices-v1.0.bin")
    segs, events, t = [], [], 0.0
    for i, c in enumerate(cfg["cues"]):
        wav = os.path.join(work, f"{c['key']}.wav")
        audio, rate = k.create(c.get("say", c["text"]), voice=cfg.get("voice", "af_heart"), speed=cfg.get("speed", 1.05), lang="en-us")
        sf.write(wav, audio, rate)
        dur = len(audio) / rate + 0.5
        src = cfg["sources"][c["src"]]
        sp = float(c.get("speed", 1))
        seg = os.path.join(work, f"{c['key']}.mp4")
        if c["src"] == "phone":
            vf = f"setpts=PTS/{sp},scale=-2:{H},pad={W}:{H}:(ow-iw)/2:0:color=0x141518,fps={FPS}"
        else:
            vf = f"setpts=PTS/{sp},scale={W}:{H},fps={FPS}"
        run(["ffmpeg", "-y", "-ss", str(c.get("start", 0)), "-t", str(dur * sp + 1), "-i", src, "-i", wav,
             "-filter_complex", f"[0:v]{vf},trim=0:{dur:.3f},setpts=PTS-STARTPTS[v];[1:a]apad=whole_dur={dur:.3f}[a]",
             "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-ar", "48000", "-ac", "2", "-t", f"{dur:.3f}", seg])
        probe = run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=nb_read_frames", "-count_frames",
                     "-of", "csv=p=0", seg]).stdout.strip()
        if not probe or int(probe.split(",")[0] or 0) < FPS:
            raise SystemExit(f"cue {c['key']}: clip has no video (source too short at start {c.get('start', 0)}?)")
        segs.append(seg)
        lines = wrap(c["text"])
        per = dur / max(1, (len(lines) + 1) // 2)
        for j in range(0, len(lines), 2):
            a = t + (j // 2) * per
            events.append(f"Dialogue: 0,{ts(a)},{ts(min(t + dur, a + per))},Cap,,0,0,0,," + "\\N".join(lines[j:j + 2]))
        label = c.get("label") or (f"{sp:g}x speed" if sp != 1 else "")
        if label:
            events.append(f"Dialogue: 1,{ts(t)},{ts(t + dur)},Tag,,0,0,0,,{label}")
        print(f"{c['key']:8s} {dur:5.1f}s  {c['src']:7s} start {c.get('start', 0)} speed {sp}", flush=True)
        t += dur
    lst = os.path.join(work, "list.txt")
    open(lst, "w").write("".join(f"file '{s}'\n" for s in segs))
    joined = os.path.join(work, "joined.mp4")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined])
    ass = os.path.join(work, "captions.ass")
    open(ass, "w").write(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,30,&H00FFFFFF,&H00FFFFFF,&H00000000,&HA0000000,0,0,0,0,100,100,0,0,3,2,0,2,60,60,36,1
Style: Tag,DejaVu Sans,24,&H003DB3F2,&H003DB3F2,&H00000000,&HA0000000,1,0,0,0,100,100,0,0,3,2,0,7,24,24,24,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(events) + "\n")
    run(["ffmpeg", "-y", "-i", joined, "-vf", f"ass={ass}", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", out])
    print("VIDEO", out, round(t, 1), "s")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
