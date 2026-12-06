"""Quality checks for walkthrough_silent.mp4: stream properties, no audio, non-blank ends, a full
decode, and a contact sheet of one frame per shot.  Run from submission/video_assets:  python3 qc.py"""
import json, subprocess, tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageStat

HERE = Path(__file__).parent
VIDEO = HERE.parent / "walkthrough_silent.mp4"
FRAMES = [(6, "1 intro"), (27, "2 problem"), (42.5, "3a baseline terminal"), (48.5, "3b dashboard baseline"),
          (58.5, "4a discovery terminal"), (68.5, "4b funnel"), (73.8, "5 package tree"), (78, "5 instruction.md"),
          (81, "5 task.toml"), (84, "5 Dockerfile"), (87.5, "5 reference.patch"), (90.5, "5 fail_to_pass.json"),
          (93.5, "5 pass_to_pass.json"), (110, "6 NOP"), (126, "7a ORACLE"), (133, "7b NOP vs ORACLE"),
          (140.5, "8a rewards + pytest"), (146, "8b dashboard evidence"), (155, "8c metrics"),
          (163, "9 conclusion"), (174.9, "9 final frame")]

def probe():
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(VIDEO)],
                                  capture_output=True, text=True, check=True).stdout)
    v = [s for s in d["streams"] if s["codec_type"] == "video"]
    a = [s for s in d["streams"] if s["codec_type"] == "audio"]
    s = v[0]
    info = {"duration_s": float(d["format"]["duration"]), "size_MB": round(int(d["format"]["size"]) / 1e6, 1),
            "codec": s["codec_name"], "profile": s.get("profile"), "pix_fmt": s["pix_fmt"],
            "resolution": f'{s["width"]}x{s["height"]}', "fps": s["r_frame_rate"], "frames": s.get("nb_frames"),
            "audio_streams": len(a)}
    print(json.dumps(info, indent=1))
    assert info["audio_streams"] == 0 and info["resolution"] == "1920x1080" and info["fps"] == "30/1"
    assert info["codec"] == "h264" and info["pix_fmt"] == "yuv420p" and 165 <= info["duration_s"] <= 180

def main():
    probe()
    tmp = Path(tempfile.mkdtemp())
    thumbs = []
    for t, label in [(0.0, "first frame")] + FRAMES:
        p = tmp / f"{t}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(VIDEO), "-frames:v", "1", "-q:v", "2", str(p)], check=True)
        im = Image.open(p).convert("RGB")
        sd = ImageStat.Stat(im.convert("L")).stddev[0]
        if t in (0.0, 174.9):
            assert sd > 10, f"frame at {t}s looks blank"
        thumbs.append((im, f"{int(t // 60)}:{t % 60:04.1f}  {label}"))
    cols, w, h = 4, 480, 270
    sheet = Image.new("RGB", (cols * w, ((len(thumbs) + cols - 1) // cols) * (h + 28)), "white")
    dr = ImageDraw.Draw(sheet)
    for i, (im, label) in enumerate(thumbs):
        x, y = (i % cols) * w, (i // cols) * (h + 28)
        sheet.paste(im.resize((w, h), Image.LANCZOS), (x, y))
        dr.text((x + 6, y + h + 7), label, fill=(15, 16, 22))
    sheet.save(HERE / "contact_sheet.jpg", quality=88)
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(VIDEO), "-f", "null", "-"], capture_output=True, text=True)
    assert r.returncode == 0 and not r.stderr.strip(), r.stderr[:500]
    print("first/last frames non-blank; full decode OK; contact_sheet.jpg written")

if __name__ == "__main__":
    main()
