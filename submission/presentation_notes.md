# VeriForge: speaker notes

The same notes are embedded in the PPTX speaker notes. The talk runs about 8–10 minutes
at roughly 30–40 seconds per slide, with more time on slides 7, 10 and 11.

**1 · Title.** VeriForge, our Track 1 Coding Task Factory submission. In one line: from one verified commit of pallets/click, VeriForge produces five feature-development tasks in Harbor format and proves each one by running it.

**2 · Brief about the idea.** Anyone can prompt a model for a coding task. The hard part is knowing four things: the feature is really missing, a solution exists and passes, the tests reject wrong code, and the five tasks are really different. VeriForge treats every task as a claim that execution must prove before the task is accepted.

**3 · Opportunity.** These are the template's three questions. What is different: acceptance is decided by execution, not by how plausible the text looks. How it solves the problem: five gates per task. The USP: every task carries its own evidence. The numbers along the bottom are measured, and we come back to each one.

**4 · Features of the solution.** These are the capabilities of VeriForge itself. The top row is analysis: pin the baseline, map the code, screen proposals. The bottom row is proof: Harbor-native packages, execution, mutation testing and replay.

**5 · The five generated features.** Aliases change how commands are resolved. Duration is a new parameter type. Response files change where arguments come from. Examples change how help is rendered. Mutually exclusive options add validation at parse time. Each one was checked to be absent at the baseline and on upstream main. Why they are useful: git- and kubectl-style short commands, human-friendly timeouts, long CI invocations, discoverable usage docs, and no more ad-hoc conflict callbacks.

**6 · Process flow.** There are ten stages: analysis on the top row, proof on the bottom row. Harbor runs in its own Python 3.12 virtualenv and is driven only through its CLI. Nothing a stage produces is trusted until a later stage has executed it.

**7 · Repository intelligence and selection.** There is one pinned baseline: pallets/click 8.5.1 at commit 57d9ac6c, BSD-3-Clause, verified by five checks, with the upstream suite green inside the task image. The factory produced 19 grounded proposals and rejected 14 of them:
- 9 because Click already has the feature
- 3 because a stronger, similar proposal was chosen
- 1 because it was a maintenance note rather than a feature
- 1 because no implementation could be verified offline

Five survive.

**8 · Dashboard.** These are screenshots of the running dashboard at /harbor for the submitted run, not mock-ups. The top image shows the approved baseline and the run evidence. The bottom image shows the five tasks, with local and Harbor results in separate columns.

**9 · Harbor task package.** Each task is a standard Harbor 0.25 package created with `harbor task init`. Its task.toml metadata carries the baseline SHA, tree and licence. Networking is off for both the agent and the verifier. The agent sees only instruction.md and the environment. The tests and the reference solution stay hidden, and we confirmed this from inside Harbor's agent container with a probe agent. The verifier runs feature tests and regression tests separately and writes the reward. `harbor lint` reports zero findings, with both the default rules and `--select ALL`.

**10 · Validation: NOP vs ORACLE.** This is the core claim.
- NOP leaves the repository untouched. Feature tests must fail and regression tests must pass, so the reward is 0.
- ORACLE applies the reference solution. Everything passes, so the reward is 1.

These are observed rewards that Harbor itself recorded: 0.0 five times and 1.0 five times. They are not expected values. Regression tests stay green in both runs, so the feature tests are the only thing that changes the reward.

**11 · Mutation testing and reproducibility.** Passing the right answer is necessary, but it isn't enough. We broke each reference implementation on purpose, with 20 semantic mutants and 23 single-edit ablations, and every one was caught. For reproducibility, replay regenerated all five packages with identical SHA-256 hashes, and Harbor reproduced the NOP and ORACLE results. The mean pairwise similarity between tasks is 0.113. The counts measure different things:
- 102 feature-test cases
- 7,488 regression-test cases, summed across tasks
- 152 tests of VeriForge itself
- 10 task-level Harbor runs

**12 · Technologies.** The core is plain Python with the standard library and pytest. Execution uses Docker with pinned images and networking disabled. Harbor 0.25.0 lives in its own virtualenv and is used only through its CLI. The Anthropic provider path exists and is unit-tested with a stubbed transport, but it was not used for the submitted dataset.

**13 · Cost.** These costs are measured, not estimated. The submitted run made no model API calls, so API spend was zero. The whole factory took about 28 minutes on a laptop, each Harbor trial about 46 seconds, and all five tasks share one 85 MB image.

**14 · Deliverables.** Everything is in the repository: the five packages, the evidence run with its report, the factory, and a requirement-by-requirement compliance table. Every number in this deck can be re-derived with these make targets.

**15 · Limitations.** What is validated is the execution-based pipeline that screens, packages and proves tasks. What we do not claim:
- The submitted dataset came from the offline deterministic path, with no live model call.
- The reference implementations and test strategies are pre-written recipes. The factory selects and verifies them.
- We ran on Apple Silicon only.
- Only Click is supported today.

**16 · Conclusion.** From one verified commit, VeriForge produces five independently solvable feature tasks and proves each one with Harbor, in containers. That matters wherever you need to trust a coding task: agent evaluation, benchmarks, reproducible datasets and automated assessment. Next steps are live LLM synthesis through the same gates, amd64 runs, and more languages.

**17 · Thank you.** Offer to show the dashboard or re-run any Harbor task live.

## Recommended speaking sequence

1. Hook (slides 1–3, ~1.5 min): the problem, then the promise that every task is proven.
2. How it works (slides 4, 6, 7, ~2 min): capabilities, the pipeline, then selection on the real repository.
3. What it produced (slides 5, 8, 9, ~2 min): the five tasks, the real dashboard, the Harbor package.
4. Proof (slides 10–11, ~2 min): slow down here. This is the differentiator.
5. Context (slides 12–14, ~1 min): tooling, cost, how to reproduce.
6. Honesty and close (slides 15–16, ~1 min): say the limitations before the judges ask, then close on the one-line claim.
