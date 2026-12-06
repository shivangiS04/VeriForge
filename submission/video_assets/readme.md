# Video source assets

Everything needed to rebuild `../walkthrough_silent.mp4`. Every frame is either the real VeriForge dashboard or real command output.

| Path | What it is |
|---|---|
| `captures/capture.py` | Runs the commands shown in the terminal scenes and stores their output as JSON. Local paths are redacted to `<workspace>`, `<checkout>` and `<repo>`. |
| `captures/*.json` | Captured output. `verify-baseline`, `inspect`, `propose` and `pytest` were run live; NOP/ORACLE output is taken from the stored Harbor job files. |
| `captures/harbor_rewards.py` | Prints the reward Harbor wrote to each required job's `result.json`. |
| `build_data.py` | Reads every number in the video from `runs/harbor/…/summary.json`, `replay_harbor.json`, `variation.json` and the captures, and writes `stage/data.js`. |
| `stage/stage.html` | Title cards and terminal replays. Each shot is a function of time. |
| `render.js` | Frame-by-frame recorder (Playwright + Google Chrome → ffmpeg). Dashboard shots drive the live dashboard at `http://127.0.0.1:8000/harbor` with real clicks and scrolling. |
| `assemble.py` | Cross-dissolves the 14 shots into the final MP4. |
| `qc.py` | Checks stream properties, no audio, non-blank ends, and a full decode; writes `contact_sheet.jpg`. |
| `brand/` | Template images from the official presentation. |
| `fonts/` | League Spartan and Roboto (SIL OFL 1.1; licence texts alongside). |

The rendered clips in `shots/` are intermediates and are not committed; `render.js` recreates them.

## Rebuild

```bash
# from the repository root
python3 -m uvicorn web.server:app --port 8000 &                   # the dashboard
python3 submission/video_assets/captures/capture.py /tmp/vf-ws     # re-capture (clones Click into /tmp/vf-ws)
python3 submission/video_assets/build_data.py
cd submission/video_assets
NODE_PATH=<dir containing playwright-core> node render.js          # all shots
python3 assemble.py                                                # -> ../walkthrough_silent.mp4
python3 qc.py
```

Screen recording through macOS was not used. It needs the Screen Recording permission and would show local machine details; frame-accurate browser capture gives sharper, repeatable 1080p frames.
