"""Print the mean reward Harbor itself wrote to result.json for each required nop/oracle job."""
import json, sys
from pathlib import Path
jobs = Path(sys.argv[1])
for res in sorted(jobs.glob("*/result.json")):
    job = res.parent.name
    if job.endswith("isolation-probe"):
        continue
    evals = json.loads(res.read_text())["stats"]["evals"]
    (ev,) = evals.values()
    print(f"{job:<48} reward {ev['metrics'][0]['mean']:.1f}  errors {ev['n_errors']}")
