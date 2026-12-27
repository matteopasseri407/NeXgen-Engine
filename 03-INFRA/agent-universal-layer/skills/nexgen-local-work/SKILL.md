---
name: nexgen-local-work
description: Use before handing coding jobs to the local model with `nexgen local work`, to decide whether they fit, write the job list and accept the result. Proven work only is committed, on a branch of its own.
---

# Jobs for the local model

`nexgen local work <list.json> --space <folder>` gives the local model's Orca bot one job at a time, runs the
job's checks and commits only what is green. Fields, settings and the bot's permissions: `docs/local-models.md`.

## When it pays

- The job is not tiny: writing the list and reading the result must cost less than doing it yourself.
- The plan is precise: the files, the names to use or change, and the results expected.
- A command can say yes or no, and best of all a hidden check written by you or another model, never by it.

Do not give it: sums or quantities with no expected case, screens and looks, vague jobs, a decision to make.

## Write the list

One cause per job. In `instruction`: what is wrong, how it must behave, the function that already does the sum.
Put in `words` every field or function that changes, so the model sees who uses it. In `paths` only what it may
change. A list and its hidden checks live outside the folder. Never paste code or whole files in the instruction.

## Run

The folder is clean, on a branch of its own, with its dependencies installed. `--dry-run` first. It stops by
itself (person at the computer, game, short memory, `--stop`); schedules and alerts are Orca's; run it again to go on. A job that is
done, failed or declined is not tried again: delete its line in the results file to retry.

## Accept, always you

1. Read the whole difference of every commit, asking: what if the data were empty on purpose, different, or
   changed later? A green check does not answer that.
2. For sums, quantities and money, open the files around the change too, not only the difference.
3. The checks are run by the command: never take the model's word that they pass.
4. The branch stays apart until you have accepted it; nothing is built on it, and the command never pushes.
5. A mistake you find that the checks missed: add the case as a check, or take that kind of job back.
