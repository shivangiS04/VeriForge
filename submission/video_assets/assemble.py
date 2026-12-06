"""Join the rendered shots into the final MP4 (1920x1080, 30 fps, H.264).

Silent cut (default):   python3 assemble.py
Narrated cut:           python3 assemble.py --timing voice_sync.json --shots shots_voice \
                            --audio <narration.m4a> --out ../walkthrough_with_voice.mp4

Each shot (except the last) is rendered 0.5 s longer than its slot; consecutive shots are
cross-dissolved over that half second, so every shot starts exactly at its timeline position.
With --timing, slot lengths come from the JSON's "durations" map (shot -> seconds).
Run from submission/video_assets.
"""
import argparse, json, subprocess
from pathlib import Path

HERE = Path(__file__).parent
T = 0.5
# (shot, nominal duration in seconds) - must match SHOTS in render.js
TIMELINE = [
    ("intro", 15), ("problem", 15),
    ("term_baseline", 13), ("dash_baseline", 7),
    ("term_propose", 10), ("funnel", 10),
    ("dash_packages", 25),
    ("nop", 20),
    ("oracle", 12), ("compare", 8),
    ("term_rewards", 6), ("dash_evidence", 6), ("metrics", 10),
    ("outro", 18),
]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--timing", help="JSON with a 'durations' map (shot -> seconds)")
    ap.add_argument("--shots", default="shots")
    ap.add_argument("--audio", help="narration to mux in (AAC, loudness-normalised)")
    ap.add_argument("--out", default=str(HERE.parent / "walkthrough_silent.mp4"))
    a = ap.parse_args()
    durs = json.loads(Path(a.timing).read_text())["durations"] if a.timing else {}
    timeline = [(n, durs.get(n, d)) for n, d in TIMELINE]

    inputs, parts, start, last = [], [], 0.0, "0:v"
    for i, (name, dur) in enumerate(timeline):
        inputs += ["-i", str(HERE / a.shots / f"{name}.mp4")]
        if i:
            parts.append(f"[{last}][{i}:v]xfade=transition=fade:duration={T}:offset={start:.3f}[x{i}]")
            last = f"x{i}"
        start += dur
    parts.append(f"[{last}]scale=out_range=tv,format=yuv420p,setsar=1[v]")
    maps = ["-map", "[v]"]
    if a.audio:
        inputs += ["-i", a.audio]
        k = len(timeline)
        # gentle clean-up of a phone recording: rumble cut, broadcast loudness, stereo, padded to the picture
        parts.append(f"[{k}:a]highpass=f=80,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,"
                     f"pan=stereo|c0=c0|c1=c0,apad,atrim=0:{start:.3f}[a]")
        maps += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    else:
        maps += ["-an"]
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(parts), *maps,
           "-color_range", "tv", "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-profile:v", "high", "-r", "30",
           "-movflags", "+faststart", "-metadata", "title=VeriForge - walkthrough", a.out]
    subprocess.run(cmd, check=True)
    print(a.out, f"timeline {start:.2f} s")
    t = 0.0
    for name, dur in timeline:
        print(f"  {int(t // 60)}:{t % 60:05.2f}  {name:<14} {dur:6.2f} s")
        t += dur

if __name__ == "__main__":
    main()
