# Company onboarding: from a new machine to a ready team

🇮🇹 [Italiano](it/company-onboarding.md)

Read [team.md](team.md) first for what the roles are, and its last section for today's limits (one profile, one Vault token, no per-person secrets, noncommercial licence).
Do the steps in order. Each says how to know it worked.

## 1. The machine

1. Clone the repository to `~/KnowledgeVault` and run `sh install.sh` (`.\install.ps1` on Windows).
2. Follow the steps in [INIT.md](../INIT.md). Secrets stay local in `99-SECRETS`, never in git.
3. Check: `nexgen doctor --json --summary` reports no failure.

## 2. Its role

1. The always-on machine: `nexgen role set server`. Any other PC: `nexgen role set workstation`.
2. Check: `nexgen role` prints the role you set.

## 3. Orca

1. Install Orca on the machine and open it once. On a computer with a screen, pair your phone: `orca pair`.
2. Check: `nexgen orca plan --json` shows the `orca` step as `done`.
3. On Linux, the Orca server needs the secrets the bots use. Add each value at that machine's keyboard, never in chat.

## 4. The team

1. Read the proposal: `nexgen team plan` (add `--pack mail`, `--pack automations` or `--pack council` for the optional ones).
2. Open the chat of any bot and ask it to run `nexgen team offer --run`. A card appears for each missing bot.
3. Press **Create** on each card. Nothing exists until you do.
4. Check: `nexgen team plan` shows every role as already on Orca. Run it again: nothing is proposed twice.

## 5. The Machine bot and the rest of the setup

1. Ask the Machine bot for the status. It runs `nexgen doctor --json --summary` and answers in a line.
2. Ask it to prepare Orca: it walks `nexgen orca plan --json`, asking before each step.
3. The panel plugin, if the machine has a screen, is approved by you: Orca asks, you decide.
4. Check: every step of `nexgen orca plan` is `done` or `not-applicable`.

## For each further computer

Repeat steps 1 to 3 and 5. The Coordinator lives on the server, so `nexgen team offer` on a workstation proposes the Developer and a Machine bot named after that computer, and leaves the Coordinator alone.

## Before you hand it to more people

The Vault has one token and one profile for everyone. Decide who may read what before you share it.
