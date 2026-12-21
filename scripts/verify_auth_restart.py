"""Verify live session revocation and DuckDB persistence across a backend restart."""

from __future__ import annotations

import argparse
import os
import secrets
import socket
import subprocess
import time

import httpx
from pwdlib import PasswordHash


def _docker(*args: str, env: dict[str, str] | None = None) -> None:
    subprocess.run(["docker", *args], check=True, env=env, capture_output=True, text=True)


def _ready(client: httpx.Client) -> None:
    for _ in range(60):
        try:
            if client.get("/ready").status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise RuntimeError("Backend did not become ready")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", help="Exact local backend runtime image to verify")
    args = parser.parse_args()
    suffix = secrets.token_hex(5)
    name = f"driftlens_auth_restart_{suffix}"
    volume = f"{name}_data"
    password = secrets.token_urlsafe(32)
    env = os.environ.copy()
    env.update(
        {
            "DRIFTLENS_OWNER_USERNAME": "restart_test_owner",
            "DRIFTLENS_OWNER_PASSWORD_HASH": PasswordHash.recommended().hash(password),
            "DRIFTLENS_COOKIE_SECURE": "false",
        }
    )
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]

    volume_created = False
    container_created = False
    try:
        _docker("volume", "create", volume)
        volume_created = True
        _docker(
            "run",
            "-d",
            "--name",
            name,
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,size=201326592",
            "--memory",
            "1536m",
            "--cpus",
            "2",
            "--mount",
            f"type=volume,source={volume},target=/app/data",
            "-p",
            f"127.0.0.1:{port}:8000",
            "-e",
            "DRIFTLENS_OWNER_USERNAME",
            "-e",
            "DRIFTLENS_OWNER_PASSWORD_HASH",
            "-e",
            "DRIFTLENS_COOKIE_SECURE",
            args.image,
            env=env,
        )
        container_created = True
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5) as client:
            _ready(client)
            response = client.post(
                "/auth/login",
                json={"username": env["DRIFTLENS_OWNER_USERNAME"], "password": password},
            )
            assert response.status_code == 200
            csrf = client.get("/auth/session").json()["csrf_token"]
            response = client.post(
                "/api/v1/models",
                json={"name": "Restart verification"},
                headers={"X-CSRF-Token": csrf},
            )
            assert response.status_code == 201
            model_id = response.json()["model_id"]
            _docker("restart", name)
            _ready(client)
            assert client.get("/auth/session").status_code == 401
            response = client.post(
                "/auth/login",
                json={"username": env["DRIFTLENS_OWNER_USERNAME"], "password": password},
            )
            assert response.status_code == 200
            assert client.get(f"/api/v1/models/{model_id}").status_code == 200
            print("PASS: old session revoked; model metadata persisted across live restart")
    finally:
        if container_created:
            _docker("rm", "-f", name)
        if volume_created:
            _docker("volume", "rm", volume)


if __name__ == "__main__":
    main()
