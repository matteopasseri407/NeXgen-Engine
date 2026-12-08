"""The folder a compose file builds `vault-mcp` from, as that file declares it.

nexgen: one-job reason="read one field of a compose file, so a deploy copies the source where the build will read it"
One job: say which directory `services.vault-mcp.build.context` names, relative to the compose file as
Docker reads it. An installation with its own compose file may build from somewhere else than the folder
that holds it, and a copy beside the file would then rebuild the old code and call it done.
"""
from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path

import yaml

from nexgen_core.i18n import t

#: `${NAME}`, `${NAME:-default}` and `${NAME-default}`, the forms a context is written with.
_VARIABLE = re.compile(r"\$\{(\w+)(?::?-([^}]*))?\}")


def declared(compose: Path, service: str, values: Mapping[str, str]) -> Path | None:
    """None when the file declares no build for the service; `ValueError` when what it declares is no folder."""
    try:
        document = yaml.safe_load(compose.read_text(encoding="utf-8"))
        build = document["services"][service]["build"]
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise ValueError(t("{compose} could not be read ({error})", compose=compose, error=type(exc).__name__)) from exc
    except (KeyError, TypeError):  # nexgen: allow reason="a file with no build for this service has no context to follow"
        return None
    named = build.get("context", ".") if isinstance(build, dict) else build
    merged = {**values, **os.environ}
    text = _VARIABLE.sub(lambda found: merged.get(found[1]) or found[2] or found[0], str(named))
    context = (compose.parent / Path(text).expanduser()).resolve()
    if "$" in text or not context.is_dir():
        raise ValueError(t("{compose} builds from '{context}', which is not a folder here", compose=compose, context=named))
    return context
