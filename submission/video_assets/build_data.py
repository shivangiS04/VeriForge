"""Collect every number shown in the video from the stored evidence into stage/data.js.

Nothing here is typed in by hand: all values are read from runs/harbor/<run>/ and the captures.
Run from the repository root:  python3 submission/video_assets/build_data.py
"""
import json, re
from pathlib import Path

RUN = Path("runs/harbor/harbor_20261206T154213Z_57d9ac6c")
A = Path(__file__).parent
j = lambda p: json.loads(Path(p).read_text())

summary, replay, variation = j(RUN / "summary.json"), j(RUN / "replay_harbor.json"), j(RUN / "variation.json")
screening = j(RUN / "screening.json") if (RUN / "screening.json").exists() else None
caps = {p.stem: j(p) for p in (A / "captures").glob("*.json")}

tasks = []
sem = abl = sem_k = abl_k = 0
for t, r in zip(summary["tasks"], replay["tasks"]):
    assert t["task_id"] == r["task_id"]
    m = t["mutation"]
    sem += m["semantic"]["total"]; sem_k += m["semantic"]["killed"]
    abl += m["ablation"]["total"]; abl_k += m["ablation"]["killed"]
    h = r["harbor"]
    tasks.append({
        "id": t["task_id"], "title": t["title"], "category": t["category"], "difficulty": t["difficulty"],
        "f2p": t["fail_to_pass"], "p2p": t["pass_to_pass"],
        "nop": {"reward": h["nop"]["reward"], "f2p": h["nop"]["verifier"]["fail_to_pass"], "p2p": h["nop"]["verifier"]["pass_to_pass"]},
        "oracle": {"reward": h["oracle"]["reward"], "f2p": h["oracle"]["verifier"]["fail_to_pass"], "p2p": h["oracle"]["verifier"]["pass_to_pass"]},
        "byte_identical": r["package_sha256_match"],
    })

rewards = re.findall(r"^(\S+)-(nop|oracle)\s+reward (\S+)", caps["all_rewards"]["out"], re.M)
expected = sum(1 for _, kind, rew in rewards if float(rew) == (0.0 if kind == "nop" else 1.0))
pytest_passed = int(re.search(r"(\d+) passed", caps["pytest"]["out"]).group(1))

data = {
    "target": summary["target"],
    "totals": summary["totals"],
    "tasks": tasks,
    "mutation": {"semantic": [sem_k, sem], "ablation": [abl_k, abl], "caught": sem_k + abl_k, "total": sem + abl},
    "byte_identical": [sum(t["byte_identical"] for t in tasks), len(tasks)],
    "harbor_required": [expected, len(rewards)],
    "pytest_passed": pytest_passed,
    "similarity": {"mean": variation["mean_similarity"], "max": variation["max_similarity"],
                   "threshold": variation["near_duplicate_threshold"]},
    "funnel": summary["totals"]["screening_funnel"],
    "captures": caps,
}
(A / "stage" / "data.js").write_text("window.DATA = " + json.dumps(data, indent=1) + ";\n")
print(json.dumps({k: data[k] for k in ("mutation", "byte_identical", "harbor_required", "pytest_passed", "similarity", "funnel")}))
print([(t["id"], t["nop"]["f2p"], t["oracle"]["f2p"]) for t in tasks])
