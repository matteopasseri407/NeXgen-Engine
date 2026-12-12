"""The tool calls a model writes as text, found and taken out of its answer.

One job: read an assistant answer for the calls a local model types instead of asking for
them (Qwen's `<tool_call><function=NAME>...` block, whole or broken, and the JSON form
`{"name": ..., "arguments": ...}` inside `<tool_call>`), so `gate_chat` can run the ones the
gate offers and keep the rest out of the person's chat. A bot told to reply with `orca ...`
commands has no shell: the model writes the command into its answer, and today the person
sees it.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

#: Where one written call begins and ends; a block with no closing tag is still one call.
START = re.compile(r"<tool_call\b", re.IGNORECASE)
END = re.compile(r"</tool_call\s*>", re.IGNORECASE)
#: The function line: a well-formed call ends it with `>`, a broken one runs to the end of the line.
FUNCTION = re.compile(r"<function\s*=\s*([^\n<]*)", re.IGNORECASE)
#: A parameter in either spelling a model writes: `<parameter=key>` and `<parameter name="key">`.
PARAMETER = re.compile(r"<parameter\s*=\s*[\"']?([\w.-]+)[\"']?[^>\n]*>?"
                       r"|<parameter\s+name\s*=\s*[\"']([\w.-]+)[\"'][^>\n]*>?", re.IGNORECASE)
CLOSING = re.compile(r"</(?:parameter|function|tool_call)\s*>", re.IGNORECASE)
#: A word of the command line inside `<function=...>`: a quoted one keeps its spaces, `''` is one quote.
WORD = re.compile(r"'((?:[^']|'')*)'|\"((?:[^\"]|\"\")*)\"|(\S+)")
#: What a broken block may leave behind: none of it may reach the person.
LEFTOVER = re.compile(r"<function\s*=[^\n]*|</?(?:tool_call|parameter|function)\b[^>]*>?", re.IGNORECASE)
#: The parameter names that carry what the model meant to say to the person.
PERSON_KEYS = ("body", "text", "message")


@dataclass(frozen=True)
class TextCall:
    """One call written as text: the function name, its arguments, and the words meant for the person."""

    name: str
    arguments: dict[str, object]
    person_text: str | None


@dataclass(frozen=True)
class Scan:
    """What one answer held: the calls written as text, and the answer with every call taken out."""

    calls: tuple[TextCall, ...]
    reply: str


def scan(content: str) -> Scan:
    """The calls a model wrote as text, and the same answer with those calls removed."""
    calls: list[TextCall] = []
    pieces: list[str] = []
    cursor = 0
    for start, end in _spans(content):
        pieces.append(content[cursor:start])
        calls.append(_parse(content[start:end]))
        cursor = end
    pieces.append(content[cursor:])
    found = tuple(call for call in calls if call.name)
    return Scan(found, LEFTOVER.sub("", "".join(pieces)).strip())


def person_text(calls: tuple[TextCall, ...] | list[TextCall]) -> str | None:
    """What the calls meant to say to the person, once each and in the order the model wrote them."""
    said: list[str] = []
    for call in calls:
        text = (call.person_text or "").strip()
        if text and text not in said:
            said.append(text)
    return "\n\n".join(said) or None


def _spans(content: str) -> list[tuple[int, int]]:
    """The start and end of every written call; one with no closing tag runs to the next call or the end."""
    spans: list[tuple[int, int]] = []
    position = 0
    while start := START.search(content, position):
        close, following = END.search(content, start.end()), START.search(content, start.end())
        if close and (following is None or close.start() < following.start()):
            end = close.end()
        else:
            end = following.start() if following else len(content)
        spans.append((start.start(), end))
        position = end
    return spans


def _parse(block: str) -> TextCall:
    """One block as a call: its JSON form first, then the function tag with its parameters."""
    call = _json_call(block)
    if call is not None:
        return call
    match = FUNCTION.search(block)
    if match is None:
        return TextCall("", {}, None)
    words = _words(match.group(1).rstrip(">").strip())
    if not words:
        return TextCall("", {}, None)
    arguments: dict[str, object] = _cli_arguments(words[1:])
    arguments.update(_parameters(block))
    return TextCall(words[0].strip("'\""), arguments, _person_in(arguments))


def _json_call(block: str) -> TextCall | None:
    """The call in the JSON form some models write inside the block, or None."""
    decoder = json.JSONDecoder()
    for brace in re.finditer(r"\{", block):
        try:
            found, _ = decoder.raw_decode(block, brace.start())
        except ValueError:  # nexgen: allow reason="a brace in the block that is not a JSON object is not a call"
            continue
        if not isinstance(found, dict) or not isinstance(found.get("name"), str):
            continue
        raw = found.get("arguments", found.get("parameters", {}))
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except ValueError:  # nexgen: allow reason="arguments written as a string that is not JSON are the words inside it"
                raw = {"text": raw}
        arguments = raw if isinstance(raw, dict) else {}
        return TextCall(found["name"], arguments, _person_in(arguments))
    return None


def _person_in(arguments: dict[str, object]) -> str | None:
    """The words for the person inside a call's arguments, if it carries any."""
    for key in PERSON_KEYS:
        value = arguments.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return None


def _words(text: str) -> list[str]:
    """The words of a command line: a quoted one keeps its spaces, and `''` inside it is one quote."""
    words: list[str] = []
    for match in WORD.finditer(text):
        single, double, bare = match.groups()
        if single is not None:
            words.append(single.replace("''", "'"))
        elif double is not None:
            words.append(double.replace('""', '"'))
        else:
            words.append(bare)
    return words


def _cli_arguments(words: list[str]) -> dict[str, str]:
    """The `--name value` pairs of a command line: the model writes a shell command as its call."""
    arguments: dict[str, str] = {}
    index = 0
    while index < len(words):
        word = words[index]
        if (word.startswith("--") and len(word) > 2 and index + 1 < len(words)
                and not words[index + 1].startswith("--")):
            arguments.setdefault(word[2:], words[index + 1])
            index += 2
        else:
            index += 1
    return arguments


def _parameters(block: str) -> dict[str, str]:
    """The parameters in a block, with the closing tag optional because a broken call leaves it out."""
    matches = list(PARAMETER.finditer(block))
    arguments: dict[str, str] = {}
    for number, match in enumerate(matches):
        end = matches[number + 1].start() if number + 1 < len(matches) else len(block)
        value = CLOSING.split(block[match.end():end], maxsplit=1)[0].strip()
        if value:
            arguments[match.group(1) or match.group(2)] = value
    return arguments
