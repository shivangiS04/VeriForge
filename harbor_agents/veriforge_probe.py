"""VeriForge isolation probe: a Harbor agent that inspects its sandbox and changes nothing.

Run with ``harbor run -p <task> -a veriforge_probe:IsolationProbeAgent`` (``harbor_agents/``
on PYTHONPATH). During the agent phase it records, from *inside* the agent container:

* whether ``/tests`` or ``/solution`` exist, and any file anywhere on the container
  filesystem named like a hidden verifier input or the reference patch;
* the user it runs as (tasks configure a non-root agent user);
* the repository HEAD and whether the working tree is clean;
* whether outbound network connections succeed (tasks configure ``no-network``);
* the *names* (never values) of environment variables that look like credentials.

The report is written to ``/logs/agent/isolation_probe.json``. The repository is not
modified, so the verifier then grades the untouched baseline (expected reward 0.0).
"""

import json
import shlex
from typing import override

from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

HIDDEN_NAMES = ("reference.patch", "solve.sh", "fail_to_pass.json", "pass_to_pass.json",
                "grade.py", "vf_report.py")

PROBE = r"""
import json, os, socket, subprocess
hidden = %(hidden)s
report = {}
report["tests_dir_exists"] = os.path.exists("/tests")
report["solution_dir_exists"] = os.path.exists("/solution")
found = []
for root, dirs, files in os.walk("/", topdown=True):
    dirs[:] = [d for d in dirs if os.path.join(root, d) not in ("/proc", "/sys", "/dev")]
    for f in files:
        if f in hidden or (f.startswith("test_") and root.startswith("/tests")):
            found.append(os.path.join(root, f))
report["hidden_files_found"] = sorted(found)
feature_tests = []
for root, dirs, files in os.walk("/app/tests"):
    feature_tests += [f for f in files if f.startswith("test_") and f in %(feature)s]
report["feature_test_module_in_repo"] = feature_tests
report["uid"] = os.getuid()
report["user"] = subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip()
report["git_head"] = subprocess.run(["git", "-C", "/app", "rev-parse", "HEAD"],
                                    capture_output=True, text=True).stdout.strip()
report["git_status_porcelain"] = subprocess.run(["git", "-C", "/app", "status", "--porcelain"],
                                                capture_output=True, text=True).stdout
# A bare TCP connect is not evidence of egress: Harbor's Docker egress control redirects
# TCP into a local transparent proxy, so connect() can succeed locally. Only an
# end-to-end request that gets a response from the remote host proves egress.
import urllib.request
net = {}
for url in ("https://pypi.org/simple/", "https://github.com/", "http://example.com/"):
    try:
        with urllib.request.urlopen(url, timeout=8) as resp:
            net[url] = f"EGRESS-OK http {resp.status}"
    except Exception as exc:
        net[url] = f"blocked ({type(exc).__name__}: {str(exc)[:80]})"
try:
    socket.getaddrinfo("pypi.org", 443)
    net["dns:pypi.org"] = "resolved"
except Exception as exc:
    net["dns:pypi.org"] = f"failed ({type(exc).__name__})"
report["network"] = net
report["network_egress_observed"] = any(v.startswith("EGRESS-OK") for v in net.values())
markers = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL")
report["credential_like_env_names"] = sorted(k for k in os.environ if any(m in k.upper() for m in markers))
print(json.dumps(report))
"""


class IsolationProbeAgent(BaseAgent):
    @staticmethod
    @override
    def name() -> str:
        return "veriforge-isolation-probe"

    @override
    def version(self) -> str:
        return "1.0.0"

    @override
    async def setup(self, environment: BaseEnvironment) -> None:
        return

    @override
    async def run(self, instruction: str, environment: BaseEnvironment,
                  context: AgentContext) -> None:
        feature = [w for w in instruction.split() if w.startswith("test_") and w.endswith(".py")]
        script = PROBE % {"hidden": repr(HIDDEN_NAMES), "feature": repr(feature)}
        result = await environment.exec(command="python -c " + shlex.quote(script))
        lines = (result.stdout or "").strip().splitlines()
        try:
            report = json.loads(lines[-1]) if lines else {}
        except json.JSONDecodeError:
            report = {"parse_error": (result.stdout or "")[-2000:]}
        report["probe_exit_code"] = result.return_code
        report["instruction_chars"] = len(instruction)
        report["instruction_mentions_hidden_files"] = sorted(
            n for n in HIDDEN_NAMES if n in instruction)
        (self.logs_dir / "isolation_probe.json").write_text(json.dumps(report, indent=1))
