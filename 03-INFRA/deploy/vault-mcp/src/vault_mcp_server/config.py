from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_IGNORED_DIRS = (
    ".git",
    ".obsidian",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
)

# Non-removable floor prefixes so operators cannot expose secrets or git metadata by overriding env vars.
READ_EXCLUDE_PATH_FLOOR = ("99-SECRETS",)
WRITE_EXCLUDE_PATH_FLOOR = ("99-SECRETS", ".git")


def _get_bool(name: str, default: bool) -> bool:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    return raw_value.strip().lower() in {"1", "true", "yes", "on"}


def _get_int(name: str, default: int, *, minimum: int = 1) -> int:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    parsed = int(raw_value)
    if parsed < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    return parsed


def _get_csv(
    name: str,
    default: tuple[str, ...] = (),
    *,
    floor: tuple[str, ...] = (),
) -> tuple[str, ...]:
    raw_value = os.getenv(name)
    if raw_value is None:
        base = default
    else:
        values = tuple(part.strip() for part in raw_value.split(",") if part.strip())
        base = values or default
    if not floor:
        return base
    merged: list[str] = []
    seen: set[str] = set()
    for item in (*floor, *base):
        cleaned = item.strip()
        key = cleaned.rstrip("/\\")
        if key in seen:
            continue
        seen.add(key)
        merged.append(cleaned)
    return tuple(merged)


def _normalize_route(value: str) -> str:
    stripped = value.strip()
    if not stripped or stripped == "/":
        return "/"
    return "/" + stripped.strip("/")


def _get_clients_file(vault_root: Path) -> Path | None:
    """The clients file named by `VAULT_MCP_CLIENTS_FILE`, or None when the variable is unset.

    A named file that is missing is an error, not a fall back to the shared token: an operator who
    deleted or mistyped it would otherwise reopen the server to the one key everybody holds. The
    file must live outside the vault repository, which any writer of the vault could otherwise edit.
    """
    raw = os.getenv("VAULT_MCP_CLIENTS_FILE", "").strip()
    if not raw:
        return None
    path = Path(raw).expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"VAULT_MCP_CLIENTS_FILE does not exist: {path}")
    if path == vault_root or vault_root in path.parents:
        raise ValueError(f"VAULT_MCP_CLIENTS_FILE must live outside the vault repository: {path}")
    return path


def _environment_vault() -> tuple[Path, str | None, bool, Path | None, Path | None]:
    raw_root = os.getenv("VAULT_ROOT")
    if not raw_root:
        raise ValueError("VAULT_ROOT is required")

    vault_root = Path(raw_root).expanduser().resolve()
    if not vault_root.exists():
        raise ValueError(f"VAULT_ROOT does not exist: {vault_root}")
    if not vault_root.is_dir():
        raise ValueError(f"VAULT_ROOT is not a directory: {vault_root}")

    vault_token = os.getenv("VAULT_TOKEN", "").strip() or None
    write_enabled = _get_bool("VAULT_WRITE_ENABLED", False)
    raw_git_dir = os.getenv("VAULT_GIT_DIR", "").strip()
    git_dir = Path(raw_git_dir).expanduser().resolve() if raw_git_dir else None

    clients_file = _get_clients_file(vault_root)

    if write_enabled:
        if vault_token is None and clients_file is None:
            # The README has always said a write-enabled server never runs open; only the
            # compose file enforced it. A bare-metal run with VAULT_WRITE_ENABLED=true and
            # no VAULT_TOKEN served anyone who could reach the port a way to edit the vault.
            raise ValueError("VAULT_TOKEN is required when VAULT_WRITE_ENABLED=true")
        if git_dir is None:
            raise ValueError("VAULT_GIT_DIR is required when VAULT_WRITE_ENABLED=true")
        if not git_dir.exists():
            raise ValueError(f"VAULT_GIT_DIR does not exist: {git_dir}")
        if not git_dir.is_dir():
            raise ValueError(f"VAULT_GIT_DIR is not a directory: {git_dir}")

    return vault_root, vault_token, write_enabled, git_dir, clients_file


def _search_limits() -> tuple[int, int]:
    """The default and the largest number of results a search returns."""
    default = _get_int("DEFAULT_SEARCH_LIMIT", 10)
    largest = _get_int("MAX_SEARCH_LIMIT", max(default, 25))
    if default > largest:
        raise ValueError("DEFAULT_SEARCH_LIMIT cannot be greater than MAX_SEARCH_LIMIT")
    return default, largest


