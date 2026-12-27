"""The list of jobs `nexgen local work` is given: a data file a person or their agent wrote.

One job: read the JSON list and turn it into checked `Job` rows, or say in one sentence what is wrong.
It is data and never code, and it must sit outside the folder the model works in: the commands that judge
the work come from here, so the model may not be able to edit them.

    {"jobs": [{"name": "rates", "title": "Round the instalments", "instruction": "...",
               "words": ["rate_count"], "paths": ["src/*", "tests/test_rates.py"],
               "checks": [["python", "-m", "pytest", "-q", "tests/test_rates.py"]],
               "hidden": [{"from": "hidden/test_edges.py", "to": "tests/test_edges_hidden.py",
                           "run": ["python", "-m", "pytest", "-q", "tests/test_edges_hidden.py"]}],
               "attempts": 3, "minutes": 30}]}
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from nexgen_core.i18n import t

_KEYS = {"name", "title", "instruction", "words", "checks", "hidden", "paths", "attempts", "minutes"}


class WorkError(Exception):
    """Why the work cannot start or go on; `code` is the JSON error name."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Hidden:
    """A check the model never sees: the file is in the folder only while its command runs."""

    source: Path
    target: str
    run: tuple[str, ...]


@dataclass(frozen=True)
class Job:
    name: str
    title: str
    instruction: str
    paths: tuple[str, ...]
    checks: tuple[tuple[str, ...], ...]
    words: tuple[str, ...] = ()
    hidden: tuple[Hidden, ...] = ()
    attempts: int = 3
    minutes: int = 30


def _bad(name: str, problem: str) -> WorkError:
    return WorkError("invalid_list", t("Job {name}: {problem}", name=name, problem=problem))


def _strings(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) and item.strip() for item in value)


def _inside(path: object) -> bool:
    """A relative path that stays in the folder and never names git's own files."""
    if not isinstance(path, str) or not path.strip() or "\\" in path or ":" in path:
        return False
    parts = PurePosixPath(path).parts
    return not path.startswith("/") and ".." not in parts and ".git" not in (part.lower() for part in parts)


def _hidden(rows: object, name: str, base: Path, space: Path) -> tuple[Hidden, ...]:
    found = []
    for row in rows if isinstance(rows, list) else [None]:
        if not (isinstance(row, dict) and set(row) == {"from", "to", "run"} and isinstance(row["from"], str)
                and _inside(row["to"]) and _strings(row["run"]) and row["run"]):
            raise _bad(name, t("each hidden check needs `from`, a relative `to` and `run`, a list of arguments"))
        source = (base / Path(row["from"]).expanduser()).resolve()
        if not source.is_file() or source.is_relative_to(space):
            raise _bad(name, t("the hidden check {path} must be a file outside the work folder", path=source))
        found.append(Hidden(source, row["to"], tuple(row["run"])))
    return tuple(found)


def _job(row: object, index: int, base: Path, space: Path) -> Job:
    if not isinstance(row, dict) or not isinstance(row.get("name"), str) or not row["name"].strip():
        raise _bad(f"#{index}", t("a job is a mapping with at least a `name`"))
    name = row["name"]
    if set(row) - _KEYS:
        raise _bad(name, t("unknown fields: {fields}", fields=", ".join(sorted(set(row) - _KEYS))))
    for field in ("title", "instruction"):
        if not isinstance(row.get(field), str) or not row[field].strip():
            raise _bad(name, t("`{field}` must be text", field=field))
    paths, checks = row.get("paths"), row.get("checks")
    if not (_strings(paths) and paths and all(_inside(path) for path in paths)):
        raise _bad(name, t("`paths` must list the relative paths the model may change"))
    if not (isinstance(checks, list) and checks and all(_strings(check) and check for check in checks)):
        raise _bad(name, t("`checks` must be a list of commands, each a list of arguments: without one nothing is proved"))
    if not _strings(row.get("words", [])):
        raise _bad(name, t("`words` must be a list of words"))
    numbers = {key: row[key] for key in ("attempts", "minutes") if key in row}
    if any(type(value) is not int or not 1 <= value <= 240 for value in numbers.values()):
        raise _bad(name, t("`attempts` and `minutes` are whole numbers from 1 to 240"))
    return Job(name=name, title=row["title"].strip(), instruction=row["instruction"].strip(), paths=tuple(paths),
               checks=tuple(tuple(check) for check in checks), words=tuple(row.get("words", [])),
               hidden=_hidden(row.get("hidden", []), name, base, space), **numbers)


def load(path: Path, space: Path) -> list[Job]:
    """The jobs of this list, checked against the folder they are for; `WorkError` says what is wrong."""
    path = path.resolve()
    if path.is_relative_to(space):
        raise WorkError("list_in_space", t("The list must be outside the work folder, where the model cannot edit it"))
    try:
        document = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise WorkError("invalid_list", t("{path} cannot be read as JSON: {error}", path=path, error=exc)) from exc
    rows = document.get("jobs") if isinstance(document, dict) else None
    if not isinstance(rows, list) or not rows:
        raise WorkError("invalid_list", t("{path} needs a `jobs` list", path=path))
    jobs = [_job(row, index, path.parent, space) for index, row in enumerate(rows, 1)]
    if len({job.name for job in jobs}) < len(jobs):
        raise WorkError("invalid_list", t("Two jobs have the same name"))
    return jobs
