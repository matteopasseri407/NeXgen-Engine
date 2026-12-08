"""Writes the chosen form of memory onto this computer.

One job: connect or disconnect the local notes server, set the server address under its
variable name, and record the form. Safe to run twice; no note is ever moved or removed.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.memory import choice as choices
from nexgen_core.memory import local, machine_env, record, summary
from nexgen_core.memory.choice import Choice


def _point_at_server(choice: Choice, home: Path | None) -> list[tuple[bool, str]]:
    local.disconnect(home)
    if machine_env.persist(record.URL_VARIABLE, choice.url, home):
        return [(True, t("{name} set to {url}; it reaches programs opened from now on.",
                         name=record.URL_VARIABLE, url=choice.url))]
    return [(False, t("Could not set {name} for later sessions. Run: setx {name} {url}",
                      name=record.URL_VARIABLE, url=choice.url))]


def _serve_here(home: Path | None) -> list[tuple[bool, str]]:
    local.connect(home)
    return [(True, t("The memory is served on this computer: each assistant starts it when it needs it."))]


def company_registry(vault: Path, choice: Choice, home: Path | None = None) -> str:
    """Writes the spaces registry and this computer's role, and says what happened."""
    from nexgen_core.memory import company  # needs the engine's libraries, which the installer may not have yet

    if company.write(vault, choice, home):
        return t("Memory spaces written in {path}.", path=company.registry_path(vault))
    return t("The memory spaces already say this: nothing changed.")


def apply(choice: Choice, home: Path | None = None) -> list[tuple[bool, str]]:
    """Applies the choice and returns what happened, one `(ok, line)` per step."""
    on_server = choice.where == choices.ON_SERVER
    done = _point_at_server(choice, home) if on_server else _serve_here(home)
    pending = ""
    if choice.where == choices.PREPARING:
        pending = record.COMPANY if choice.company else record.SERVER
    record.save(record.Memory(
        form=summary.form_of(choice), url=choice.url, pending=pending,
        computer=choice.computer, role=choice.role, spaces=choice.spaces,
    ), home)
    done.append((True, t("Memory form recorded: {form}.", form=summary.form_name(summary.form_of(choice)))))
    return done
