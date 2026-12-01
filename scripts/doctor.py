#!/usr/bin/env python3
"""Check this machine against the active EDP environment profile.

    python scripts/doctor.py                                     # profile from EDP_PROFILE or .env
    python scripts/doctor.py --profile native                    # Windows side of Mode B
    python3 scripts/doctor.py --profile native-wsl --write-test  # WSL side; writes a file via WebHDFS
    python scripts/doctor.py --strict                            # services that are down count as failures

Standard library only, so it runs before anything is installed. Exits 1 if any check fails.
"""

from __future__ import annotations

import argparse
import getpass
import importlib.metadata
import importlib.util
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

# Works because Python puts this script's folder (scripts/) on sys.path.
from edp_env import PROFILES, REPO, hostports, load_profile

# Result levels. Only FAIL changes the exit code; WARN means "fix before the step that needs it".
OK, INFO, WARN, FAIL, SKIP = "OK", "INFO", "WARN", "FAIL", "SKIP"


@dataclass
class Result:
    """One line of the report: level, what was checked, what was found, and how to fix it."""

    status: str
    name: str
    detail: str
    hint: str = ""


# Every check appends here; report() prints them all at the end.
RESULTS: list[Result] = []


def add(status: str, name: str, detail: str, hint: str = "") -> None:
    RESULTS.append(Result(status, name, detail, hint))


