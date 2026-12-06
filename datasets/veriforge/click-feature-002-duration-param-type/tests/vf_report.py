"""pytest plugin used by the VeriForge verifier: records the outcome of every test.

Loaded with ``-p vf_report`` (``/tests`` on PYTHONPATH). Writes a JSON report to the
path in ``VF_REPORT_PATH``::

    {"exitstatus": 0, "tests": {"<nodeid>": "passed" | "failed" | "error" | "skipped"
                                 | "xfailed" | "xpassed"},
     "collect_errors": [{"nodeid": "...", "message": "..."}]}

Outcomes come from pytest's own reports (setup, call and teardown phases), keyed by
the exact node id pytest assigns, so manifests can be matched without guessing.
"""

import json
import os

_tests = {}
_collect_errors = []


def _set(nodeid, outcome):
    rank = {"passed": 0, "xfailed": 0, "skipped": 0, "xpassed": 1, "failed": 2, "error": 3}
    current = _tests.get(nodeid)
    if current is None or rank[outcome] >= rank[current]:
        _tests[nodeid] = outcome


def pytest_runtest_logreport(report):
    wasxfail = hasattr(report, "wasxfail")
    if report.when == "setup":
        if report.failed:
            _set(report.nodeid, "error")
        elif report.skipped:
            _set(report.nodeid, "xfailed" if wasxfail else "skipped")
    elif report.when == "call":
        if report.passed:
            _set(report.nodeid, "xpassed" if wasxfail else "passed")
        elif report.failed:
            _set(report.nodeid, "failed")
        elif report.skipped:
            _set(report.nodeid, "xfailed" if wasxfail else "skipped")
    elif report.when == "teardown" and report.failed:
        _set(report.nodeid, "error")


def pytest_collectreport(report):
    if report.failed:
        _collect_errors.append({"nodeid": report.nodeid, "message": str(report.longrepr)[-2000:]})


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("VF_REPORT_PATH")
    if not path:
        return
    with open(path, "w", encoding="utf-8") as f:
        json.dump(
            {"exitstatus": int(exitstatus), "tests": _tests, "collect_errors": _collect_errors},
            f,
            indent=1,
            sort_keys=True,
        )
