"""Search snippets: the short, redacted excerpt a search hit carries.

A snippet is orientation, not fidelity: whatever matches a secret shape is masked
before it leaves the server.
"""

from __future__ import annotations

import re


_REDACTED = "[redacted]"


#: How much of a note a search snippet may carry. A module constant so the
#: property ("orientation, not fidelity") has an address, not just a number.
SNIPPET_SIZE = 200


def _make_snippet(text: str, query: str, terms: list[str], size: int = SNIPPET_SIZE) -> str:
    lowered = text.lower()
    needle = query.lower()
    index = lowered.find(needle) if needle else -1
    if index < 0:
        for term in terms:
            index = lowered.find(term)
            if index >= 0:
                break
    if index < 0:
        snippet = text[:size]
        return _redact_snippet(snippet.strip())

    start = max(0, index - size // 3)
    end = min(len(text), start + size)
    snippet = text[start:end].strip()
    if start > 0:
        snippet = "..." + snippet
    if end < len(text):
        snippet = snippet + "..."
    return _redact_snippet(snippet)


#: Snippet redaction. A snippet is orientation, not fidelity: whatever
#: matches a secret shape is masked before it leaves the server. Narrow on
#: labelled assignments (token = ..., Bearer ...), key/credential blocks,
#: and long high-entropy runs; ordinary prose never matches any of these.
_REDACT_PATTERNS = (
    re.compile(
        r"(?i)\b(token|secret|password|passwd|api[_-]?key|access[_-]?key|"
        r"authorization|bearer)\b(\s*[:=]\s*)(\"[^\"]*\"|\S+)"
    ),
    re.compile(r"(?i)\bbearer\s+\S+"),
    re.compile(r"-----BEGIN [A-Z0-9 ]+-----.*?-----END [A-Z0-9 ]+-----", re.DOTALL),
    re.compile(r"\bAGE-SECRET-KEY-[A-Z0-9]{20,}\b"),
    # MIRROR of nexgen_core.secret_shapes.PROVIDER_TOKEN: this container ships without the engine
    # package. test_nexgen_secret_shapes.py holds both to one corpus, so a provider added there and
    # forgotten here fails the build instead of showing up in a search snippet.
    re.compile(
        r"(?<![A-Za-z0-9])(?:"
        r"AKIA[0-9A-Z]{12,}"
        r"|gh[pousr]_[A-Za-z0-9]{20,}"
        r"|github_pat_[A-Za-z0-9_]{20,}"
        r"|sk-ant-[A-Za-z0-9_-]{20,}"
        r"|sk-(?:proj|svcacct|admin)-[A-Za-z0-9_-]{20,}"
        r"|sk-[A-Za-z0-9_-]{16,}"
        r"|AGE-SECRET-KEY-1[A-Z0-9]{20,}"
        r"|hf_[A-Za-z0-9]{30,}"
        r"|npm_[A-Za-z0-9]{36}"
        r"|AIza[0-9A-Za-z_-]{30,}"
        r"|(?:sk|pk)_(?:live|test)_[A-Za-z0-9]{16,}"
        r"|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
        r")"
    ),
    re.compile(r"\b[A-Fa-f0-9]{40,}\b"),
    re.compile(r"\b[A-Za-z0-9+/_-]{43,}={0,2}\b"),
)


def _redact_snippet(text: str) -> str:
    for pattern in _REDACT_PATTERNS:
        text = pattern.sub(_REDACTED, text)
    return text
