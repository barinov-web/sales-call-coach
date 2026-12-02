"""Build the walkthrough: frames per scene -> CFR video, narration + burned subtitles.

python3 assemble.py durations.json out.mp4 [--audio]
"""
import json, subprocess, sys
from pathlib import Path

DUR = json.load(open(sys.argv[1]))
OUT = sys.argv[2]
AUDIO = "--audio" in sys.argv
FPS = 30
S = json.load(open("script.json"))
work = Path("build"); work.mkdir(exist_ok=True)


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


parts = []
for s in S:
    sid, d = s["id"], DUR[s["id"]]
    meta = json.load(open(f"frames/{sid}/times.json"))
    times = meta["times"]
    lines = []
    for i, t in enumerate(times):
        nxt = times[i + 1] if i + 1 < len(times) else meta["t1"]
        start = max(t - meta["t0"], 0) if i else 0.0
        end = nxt - meta["t0"]
        lines.append(f"file '{Path(f'frames/{sid}/{i:05d}.jpg').resolve()}'\nduration {max(end - start, 0.001):.4f}")
    lines.append(f"file '{Path(f'frames/{sid}/{len(times) - 1:05d}.jpg').resolve()}'")
    (work / f"{sid}.txt").write_text("\n".join(lines))
    seg = work / f"{sid}.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / f"{sid}.txt"),
         "-vf", f"scale=1920:1080:flags=lanczos,fps={FPS},tpad=stop_mode=clone:stop_duration=30,trim=duration={d},setpts=PTS-STARTPTS",
         "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", str(seg)])
    parts.append(seg)

# fade between scenes: simple concat, then short fades at the very start and end
(work / "list.txt").write_text("\n".join(f"file '{p.resolve()}'" for p in parts))
run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "list.txt"), "-c", "copy", str(work / "video.mp4")])

# subtitles: one cue per sentence chunk, timed from the narration alignment when present
def ass_time(t):
    h, r = divmod(t, 3600); m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"

cues = []
offset = 0.0
LEAD = 0.35  # narration starts this long after the scene cut
for s in S:
    sid = s["id"]
    al_p = Path(f"{sid}.align.json")
    if al_p.exists():
        al = json.load(open(al_p))
        chars, st, en = al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
        text = "".join(chars)
        # split into chunks at sentence ends / commas so each cue is short
        chunks, cur, c0 = [], "", None
        for i, ch in enumerate(chars):
            if c0 is None and ch.strip():
                c0 = st[i]
            cur += ch
            if (ch in ".?!" or (ch in ",:" and len(cur) > 38)) and (i + 1 == len(chars) or chars[i + 1] == " "):
                chunks.append((cur.strip(), c0, en[i])); cur, c0 = "", None
        if cur.strip():
            chunks.append((cur.strip(), c0, en[-1]))
        for t, a, b in chunks:
            cues.append((offset + LEAD + a, offset + LEAD + b + 0.15, t.replace("Bareenov", "Barinov")))
    else:
        cues.append((offset + 0.3, offset + DUR[sid] - 0.3, s["text"]))
    offset += DUR[sid]

header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Inter,40,&H00FFFFFF,&H00FFFFFF,&H00000000,&HB8201F18,0,0,0,0,100,100,0,0,3,14,0,2,200,200,46,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
with open(work / "subs.ass", "w") as fh:
    fh.write(header)
    for a, b, t in cues:
        fh.write(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Default,,0,0,0,,{t}\n")

vf = f"subtitles={work / 'subs.ass'},fade=t=in:st=0:d=0.5,fade=t=out:st={offset - 0.6:.2f}:d=0.6"
cmd = ["ffmpeg", "-y", "-i", str(work / "video.mp4")]
if AUDIO:
    # narration: each sentence placed at its scene start + LEAD
    inputs, filt, t = [], [], 0.0
    for k, s in enumerate(S):
        inputs += ["-i", f"{s['id']}.mp3"]
        ms = int((t + LEAD) * 1000)
        filt.append(f"[{k + 1}:a]adelay={ms}|{ms}[a{k}]")
        t += DUR[s["id"]]
    filt.append("".join(f"[a{k}]" for k in range(len(S))) + f"amix=inputs={len(S)}:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=out:st={offset - 0.6:.2f}:d=0.6[aout]")
    cmd += inputs + ["-filter_complex", f"[0:v]{vf}[vout];" + ";".join(filt), "-map", "[vout]", "-map", "[aout]",
                     "-c:a", "aac", "-b:a", "160k"]
else:
    cmd += ["-vf", vf]
cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "26", "-tune", "stillimage", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", "-t", f"{offset:.2f}", OUT]
run(cmd)
print("ok", OUT, round(offset, 1), "s")