def run(cmd: list[str], timeout: int = 20) -> tuple[int | None, str]:
    """Run a command and return (exit code, combined output). Exit code is None if it couldn't start."""
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, str(exc)
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def tcp_error(host: str, port: int, timeout: float = 2.0) -> str | None:
    """Try a TCP connection. Returns None on success, otherwise the error text."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return None
    except OSError as exc:
        return f"{type(exc).__name__}: {exc}"


def http_status(url: str) -> tuple[int | None, str]:
    """GET a URL. Returns (HTTP status, error text); status is None if the server is unreachable."""
    try:
        with urlopen(url, timeout=3) as resp:  # noqa: S310 - URL comes from the profile
            return resp.status, ""
    except HTTPError as exc:
        # The server answered with an error status (404, 500...): still report the code.
        return exc.code, str(exc)
    except (URLError, OSError) as exc:
        return None, str(exc)


# ---------------------------------------------------------------- basics


def check_basics(profile_name: str) -> None:
    """Checks for every profile: Python, venv, PYTHONPATH, repo path, git line endings, .env."""
    # In WSL, doctor runs with the system python3 (no project venv there), so skip the Python checks.
    if profile_name != "native-wsl":
        v = sys.version_info
        version = f"{v.major}.{v.minor}.{v.micro}"
        if (v.major, v.minor) == (3, 11):
            add(OK, "Python", version)
        elif (v.major, v.minor) == (3, 12):
            add(WARN, "Python", version, "Use 3.11.9: PySpark workers crash on 3.12 on Windows")
        else:
            add(FAIL, "Python", version, "Install Python 3.11.9")
        # Inside a venv, sys.prefix points at the venv and differs from the base install.
        in_venv = sys.prefix != sys.base_prefix
        add(OK if in_venv else WARN, "Virtual env", sys.prefix, "Run 'make setup' and use .venv")
        pythonpath = os.environ.get("PYTHONPATH", "")
        if "spark" in pythonpath.lower():
            add(WARN, "PYTHONPATH", pythonpath, "Project scripts unset it; unset it in manual shells too")

    # Spaces break Hadoop's Windows scripts; long paths hit the 260-character limit.
    path = str(REPO)
    if " " in path:
        add(FAIL, "Repo path", path, "Move the repo to a path without spaces, e.g. D:\\Projects\\...")
    elif len(path) > 80:
        add(WARN, "Repo path", path, "A shorter path avoids the Windows 260-character limit")
    else:
        add(OK, "Repo path", path)

    # autocrlf=true converts LF to CRLF on checkout, which breaks bash scripts in WSL and Docker.
    rc, out = run(["git", "-C", path, "config", "core.autocrlf"])
    value = out if rc == 0 else "(unset)"
    add(WARN if value == "true" else OK, "git core.autocrlf", value, "git config core.autocrlf false")

    env_file = REPO / ".env"
    add(OK if env_file.is_file() else WARN, ".env", str(env_file), "cp .env.example .env")


def java_version(java: str) -> tuple[int | None, str]:
    """Return (major version, full version text) from `java -version`."""
    # java -version prints to stderr; run() merges stdout and stderr.
    _, out = run([java, "-version"])
    match = re.search(r'version "([^"]+)"', out)
    if not match:
        return None, out.splitlines()[0] if out else "no output"
    text = match.group(1)
    # Old scheme "1.8.0_392" -> 8; new scheme "17.0.9" -> 17.
    head = text.split(".")
    digits = re.match(r"\d+", head[1] if head[0] == "1" else head[0])
    return (int(digits.group()) if digits else None), text


def check_java(profile_name: str) -> None:
    """Java is needed for Spark tests everywhere, and for Hadoop, Hive and Cassandra natively."""
    java_home = os.environ.get("JAVA_HOME", "")
    # Prefer JAVA_HOME (that's what Hadoop and Spark use), then fall back to java on PATH.
    candidates = [Path(java_home, "bin", "java.exe"), Path(java_home, "bin", "java")] if java_home else []
    java = next((str(c) for c in candidates if c.is_file()), None) or shutil.which("java")
    if not java:
        # Native Windows can't run Hadoop without Java; on a laptop Spark tests just skip.
        status = FAIL if profile_name == "native" else WARN
        add(
            status, "Java", "not found", "JDK 8 natively (Hadoop/Hive/Cassandra); Spark tests skip without it"
        )
        return
    if " " in java_home:
        add(FAIL, "JAVA_HOME", java_home, "Hadoop's Windows scripts break on spaces in JAVA_HOME")
    major, text = java_version(java)
    # Native installs are built on JDK 8; laptops may also use 17 (as in Docker and CI).
    allowed = {8} if profile_name == "native" else {8, 17}
    if major in allowed:
        add(OK, "Java", f"{text} ({java})")
    else:
        add(WARN, "Java", f"{text} ({java})", "Mode B uses JDK 8; Docker and CI use 17")


def check_pyspark() -> None:
    """PySpark must be 3.5.1 and come from the venv, not from SPARK_HOME\\python."""
    try:
        version = importlib.metadata.version("pyspark")
    except importlib.metadata.PackageNotFoundError:
        add(INFO, "PySpark", "not installed yet", "Installed with framework[spark] in P1-04")
        return
    # Where would `import pyspark` load from? It should be inside sys.prefix (the venv).
    spec = importlib.util.find_spec("pyspark")
    origin = Path(spec.origin).resolve() if spec and spec.origin else None
    inside = origin is not None and Path(sys.prefix).resolve() in origin.parents
    status = OK if version == "3.5.1" and inside else WARN
    add(status, "PySpark", f"{version} ({origin})", "Expect 3.5.1 from the venv, not SPARK_HOME\\python")


# ---------------------------------------------------------------- native Windows


def hadoop_conf(path: Path) -> dict[str, str]:
    """Read a Hadoop *-site.xml file into {property name: value}. Returns {} if unreadable."""
    try:
        root = ET.parse(path).getroot()  # noqa: S314 - local config file
    except (ET.ParseError, OSError):
        return {}
    return {
        (prop.findtext("name") or "").strip(): (prop.findtext("value") or "").strip()
        for prop in root.iter("property")
    }


def check_windows_tools(values: dict[str, str]) -> None:
    """Mode B, Windows side: Hadoop install and config, Spark install, port clashes."""
    if platform.system() != "Windows":
        add(WARN, "OS", platform.system(), "Profile 'native' is the Windows side; use native-wsl inside WSL")

    # HADOOP_HOME must be the full install (config + winutils), not just a winutils folder.
    home = os.environ.get("HADOOP_HOME", "")
    if not home:
        add(FAIL, "HADOOP_HOME", "not set", "Set it to D:\\ProgramFiles\\Hadoop\\hadoop-3.3.6")
        return
    hadoop = Path(home)
    needed = ["bin/winutils.exe", "bin/hadoop.dll", "etc/hadoop/core-site.xml", "etc/hadoop/hdfs-site.xml"]
    missing = [p for p in needed if not (hadoop / p).is_file()]
    if missing:
        hint = "HADOOP_HOME must be the full Hadoop 3.3.6 install, not D:\\hadoop-winutils"
        add(FAIL, "HADOOP_HOME", f"{home} (missing {', '.join(missing)})", hint)
        return
    add(OK, "HADOOP_HOME", home)

    core = hadoop_conf(hadoop / "etc/hadoop/core-site.xml")
    hdfs = hadoop_conf(hadoop / "etc/hadoop/hdfs-site.xml")
    # fs.default.name is the deprecated older name for fs.defaultFS.
    default_fs = core.get("fs.defaultFS") or core.get("fs.default.name", "")
    lake = values.get("LAKE_ROOT", "")
    # The NameNode RPC port in Hadoop's config must match the one the profile connects to.
    if lake.startswith("hdfs://") and default_fs:
        same_port = hostports(default_fs, 8020)[0][1] == hostports(lake, 8020)[0][1]
        add(OK if same_port else FAIL, "fs.defaultFS", default_fs, f"LAKE_ROOT is {lake}; ports must match")

    # hdfs-site.xml settings that let WSL clients use HDFS on Windows:
    # (property, expected value or None for "any value", default if unset, why it matters)
    checks = (
        ("dfs.namenode.rpc-bind-host", "0.0.0.0", None, "WSL (Airflow) can reach the NameNode"),  # noqa: S104
        ("dfs.datanode.hostname", None, None, "WSL clients are redirected to a reachable DataNode"),
        ("dfs.webhdfs.enabled", "true", "true", "the Python engine can use WebHDFS"),
    )
    for key, expected, default, why in checks:
        value = hdfs.get(key, default)
        if value is None:
            add(WARN, key, "not set", f"Needed from P1-02 so {why}")
        elif expected and value != expected:
            add(WARN, key, value, f"Expected {expected} so {why}")
        else:
            add(OK, key, value)

    # SPARK_HOME is optional: local runs use the venv's PySpark.
    spark_home = os.environ.get("SPARK_HOME", "")
    if spark_home and (Path(spark_home) / "bin" / "spark-submit.cmd").is_file():
        add(OK, "SPARK_HOME", spark_home)
    else:
        add(
            WARN, "SPARK_HOME", spark_home or "not set", "Needed for standalone/YARN evidence runs (optional)"
        )

    # Heads-up only: two different services expect port 6380.
    if tcp_error("127.0.0.1", 6380) is None:
        add(INFO, "Port 6380", "in use", "Redis replica 1 and the Celery Redis (Docker) both use 6380")


# ---------------------------------------------------------------- services

# Services to probe when their profile variable is set. "kind" chooses how to probe:
# health = GET <url>/health, webhdfs = WebHDFS REST call, redis = AUTH + PING, tcp = open a socket.
SERVICES = (
    # label, profile variable, default port, needed from, kind
    ("Mock HCM", "HCM_BASE_URL", 8100, "P0-08", "health"),
    ("HDFS NameNode RPC", "LAKE_ROOT", 8020, "P1-02", "tcp"),
    ("WebHDFS", "WEBHDFS_URL", 9870, "P1-02", "webhdfs"),
    ("MySQL", "MYSQL_ADDR", 3306, "P1-11", "tcp"),
    ("Hive Metastore", "HIVE_METASTORE_URI", 9083, "P1-11", "tcp"),
    ("HiveServer2", "HIVE_JDBC_URL", 10000, "P1-11", "tcp"),
    ("Spark Connect", "SPARK_CONNECT_ADDR", 15002, "P1-13, optional", "tcp"),
    ("MongoDB", "MONGO_URI", 27017, "P2-10", "tcp"),
    ("Redis", "REDIS_URL", 6379, "P3-03", "redis"),
    ("Redis Sentinel", "REDIS_SENTINELS", 26379, "P3-03", "tcp"),
    ("Kafka", "KAFKA_BOOTSTRAP", 9092, "P3-04", "tcp"),
    ("Cassandra", "CASSANDRA_CONTACT_POINTS", 9042, "P3-07", "tcp"),
)


def redis_ping(url: str, default_port: int) -> str | None:
    """AUTH (if the URL has a password) and PING Redis. Returns None on success, else the error."""
    parts = urlsplit(url)
    host, port = parts.hostname or "localhost", parts.port or default_port
    try:
        with socket.create_connection((host, port), timeout=2) as sock:

            def call(*args: str) -> str:
                # Encode the command in the Redis wire protocol (RESP) by hand, so no redis
                # package is needed: *<arg count>, then $<byte length> and the value for each arg.
                payload = f"*{len(args)}\r\n" + "".join(f"${len(a.encode())}\r\n{a}\r\n" for a in args)
                sock.sendall(payload.encode())
                return sock.recv(512).decode(errors="replace").strip()

            if parts.password:
                reply = call("AUTH", parts.password)
                if not reply.startswith("+OK"):
                    return f"AUTH failed ({reply}); check REDIS_PASSWORD in .env"
            reply = call("PING")
            return None if reply == "+PONG" else f"PING returned {reply}"
    except OSError as exc:
        return f"{type(exc).__name__}: {exc}"


def check_services(values: dict[str, str], strict: bool) -> None:
    """Probe every service the profile defines. Down is WARN (normal before its step) or FAIL with --strict."""
    down = FAIL if strict else WARN
    for label, var, port, phase, kind in SERVICES:
        value = values.get(var, "")
        targets = hostports(value, port)
        # Skip services this profile doesn't use, and LAKE_ROOT when it isn't HDFS (file://, abfss://...).
        if not targets or (var == "LAKE_ROOT" and not value.startswith("hdfs://")):
            continue
        hint = f"Needed from {phase}"
        if kind == "health":
            code, err = http_status(value.rstrip("/") + "/health")
            add(
                OK if code == 200 else down, label, value if code == 200 else f"{value} ({err or code})", hint
            )
        elif kind == "webhdfs":
            # Status of the HDFS root: proves the NameNode's REST API is up.
            code, err = http_status(f"{value.rstrip('/')}/webhdfs/v1/?op=GETFILESTATUS")
            add(
                OK if code == 200 else down, label, value if code == 200 else f"{value} ({err or code})", hint
            )
        elif kind == "redis":
            err = redis_ping(value, port)
            # Mask the password before printing the URL.
            shown = re.sub(r"//:[^@]*@", "//:***@", value)
            add(OK if err is None else down, label, shown if err is None else f"{shown} ({err})", hint)
        else:
            # Plain TCP: every host in a multi-host value (brokers, replicas) must be reachable.
            errors = [f"{h}:{p} {e}" for h, p in targets if (e := tcp_error(h, p))]
            shown = ",".join(f"{h}:{p}" for h, p in targets)
            add(down if errors else OK, label, "; ".join(errors) if errors else shown, hint)


# ---------------------------------------------------------------- WSL side


def webhdfs_write(values: dict[str, str]) -> None:
    """Write and delete a test file through WebHDFS, the full path a WSL client uses."""
    base = values.get("WEBHDFS_URL", "").rstrip("/")
    if not base:
        add(SKIP, "WebHDFS write", "WEBHDFS_URL not set")
        return
    user = values.get("HDFS_USER") or getpass.getuser()
    # Random name, so concurrent or leftover runs never collide.
    path = f"/user/{user}/.edp-doctor-{uuid.uuid4().hex[:8]}"
    try:
        # Step 1: ask the NameNode to create the file. It answers 307 with the DataNode URL to
        # upload to. urllib doesn't follow redirects for PUT, so the 307 arrives as an HTTPError.
        location = ""
        try:
            urlopen(Request(f"{base}/webhdfs/v1{path}?op=CREATE&user.name={user}", method="PUT"), timeout=10)  # noqa: S310
        except HTTPError as exc:
            if exc.code != 307:
                raise
            location = exc.headers.get("Location", "")
        # A redirect to localhost is the classic misconfiguration: from WSL, "localhost" is WSL itself.
        datanode = urlsplit(location).hostname or "?"
        if datanode in ("localhost", "127.0.0.1"):
            hint = (
                "Set dfs.datanode.hostname in hdfs-site.xml to the Windows IP (or edp-winhost); restart HDFS"
            )
            add(FAIL, "WebHDFS write", f"DataNode redirect points to {datanode}", hint)
            return
        # Step 2: upload the content to the DataNode. Step 3: delete the test file.
        urlopen(Request(location, data=b"edp", method="PUT"), timeout=10)  # noqa: S310
        urlopen(Request(f"{base}/webhdfs/v1{path}?op=DELETE&user.name={user}", method="DELETE"), timeout=10)  # noqa: S310
        add(OK, "WebHDFS write", f"created and deleted {path} via DataNode {datanode}")
    except (HTTPError, URLError, OSError) as exc:
        hint = "Open firewall ports 9864/9866; HDFS_USER must be allowed to write /user/<user>"
        add(FAIL, "WebHDFS write", str(exc), hint)


def check_wsl(values: dict[str, str], write_test: bool) -> None:
    """Mode B, WSL side: winhost name, Airflow venv, SSH to Windows, optional WebHDFS write."""
    if platform.system() != "Linux":
        add(WARN, "OS", platform.system(), "Run inside WSL: python3 scripts/doctor.py --profile native-wsl")
        return
    # "winhost" is a hosts-file alias for the Windows machine, written by wsl_winhost.sh.
    host = values.get("WIN_SSH_HOST", "winhost")
    try:
        ip = socket.gethostbyname(host)
    except OSError:
        add(FAIL, host, "does not resolve", "bash scripts/native/wsl_winhost.sh (after every WSL restart)")
        return
    add(OK, host, ip)
    # In WSL's default NAT mode, the nameserver in resolv.conf is the Windows host. If winhost
    # resolves elsewhere, the IP changed after a WSL restart and the alias is stale.
    resolv = Path("/etc/resolv.conf")
    lines = resolv.read_text().splitlines() if resolv.is_file() else []
    nameserver = next((line.split()[1] for line in lines if line.startswith("nameserver ")), "")
    if nameserver and nameserver != ip:
        add(WARN, f"{host} IP", f"{ip}, but the Windows host is {nameserver}", "Re-run wsl_winhost.sh")

    # Airflow (WSL) must use the same Python minor version as the Windows jobs it triggers.
    airflow_python = Path.home() / "edp-airflow" / "bin" / "python"
    if airflow_python.is_file():
        _, out = run([str(airflow_python), "--version"])
        add(OK if "3.11" in out else WARN, "Airflow venv", out, "Must be Python 3.11 to match Windows")
    else:
        add(INFO, "Airflow venv", "~/edp-airflow not created yet", "Created in P1-13")

    # Airflow runs data jobs on Windows over SSH, so key-based login must work without a prompt.
    user = values.get("WIN_USER", "")
    key = Path(values.get("WIN_SSH_KEY") or "~/.ssh/edp_windows").expanduser()
    if not user:
        add(INFO, "SSH to Windows", "WIN_USER not set in .env", "Needed from P1-13 (ssh task runner)")
    elif not key.is_file():
        add(
            INFO,
            "SSH key",
            f"{key} missing",
            'Needed from P1-13: ssh-keygen -t ed25519 -f ~/.ssh/edp_windows -N ""',
        )
    else:
        # BatchMode: fail instead of asking for a password; accept-new: trust the host key on first use.
        rc, out = run(
            [
                "ssh",
                "-o",
                "BatchMode=yes",
                "-o",
                "ConnectTimeout=5",
                "-o",
                "StrictHostKeyChecking=accept-new",
                "-i",
                str(key),
                f"{user}@{host}",
                "echo edp-ok",
            ]
        )
        ok = rc == 0 and "edp-ok" in out
        hint = "OpenSSH Server running? Key in authorized_keys (admins: administrators_authorized_keys)?"
        add(OK if ok else FAIL, "SSH to Windows", f"{user}@{host}" + ("" if ok else f" ({out[-120:]})"), hint)

    if write_test:
        webhdfs_write(values)


# ---------------------------------------------------------------- docker and cloud


def check_docker() -> None:
    """Mode C: Docker engine running and Compose v2 available."""
    if not shutil.which("docker"):
        add(WARN, "Docker", "not found", "Needed for Mode C only")
        return
    # docker info only succeeds when the engine (Docker Desktop) is running.
    rc, out = run(["docker", "info", "--format", "{{.ServerVersion}}"])
    add(OK if rc == 0 else FAIL, "Docker engine", out if rc == 0 else "not running", "Start Docker Desktop")
    rc, out = run(["docker", "compose", "version", "--short"])
    add(OK if rc == 0 else FAIL, "Docker Compose", out, "Update Docker Desktop (Compose v2.24+)")


def check_clis(profile_name: str) -> None:
    """Mode D: the cloud command-line tools are installed (credentials are checked in the cloud steps)."""
    tools = {"azure": ("az", "terraform", "databricks"), "aws": ("aws", "terraform")}[profile_name]
    for tool in tools:
        path = shutil.which(tool)
        add(OK if path else WARN, tool, path or "not found", "Install before the cloud steps")


# ---------------------------------------------------------------- report


def report() -> int:
    """Print the results as an aligned table, then a count per level. Returns 1 if anything FAILed."""
    width = max(len(r.name) for r in RESULTS)
    for r in RESULTS:
        print(f"{r.status:<4}  {r.name:<{width}}  {r.detail}")
        # Show the fix hint only for lines that need attention.
        if r.hint and r.status != OK:
            print(f"{'':<4}  {'':<{width}}  -> {r.hint}")
    counts = {s: sum(r.status == s for r in RESULTS) for s in (OK, INFO, WARN, FAIL, SKIP)}
    print("\n" + "  ".join(f"{s} {n}" for s, n in counts.items() if n))
    return 1 if counts[FAIL] else 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--strict", action="store_true", help="services that are down count as failures")
    parser.add_argument(
        "--write-test", action="store_true", help="native-wsl: write and delete a file via WebHDFS"
    )
    args = parser.parse_args()

    # A broken profile (bad line, unknown name, missing file) stops here with one clear FAIL.
    try:
        profile = load_profile(args.profile)
    except (OSError, ValueError) as exc:
        print(f"FAIL  profile: {exc}")
        return 1
    name, values = profile.name, profile.values
    files = ", ".join(str(f.relative_to(REPO)) for f in profile.files)
    add(OK, "Profile", f"{name} ({files})")
    if profile.unresolved:
        add(
            INFO, "Unset values", ", ".join(sorted(profile.unresolved)), "Fill in .env when a step needs them"
        )

    # Which checks run depends on the profile.
    check_basics(name)
    if name in ("local", "native"):
        check_java(name)
        check_pyspark()
    if name == "native":
        check_windows_tools(values)
    if name == "native-wsl":
        check_wsl(values, args.write_test)
    if name in ("local", "native", "native-wsl"):
        check_services(values, args.strict)
    if name == "docker":
        check_docker()
        # Compose service names (namenode, kafka-1...) only resolve inside the Docker network.
        add(SKIP, "Services", "compose service names resolve inside the Docker network only")
    if name in ("azure", "aws"):
        check_clis(name)
    return report()


if __name__ == "__main__":
    sys.exit(main())
