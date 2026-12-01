"""Repo-wide pytest hooks: skip tests whose infrastructure isn't available.

Markers are declared in pyproject.toml. Service addresses come from the active profile
(EDP_PROFILE or .env), so the same test suite runs on a laptop, on native Windows and in Docker.
"""

from __future__ import annotations

import functools
import importlib.util
import os
import shutil
import socket
from pathlib import Path

import pytest

# Importable because scripts/ added to pythonpath in pyproject.toml.
from edp_env import hostports, load_profile

# Marker -> (profile variable holding the address, default port).
SERVICE_MARKERS = {
    "hdfs": ("WEBHDFS_URL", 9870),
    "hive": ("HIVE_JDBC_URL", 10000),
    "kafka": ("KAFKA_BOOTSTRAP", 9092),
    "redis": ("REDIS_URL", 6379),
    "mongo": ("MONGO_URI", 27017),
    "cassandra": ("CASSANDRA_CONTACT_POINTS", 9042),
}

# functools.cache: each helper below runs once per test session, not once per test,
# so a down service costs one timeout instead of one per marked test.


@functools.cache
def _profile_values() -> dict[str, str]:
    """Values of the active profile; empty if the profile can't be loaded (marked tests then skip)."""
    try:
        return load_profile().values
    except (OSError, ValueError):
        return {}


@functools.cache
def _service_missing(marker: str) -> str | None:
    """Return a skip reason if the marker's service isn't reachable, or None if it is."""
    var, port = SERVICE_MARKERS[marker]
    targets = hostports(_profile_values().get(var, ""), port)
    if not targets:
        return f"{marker}: {var} not set in the active profile"
    # Probe only the first host: enough to tell "service running" from "not started".
    host, target_port = targets[0]
    try:
        with socket.create_connection((host, target_port), timeout=1.5):
            return None
    except OSError as exc:
        return f"{marker} not reachable at {host}:{target_port} ({type(exc).__name__})"


@functools.cache
def _spark_missing() -> str | None:
    """Return a skip reason if PySpark or Java is missing, or None if Spark tests can run."""
    if importlib.util.find_spec("pyspark") is None:
        return "pyspark not installed"
    java_home = os.environ.get("JAVA_HOME", "")
    if not (shutil.which("java") or (java_home and Path(java_home, "bin").is_dir())):
        return "Java not found"
    return None


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """pytest hook, run after tests are collected: mark tests as skipped when their needs aren't met."""
    # Cloud tests cost money and need credentials, so they run only when explicitly enabled.
    cloud = os.environ.get("EDP_CLOUD_TESTS") == "1"
    for item in items:
        names = {mark.name for mark in item.iter_markers()}
        # The first reason found wins; `reason or ...` skips further probes once one is found.
        reason = _spark_missing() if names & {"spark", "parity"} else None
        for marker in sorted(names & SERVICE_MARKERS.keys()):
            reason = reason or _service_missing(marker)
        if names & {"azure", "aws"} and not cloud:
            reason = reason or "cloud test: set EDP_CLOUD_TESTS=1 to run"
        if reason:
            item.add_marker(pytest.mark.skip(reason=reason))