@dataclass(frozen=True, slots=True)
class Settings:
    vault_root: Path
    vault_token: str | None
    write_enabled: bool
    git_dir: Path | None
    git_author_name: str
    git_author_email: str
    host: str
    port: int
    mcp_path: str
    health_path: str
    stateless_http: bool
    json_response: bool
    allowed_origins: tuple[str, ...]
    ignored_dirs: tuple[str, ...]
    max_note_bytes: int
    cache_ttl_seconds: int
    default_search_limit: int
    max_search_limit: int
    start_here_filename: str
    include_path_prefixes: tuple[str, ...]
    exclude_path_prefixes: tuple[str, ...]
    write_exclude_path_prefixes: tuple[str, ...]
    max_write_bytes: int
    semantic_url: str | None
    semantic_enabled: bool
    semantic_max_limit: int
    clients_file: Path | None
    allow_legacy_token: bool
    probe_token: str | None = None
    stop_on_stdin_close: bool = False
    space_name: str = ""
    #: The secret this space's semantic sidecar asks for; empty keeps the header off (add-on not used).
    semantic_token: str = ""

    @classmethod
    def from_env(cls) -> "Settings":
        vault_root, vault_token, write_enabled, git_dir, clients_file = _environment_vault()

        default_search_limit, max_search_limit = _search_limits()

        # The read index excludes 99-SECRETS by default, same as the write
        # path: read_note/search on a secrets tree is exactly the recovery
        # path the vault's own rules forbid, and an operator who never set
        # EXCLUDE_PATH_PREFIXES (the first deployment did not) got a
        # secrets-searchable server while believing the exclusion applied.
        include_path_prefixes = _get_csv("INCLUDE_PATH_PREFIXES")
        exclude_path_prefixes = _get_csv(
            "EXCLUDE_PATH_PREFIXES",
            READ_EXCLUDE_PATH_FLOOR,
            floor=READ_EXCLUDE_PATH_FLOOR,
        )

        return cls(
            vault_root=vault_root,
            vault_token=vault_token,
            write_enabled=write_enabled,
            git_dir=git_dir,
            git_author_name=os.getenv("VAULT_GIT_AUTHOR_NAME", "Vault MCP").strip() or "Vault MCP",
            git_author_email=os.getenv("VAULT_GIT_AUTHOR_EMAIL", "vault-mcp@localhost").strip()
            or "vault-mcp@localhost",
            host=os.getenv("MCP_HOST", "127.0.0.1"),
            port=_get_int("MCP_PORT", 8080),
            mcp_path=_normalize_route(os.getenv("MCP_PATH", "/mcp")),
            health_path=_normalize_route(os.getenv("HEALTH_PATH", "/healthz")),
            stateless_http=_get_bool("MCP_STATELESS_HTTP", True),
            json_response=_get_bool("MCP_JSON_RESPONSE", True),
            allowed_origins=_get_csv("ALLOWED_ORIGINS"),
            ignored_dirs=_get_csv("IGNORE_DIRS", DEFAULT_IGNORED_DIRS),
            max_note_bytes=_get_int("MAX_NOTE_BYTES", 1_048_576),
            cache_ttl_seconds=_get_int("CACHE_TTL_SECONDS", 10),
            default_search_limit=default_search_limit,
            max_search_limit=max_search_limit,
            start_here_filename=os.getenv("START_HERE_FILENAME", "00-START-HERE.md").strip()
            or "00-START-HERE.md",
            include_path_prefixes=include_path_prefixes,
            exclude_path_prefixes=exclude_path_prefixes,
            write_exclude_path_prefixes=_get_csv(
                "WRITE_EXCLUDE_PATH_PREFIXES",
                WRITE_EXCLUDE_PATH_FLOOR,
                floor=WRITE_EXCLUDE_PATH_FLOOR,
            ),
            max_write_bytes=_get_int("MAX_WRITE_BYTES", 262_144),
            semantic_url=os.getenv("SEMANTIC_URL", "").strip() or None,
            semantic_enabled=_get_bool("SEMANTIC_ENABLED", False),
            semantic_max_limit=_get_int("SEMANTIC_MAX_LIMIT", 10),
            clients_file=clients_file,
            allow_legacy_token=_get_bool("VAULT_MCP_ALLOW_LEGACY_TOKEN", False),
            probe_token=os.getenv("VAULT_PROBE_TOKEN", "").strip() or None,
            stop_on_stdin_close=_get_bool("VAULT_MCP_STOP_ON_STDIN_CLOSE", False),
            space_name=os.getenv("VAULT_SPACE_NAME", "").strip(),
            semantic_token=os.getenv("SEMANTIC_TOKEN", "").strip(),
        )
