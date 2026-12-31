"""Before a note is merged or archived, the model reads all of it.

One job: ask again, with the whole text of the notes involved, for every operation that makes a
note go away. A long text goes in several parts and every part must say yes. No clear yes, or a
text too long to read whole, and the operation is not proposed; the diary says why.
"""
from __future__ import annotations

from collections.abc import Callable

from nexgen_core.errors import NexgenError
from nexgen_core.i18n import t
from nexgen_core.vault import dream_usage
from nexgen_core.vault.dream_ops import Operation, parse_reply
from nexgen_core.vault.dream_prompt import build_reading_prompt
from nexgen_core.vault.dream_sources import Collected

PART_CHARS = 12_000
MAX_PARTS = 4
REMOVES_A_NOTE = ("unisci", "archivia")


def parts(text: str) -> list[str]:
    """The whole text in pieces of at most `PART_CHARS`, cut at line ends where there are any."""
    found, current = [], ""
    for line in text.splitlines(keepends=True):
        while line:
            room = PART_CHARS - len(current)
            if len(line) <= room:
                current, line = current + line, ""
            elif len(line) <= PART_CHARS or not room:
                found.append(current)
                current = ""
            else:
                current, line = current + line[:room], line[room:]
    return found + [current] if current else found


def _whole(operation: Operation, texts: dict[str, str]) -> str:
    """The full text of every note the operation involves, the one that goes first."""
    payload = operation.payload
    rels = [payload["rel"]] if operation.kind == "archivia" else [payload["source_rel"], payload["target_rel"]]
    return "".join(f"### {rel}\n{texts[rel]}\n\n" for rel in rels)


def _read_one(operation: Operation, pieces: list[str], ask: Callable[[str], str], calls: list[dict]) -> None:
    """Show each part in turn and stop at the first that does not say yes."""
    for number, piece in enumerate(pieces, start=1):
        calls.append(dream_usage.spent())
        try:
            reply, calls[-1] = dream_usage.read(ask(build_reading_prompt(
                operation.kind, piece, number, len(pieces))))
            answer = parse_reply(reply)
        except NexgenError as exc:
            # nothing was judged: the empty fingerprints keep this from counting as a decision
            operation.status, operation.fingerprints = "skipped", {}
            operation.reason = t("The model could not read the whole note ({error}).", error=exc)
            return
        if not answer or answer[0].get("confirm") is not True:
            why = " ".join(str(answer[0].get("why") or "").split())[:240] if answer else ""
            operation.status = "invalid"
            operation.reason = t("The model read the whole note and did not confirm. {why}", why=why).strip()
            return


def confirm(operations: list[Operation], collected: Collected, ask: Callable[[str], str]) -> list[dict]:
    """Judge every removal on the full text; return the record of each model call made."""
    texts = {note.rel: note.text for note in collected.notes}
    calls: list[dict] = []
    for operation in operations:
        if operation.status != "valid" or operation.kind not in REMOVES_A_NOTE:
            continue
        pieces = parts(_whole(operation, texts))
        if len(pieces) > MAX_PARTS:
            operation.status = "invalid"
            operation.reason = t("The note is too long to be read whole ({parts} parts, at most {limit}).",
                                 parts=len(pieces), limit=MAX_PARTS)
            continue
        _read_one(operation, pieces, ask, calls)
    return calls
