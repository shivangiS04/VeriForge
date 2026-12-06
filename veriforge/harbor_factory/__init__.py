"""Harbor v0.25.x coding-task factory.

This package turns a pinned upstream repository (the competition target is
``pallets/click`` at an organiser-approved commit) into Harbor-native feature
development tasks:

    baseline   -> clone + verify the exact commit, run the upstream suite
    repo_map   -> static (AST-only) repository intelligence
    catalog    -> capability-gap proposals grounded in that map
    screening  -> novelty / scope / testability gates, scoring, diverse selection
    features   -> anchor-bound reference implementations + hidden feature tests
    localval   -> container-isolated proof: baseline FAIL, reference PASS, regressions,
                  determinism, mutation testing
    package    -> ``harbor task init`` scaffold filled with the task's files
    harbor_cli -> ``harbor lint``, Harbor's own TaskConfig loader, ``harbor run``
                  with the ``nop`` and ``oracle`` agents

Nothing in here imports the ``harbor`` package: Harbor lives in its own Python 3.12+
virtual environment and is driven through its CLI, so it cannot destabilise
VeriForge's own dependencies.
"""

FACTORY_VERSION = "2.0.0"
