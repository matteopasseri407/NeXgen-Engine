"""The secrets absorbed MCP entries reference: asked for, stored, materialized.

Adopting a Claude Desktop server turns its literal credentials into `${NAME}`
references, and from then on the server runs on whatever the encrypted store
holds for that name (`nexgen_core/secrets_store`). Nothing fills those values in
by itself, so the first install has to ask: this module does the asking, writes
every value create-only (a concurrent writer loses safely instead of
last-write-wins), and writes the machine's runtime file once at the end.

It lives beside `bootstrap.py` rather than inside it because the installer's own
job is prerequisites, structure and the three questions; the guided wiring is a
separate conversation that only some installs ever have. The terminal helpers are
here because this is where they are used: the install's own questions reuse
`_ask`.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core import keyboard
from nexgen_core.i18n import t
from nexgen_core.secrets_store import age_cli, materialize, operations, store
from nexgen_core.secrets_store import layout as store_layout


def _print_manual_fix(masked: list[str]) -> None:
    """Servers whose secrets were cut out with no reference to wire: the
    only signal before a runtime 401. Printed on every exit, including
    the early ones, or the fresh-host case goes silent exactly when it
    matters most."""
    if masked:
        print("  " + t("manual fix needed (secrets cut out, no reference to wire): {names}.",
                        names=", ".join(masked)))


def _ask(prompt: str, options: str) -> str:
    try:
        return keyboard.ask(f"  {prompt} [{options}]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):  # nexgen: allow reason="nobody at the terminal means an empty answer"
        return ""


def _read_secret_value(prompt: str) -> str | None:
    """One secret from the terminal: no echo, no case folding, no trimming.

    Deliberately not `_ask`: lowercasing would destroy case-sensitive
    tokens, and echo would leak them into scrollback. EOF or an empty
    value means "skip this name", never "store an empty secret".
    """
    try:
        value = keyboard.ask_hidden(f"  {prompt}: ")
    except (EOFError, KeyboardInterrupt):  # nexgen: allow reason="EOF or Ctrl-C skips this secret"
        return None
    return value or None


def _store_ready() -> bool:
    """The store can be used on this machine: the `age` program that encrypts it is installed."""
    return age_cli.available()


def _store_names() -> tuple[bool, set[str], set[str], int]:
    """Inventory without a value: (ok, shared names, this host's names, machines that can read the store).

    A store that does not exist yet is an empty one (the first write creates it); one this machine cannot
    open is not ok, and the caller says so instead of asking for values it could not keep.
    """
    try:
        held = operations.list_names(store_layout.current())
    except (age_cli.SecretsError, OSError):  # nexgen: allow reason="an unreadable store is reported, not raised"
        return False, set(), set(), 0
    return True, set(held["shared"]), set(held["this_host"]), held["machines"]


def _store_set(name: str, value: str, *, host_only: bool) -> bool:
    """Create-only write: an existing name is refused instead of overwritten, so a concurrent writer loses safely."""
    try:
        operations.set_value(store_layout.current(), name, value, this_host=host_only, create_only=True)
    except (age_cli.SecretsError, OSError):  # nexgen: allow reason="a failed write is reported per name"
        return False
    return True


def _store_materialize() -> bool:
    """Write the runtime file from the store as it is."""
    layout = store_layout.current()
    try:
        materialize.write(store.load(layout), layout)
    except (age_cli.SecretsError, OSError):  # nexgen: allow reason="the caller reports the failure"
        return False
    return True


def _materialize_best_effort() -> bool:
    """Materialize that never raises into the install flow: a failure is a
    message, not a crash, and the caller reports it."""
    try:
        return _store_materialize()
    except Exception:  # nexgen: allow reason="install step reports, never raises"
        return False


def _wire_missing(refs, missing, recipients):
    """Ask where each missing value belongs and record the outcome."""
    wired, skipped, external = [], [], []
    for name in missing:
        servers = refs[name]
        if len(servers) > 1:
            print("  " + t("warning: {name} is referenced by {count} servers ({servers}): "
                            "one value will serve all of them.",
                            name=name, count=len(servers), servers=", ".join(servers)))
            if not _ask(t("use one value anyway?"), "y / N").startswith("y"):
                skipped.append(name)
                continue
        choice = _ask(
            t("{name}: save for this host, all hosts, externally managed, or skip?", name=name),
            t("H=host (default) / A=all {hosts} / E=external / S=skip",
              hosts=f"{recipients} enrolled hosts" if recipients > 0 else "enrolled hosts"),
        )
        if choice.startswith("e"):
            external.append(name)
            continue
        if choice.startswith("s"):
            skipped.append(name)
            continue
        value = None
        if choice.startswith("a") or choice.startswith("h") or choice == "":
            value = _read_secret_value(t("value for {name} (hidden, empty skips)", name=name))
        if value is None:
            skipped.append(name)
            continue
        if _store_set(name, value, host_only=not choice.startswith("a")):
            wired.append(name)
        else:
            print("  " + t("could not store {name}: skipped.", name=name))
            skipped.append(name)
    return wired, skipped, external


def _wire_absorbed_secrets_impl(root: Path, refs: dict[str, list[str]], masked: list[str] | None = None) -> None:
    """Guided wiring for the ${NAME}s absorbed entries reference.

    Creates only: names already in the store are materialized, never
    rewritten, and overwriting stays an explicit `set` outside init.
    Skipped, externally-managed, and manually-to-fix names end up in the
    closing summary, so no server silently runs on an empty value.
    """
    masked = sorted(masked or [])
    if not _store_ready():
        _print_manual_fix(masked)
        print("  " + t("the 'age' program is not installed, so the keys cannot be stored: "
                        "install it, then run 'nexgen secret set <NAME>' for each key."))
        return
    ok, shared, host, recipients = _store_names()
    if not ok:
        _print_manual_fix(masked)
        if refs:
            print("  " + t("this host cannot open the secrets store yet (enroll first):"))
            for name in sorted(refs):
                print(f"    - {name}")
            print("  " + t("after enrollment, wire them with 'nexgen secret set <NAME>' "
                            "(add --this-host to keep one for this machine only)."))
        else:
            print("  " + t("this host cannot open the secrets store yet (enroll first)."))
        return
    missing = [n for n in sorted(refs) if n not in shared and n not in host]
    if not missing:
        if refs:
            if _materialize_best_effort():
                print("  " + t("every referenced secret is already stored: materialized."))
            else:
                print("  " + t("every referenced secret is already stored, but writing them for this machine failed: "
                                "run 'nexgen secret set <NAME>' again for one of them."))
        _print_manual_fix(masked)
        return
    wired, skipped, external = _wire_missing(refs, missing, recipients)
    materialized = _materialize_best_effort()
    print("  " + t("wired: {names}.", names=", ".join(wired) if wired else t("none")))
    if not materialized:
        print("  " + t("writing the values for this machine failed: run 'nexgen secret set <NAME>' "
                        "again for one of them before they reach the environment."))
    if skipped:
        print("  " + t("inactive until wired: {names}.", names=", ".join(skipped)))
    if external:
        print("  " + t("externally managed (not checked): {names}.", names=", ".join(external)))
    _print_manual_fix(masked)


def wire_absorbed_secrets(root: Path, refs: dict[str, list[str]], masked: list[str] | None = None) -> None:
    """Guided wiring for the ${NAME}s absorbed entries reference."""
    return _wire_absorbed_secrets_impl(root, refs, masked)
