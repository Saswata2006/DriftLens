"""Exercise recovery against the disposable Compose project created by browser verification."""

from __future__ import annotations

import http.cookiejar
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "http://127.0.0.1:8000"
FRONTEND = "http://127.0.0.1:3000"


def main(project: str) -> None:
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def call(path: str, *, method: str = "GET", body: dict | None = None, csrf: str = ""):
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        if csrf:
            headers["X-CSRF-Token"] = csrf
        request = urllib.request.Request(API + path, data=data, headers=headers, method=method)
        try:
            with opener.open(request, timeout=20) as response:
                payload = response.read()
                return response.status, json.loads(payload) if payload else None
        except urllib.error.HTTPError as error:
            return error.code, None
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            return 0, None

    def docker(*args: str) -> str:
        result = subprocess.run(
            [os.environ.get("DOCKER_CLI", "docker"), "compose", "-p", project, *args],
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout.strip()

    assert call("/api/v1/ops/backups", method="POST")[0] == 401
    oversized = urllib.request.Request(
        API + "/auth/login",
        data=b"{}",
        headers={"Content-Type": "application/json", "Content-Length": "54525953"},
        method="POST",
    )
    try:
        opener.open(oversized, timeout=10)
        raise AssertionError("Oversized request was accepted")
    except urllib.error.HTTPError as error:
        assert error.code == 413
    assert (
        call(
            "/auth/login",
            method="POST",
            body={
                "username": os.environ["DRIFTLENS_OWNER_USERNAME"],
                "password": os.environ["PLAYWRIGHT_OWNER_PASSWORD"],
            },
        )[0]
        == 200
    )
    csrf = call("/auth/session")[1]["csrf_token"]
    models = call("/api/v1/models")[1]
    runs = call("/api/v1/runs")[1]
    assert runs["total"] > 0
    assert call("/api/v1/ops/backups", method="POST")[0] == 403
    code, result = call("/api/v1/ops/backups", method="POST", csrf=csrf)
    assert code == 200
    artifact = result["artifact"]
    source = f"/app/data/backups/{artifact}"
    restored = "/app/data/d2-isolated-recovery.duckdb"
    docker(
        "exec",
        "-T",
        "backend",
        "python",
        "-c",
        "import sys; from pathlib import Path; "
        "from backend.storage.backup import verify_backup; "
        "print(verify_backup(Path(sys.argv[1])))",
        source,
    )
    restore_started = time.perf_counter()
    docker(
        "exec",
        "-T",
        "backend",
        "python",
        "-c",
        "import sys; from pathlib import Path; "
        "from backend.storage.backup import restore_backup; "
        "print(restore_backup(Path(sys.argv[1]), Path(sys.argv[2])))",
        source,
        restored,
    )
    restore_seconds = time.perf_counter() - restore_started
    restored_runs = docker(
        "exec",
        "-T",
        "backend",
        "python",
        "-c",
        "import duckdb; "
        "print(duckdb.connect('/app/data/d2-isolated-recovery.duckdb', read_only=True)"
        ".execute('select count(*) from monitoring_runs').fetchone()[0])",
    )
    assert int(restored_runs) >= runs["total"]

    docker("stop", "backend")
    with opener.open(FRONTEND + "/", timeout=10) as response:
        assert response.status == 200
        assert response.url.endswith("/login")
    readiness_started = time.perf_counter()
    docker("start", "backend")
    for _ in range(60):
        if call("/ready")[0] == 200:
            break
        time.sleep(1)
    else:
        raise AssertionError("Backend did not become ready after restart")
    ready_seconds = time.perf_counter() - readiness_started
    assert call("/auth/session")[0] == 401
    assert (
        call(
            "/auth/login",
            method="POST",
            body={
                "username": os.environ["DRIFTLENS_OWNER_USERNAME"],
                "password": os.environ["PLAYWRIGHT_OWNER_PASSWORD"],
            },
        )[0]
        == 200
    )
    assert call("/api/v1/models")[1] == models
    assert call("/api/v1/runs")[1] == runs
    with opener.open(FRONTEND + "/", timeout=10) as response:
        assert response.status == 200
        assert response.url == FRONTEND + "/"
    print(
        f"D2 disposable stack PASS: restored_runs={restored_runs}, "
        f"restore_seconds={restore_seconds:.2f}, restart_to_ready_seconds={ready_seconds:.2f}"
    )


if __name__ == "__main__":
    main(sys.argv[1])
