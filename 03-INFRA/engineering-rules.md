# Engineering rules

Rules marked **[gate]** are checked mechanically by `python 03-INFRA/scripts/discipline.py` (run by `check_engine.py` and CI).
The rest rely on you. Do not argue with a gate: change the work.

1. **Reuse first, smallest diff.** Search the codebase (`rg`) before writing and name what you reuse.
   One goal per change. No drive-by refactors of code you were not asked to touch.
2. **Propose first, in plain words, and wait for the owner's yes** before adding a dependency, a script
   language, a data-format or public-interface change, a new top-level package, or a change to CI, hooks or
   discipline config. In an unattended session, write the proposal down and do not do it. New files inside
   an existing module need no permission.
3. **One component, one job, explained.** A file owns one behavior and a function does one step of it.
   Each file opens with a docstring that says its one job and why it exists, and each function says the step it
   does, so an agent can understand the component from its header without reading the callers. Line counts are
   the smoke alarm, not the rule: past 500 lines a file (tests exempt) and past 60 lines a function join the
   **split queue** that `discipline.py report` prints and `audit` lists in full. The queue is work to do when a
   file is next touched; it never blocks a push. When a change does not fit, **split first**: extract a component
   with its own job (behavior pinned by tests before the code moves), then make the change in the smaller file.
   **Never compact existing code to fit** (joining lines, shortening messages, squeezing calls): that hides the
   alarm instead of answering it. A file that really does one thing says so at the top with
   `nexgen: one-job reason="what its one job is"` and stays out of the queue up to 1000 lines.
4. **[gate] Logic goes in the main language.** Shell and PowerShell are thin launchers: under 40 lines,
   no parsing, no state, no retries. Anything bigger needs `nexgen: allow reason="..."` at the top of the
   file, with a real reason.
5. **Keep it simple and loud.** No abstraction, option, flag or wrapper for a single use; delete the code you
   replace. No secrets in error messages. **[gate]** No new `except` that swallows the error (`pass`, `return
   None/False`): raise, record the failure, or explain on the `except` line with `# nexgen: allow reason="..."`.
6. **Test the behavior.** A bug gets a failing test first; a feature gets a test of what it does, including the
   failure path. Expected values come from a known literal or the spec, never recomputed the way the code does.
   **[gate, per commit]** A commit that changes critical code (`review_paths`) carries a test in the same commit. A commit
   titled `fix...:` must also show its test failing on the code before the fix: the gate runs it against the parent
   (`test_command`, default `python -m pytest -q`) and refuses a test that passes either way. A pytest run counts only when it ends with its summary (or says it cannot
   load a conftest): a run that dies is repeated once and then refused as closed from outside. A change that only touches comments,
   docstrings or blank lines is not a code change and never triggers this rule. If no test is possible, say so in
   the commit message: `nexgen: no-test reason="..."`. A proof that came out green is remembered in the user's state folder
   (`nexgen-gate-memory`) and is not run again for the same two trees, tests, command, gate source, Python and packages, for 30
   days; a refusal is never remembered, and `NEXGEN_GATE_MEMORY=0` runs every proof again. Commits are judged two at a time
   (`NEXGEN_GATE_JOBS`; `1` judges one after the other), with a progress line for each. The `fix` title is the trigger for the proof; critical code needs its test whatever the title. **[gate]** Tests are never deleted, reduced in number or assertions, or skipped without the
   owner adding the path to `test_removal_ok` in `.nexgen-discipline.toml` first. Every project defines one
   real-flow command (`smoke_command`) that proves the program works; until it exists the health report is red.
   "Done" means the checks ran and their output is shown. Say what you did not verify.
   **Quick checks first, stop at the first red group:** while a quick check is red the long ones (test proofs, smoke) are not
   started, and not run is never green (`gate --all-errors` runs the proofs anyway). After a fix, run the failed tests again
   first and the whole round once, at the end; no test is dropped to get there.
7. **No review step.** No change needs an independent review to be pushed, and no gate asks for one. What protects
   the work is the tests and the automatic gates. CI judges only the push it is given, so run the gate before you
   push; `check_engine.py` does.
8. **Never bypass a gate.** No `--no-verify`, no raised limits (they are read from the base revision), no
   skipped or deleted tests. If a gate is wrong, tell the owner and stop.

9. **No window, ever.** No test, script or live trial opens a window; every process the engine starts goes through `processes.no_window_kwargs()`; a check that would need a window is reported as "not tried live".
   `test_nexgen_windowless_guard.py` refuses a launch that skips the helper.
   **[gate]** A new launch that leaves the child with no console (`detached: true` in Node, `DETACHED_PROCESS` in
   Python) is refused in any project: on Windows every console program below it opens a window.

## Starting or checking any project

- New project: `python 03-INFRA/scripts/discipline.py init --smoke "<command that proves it works>"` creates the config, a `DECISIONS.md` for the
  owner's decisions, and local git hooks that run the checks (and fail loudly if the engine is missing).
- `python 03-INFRA/scripts/discipline.py report` prints a short health report in plain Italian for the owner (green, yellow or red) with the split queue.
- `python 03-INFRA/scripts/discipline.py audit` lists the whole split queue and the shell debt. Neither ever refuses a push: they are work to do, not a gate.
