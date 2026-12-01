"""Load an EDP environment profile. Standard library only (used by doctor.py and conftest.py).

Precedence, lowest to highest:
  1. config/env/<profile>.env   hosts, ports, backend choices (committed, no secrets)
  2. .env                       profile choice, secrets, machine-specific values (never committed)
  3. process environment        only for keys already defined in 1 or 2, plus EDP_PROFILE
Values may reference others with ${NAME} or ${NAME:-default}. Inline comments are not supported.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

# Repo root: this file lives in <repo>/scripts/.
REPO = Path(__file__).resolve().parents[1]
# Valid profile names; each needs a config/env/<name>.env file.
PROFILES = ("local", "native", "native-wsl", "docker", "azure", "aws")
# A valid variable name: letter or underscore, then letters, digits or underscores.
_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# A reference: ${NAME} or ${NAME:-default}. Group 1 is the name, group 2 the default (or None).
_REF = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


@dataclass
class Profile:
    """A loaded profile: its name, final values, the files read and any unresolved references."""

    name: str
    values: dict[str, str]
    files: list[Path] = field(default_factory=list)
    # Variables referenced as ${NAME} that had no value and no default (doctor reports them).
    unresolved: set[str] = field(default_factory=set)


def parse_env_file(path: Path) -> dict[str, str]:
    """Read KEY=VALUE lines. Blank lines and lines starting with # are ignored."""
    values: dict[str, str] = {}
    # A missing file is not an error: .env is optional until a step needs it.
    if not path.is_file():
        return values
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        # Accept shell-style "export KEY=VALUE", so the same file can be sourced by bash.
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        # Split on the first "=" only, so values may contain "=" (for example URLs with query strings).
        key, sep, value = line.partition("=")
        key = key.strip()
        if not sep or not _KEY.fullmatch(key):
            raise ValueError(f"{path}:{number}: expected KEY=VALUE, got {raw!r}")
        value = value.strip()
        # Remove one pair of matching outer quotes: "two words" or 'x=y'.
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key] = value
    return values


def load_profile(name: str | None = None, repo: Path = REPO) -> Profile:
    """Load and expand a profile. The repo parameter lets tests point at a temporary folder."""
    dotenv_path = repo / ".env"
    dotenv = parse_env_file(dotenv_path)
    # Profile choice: explicit argument > EDP_PROFILE env var > EDP_PROFILE in .env > "local".
    name = name or os.environ.get("EDP_PROFILE") or dotenv.get("EDP_PROFILE") or "local"
    if name not in PROFILES:
        raise ValueError(f"unknown profile {name!r}; expected one of {', '.join(PROFILES)}")
    profile_path = repo / "config" / "env" / f"{name}.env"
    if not profile_path.is_file():
        raise FileNotFoundError(f"profile file not found: {profile_path}")

    # Merge: .env overrides the profile file...
    raw = {**parse_env_file(profile_path), **dotenv}
    # ...and the process environment overrides both, but only for keys already defined,
    # so unrelated shell variables don't leak into the profile.
    raw.update({key: os.environ[key] for key in raw if key in os.environ})
    raw["EDP_PROFILE"] = name
    unresolved: set[str] = set()

    def expand(value: str, depth: int = 0) -> str:
        """Replace ${NAME} and ${NAME:-default} references in one value."""

        def replace(match: re.Match[str]) -> str:
            var, default = match.group(1), match.group(2)
            # Look in the merged values first, then the process environment (for example ${HOME}).
            found = raw.get(var, os.environ.get(var, ""))
            # The value found may itself contain references; expand them, at most 10 levels deep,
            # so a cycle (A=${B}, B=${A}) can't recurse forever.
            if depth < 10 and _REF.search(found):
                found = expand(found, depth + 1)
            if found:
                return found
            # Empty or missing: use the :- default if one was given.
            if default is not None:
                return default
            # No value and no default: record it and substitute an empty string.
            unresolved.add(var)
            return ""

        return _REF.sub(replace, value)

    values = {key: expand(value) for key, value in raw.items()}
    # Record only the files that actually exist (.env may be missing).
    files = [path for path in (profile_path, dotenv_path) if path.is_file()]
    return Profile(name, values, files, unresolved)


def hostports(value: str, default_port: int) -> list[tuple[str, int]]:
    """Host/port pairs from values like mongodb://u:p@h1:1,h2:2/db, jdbc:hive2://h:1/ or 'h1,h2:2'."""
    text = (value or "").strip()
    # Empty values and local file paths have nothing to connect to.
    if not text or text.startswith("file:"):
        return []
    # jdbc:hive2://h:1/ -> hive2://h:1/
    if text.startswith("jdbc:"):
        text = text[len("jdbc:") :]
    # Drop the scheme: mongodb://... -> u:p@h1:1,h2:2/db
    if "://" in text:
        text = text.split("://", 1)[1]
    # Drop the path and query string: u:p@h1:1,h2:2/db?x=y -> u:p@h1:1,h2:2
    text = text.split("/", 1)[0].split("?", 1)[0]
    # Drop credentials (everything up to the last "@"): u:p@h1:1,h2:2 -> h1:1,h2:2
    if "@" in text:
        text = text.rsplit("@", 1)[1]
    pairs: list[tuple[str, int]] = []
    # Comma-separated hosts (Kafka brokers, Mongo replica set, Cassandra contact points).
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        # Split on the last ":"; with no numeric port, use the default port for this service.
        host, sep, port = part.rpartition(":")
        if not sep or not port.isdigit():
            host, port = part, str(default_port)
        pairs.append((host, int(port)))
    return pairs
