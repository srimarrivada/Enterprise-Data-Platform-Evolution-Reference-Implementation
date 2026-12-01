"""Tests for scripts/edp_env.py, the profile loader used by doctor.py and conftest.py."""

from pathlib import Path

import pytest

# Importable because scripts/ is on pythonpath in pyproject.toml.
from edp_env import hostports, load_profile, parse_env_file


def write(path: Path, text: str) -> Path:
    """Create a file (and its parent folders) with the given text."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A throwaway repo with two profiles, isolated from the real repo and the real environment."""
    # Remove variables the tests rely on, so values from the developer's shell can't leak in.
    for var in ("EDP_PROFILE", "LAKE_ROOT", "REDIS_PASSWORD", "MISSING", "UNSET_VALUE"):
        monkeypatch.delenv(var, raising=False)
    write(
        tmp_path / "config/env/local.env",
        "LAKE_ROOT=file://./data/lake\nHCM_BASE_URL=http://localhost:8100\n",
    )
    # native.env covers the three reference cases: a value filled in from .env,
    # a :- default, and a reference that stays unresolved.
    write(
        tmp_path / "config/env/native.env",
        "LAKE_ROOT=hdfs://localhost:9820/edp\n"
        "REDIS_URL=redis://:${REDIS_PASSWORD}@localhost:6379/0\n"
        "SENTINEL=${MISSING:-mymaster}\n"
        "USER_DIR=${UNSET_VALUE}\n",
    )
    return tmp_path


def test_parse_env_file_handles_comments_export_and_quotes(tmp_path):
    # Comment and blank lines are skipped, "export" is accepted, outer quotes are removed,
    # "=" inside a value is kept, and an empty value is allowed.
    path = write(tmp_path / "x.env", "# comment\n\nexport A=1\nB=\"two words\"\nC='x=y'\nD=\n")
    assert parse_env_file(path) == {"A": "1", "B": "two words", "C": "x=y", "D": ""}


def test_parse_env_file_rejects_bad_lines(tmp_path):
    # A line without "=" is an error that names the file and line, not silently ignored.
    path = write(tmp_path / "x.env", "not a pair\n")
    with pytest.raises(ValueError, match="KEY=VALUE"):
        parse_env_file(path)


def test_default_profile_is_local(repo):
    # No argument, no EDP_PROFILE and no .env: falls back to "local".
    profile = load_profile(repo=repo)
    assert profile.name == "local"
    assert profile.values["LAKE_ROOT"] == "file://./data/lake"


def test_dotenv_selects_profile_and_overrides_it(repo, monkeypatch):
    # .env picks the profile, overrides a profile value and supplies the secret used in REDIS_URL.
    write(repo / ".env", "EDP_PROFILE=native\nREDIS_PASSWORD=s3cret\nLAKE_ROOT=hdfs://winhost:9820/edp\n")
    profile = load_profile(repo=repo)
    assert profile.name == "native"
    assert profile.values["LAKE_ROOT"] == "hdfs://winhost:9820/edp"
    assert profile.values["REDIS_URL"] == "redis://:s3cret@localhost:6379/0"

    # The process environment has the highest priority.
    monkeypatch.setenv("LAKE_ROOT", "hdfs://other:9820/edp")
    assert load_profile(repo=repo).values["LAKE_ROOT"] == "hdfs://other:9820/edp"


def test_defaults_and_unresolved_references(repo):
    # ${MISSING:-mymaster} falls back to its default; references with no value are reported.
    profile = load_profile("native", repo=repo)
    assert profile.values["SENTINEL"] == "mymaster"
    assert profile.unresolved == {"REDIS_PASSWORD", "UNSET_VALUE"}


def test_unknown_profile_is_rejected(repo):
    # Only the names in PROFILES are valid.
    with pytest.raises(ValueError, match="unknown profile"):
        load_profile("prod", repo=repo)


# Every kind of connection string used in config/env, with 9042 as the default port.
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # Scheme and path are removed.
        ("hdfs://localhost:9820/edp", [("localhost", 9820)]),
        # The jdbc: prefix is removed too.
        ("jdbc:hive2://localhost:10000/", [("localhost", 10000)]),
        # Credentials and query string are removed; several hosts are split on commas.
        (
            "mongodb://u:p@localhost:27017,127.0.0.2:27018/?replicaSet=mongors0",
            [("localhost", 27017), ("127.0.0.2", 27018)],
        ),
        # Bare host list without ports: each host gets the default port.
        ("127.0.0.1,127.0.0.2", [("127.0.0.1", 9042), ("127.0.0.2", 9042)]),
        # URL without a port: the default port is used.
        ("redis://:pw@localhost/0", [("localhost", 9042)]),
        # Local paths and empty values have nothing to connect to.
        ("file://./data/lake", []),
        ("", []),
    ],
)
def test_hostports(value, expected):
    assert hostports(value, 9042) == expected
