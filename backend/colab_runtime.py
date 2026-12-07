"""Start and stop the notebook's API and optional Cloudflare tunnel."""

import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import requests

LOCAL_API = "http://127.0.0.1:8000"
TUNNEL_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def stop_process(process):
    if process is None or process.poll() is not None:
        return

    process.terminate()
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def wait_for_api(url, graph_sha, process, log_path, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Tiến trình đã dừng. Xem {log_path}.")
        try:
            response = requests.get(url + "/health", timeout=3)
            if response.ok and response.json().get("graph_sha256") == graph_sha:
                return response.json()
        except (requests.RequestException, ValueError):
            pass
        time.sleep(1)
    raise TimeoutError(f"API chưa sẵn sàng với đồ thị đã chọn. Xem {log_path}.")


def start_api(backend, work, engine, roads, graph_sha, token):
    log_path = work / "server.log"
    env = {
        **os.environ,
        "PF_ENGINE": str(engine),
        "PF_CSR": str(roads / "road.csr"),
        "PF_ROADS": str(roads),
        "PF_TOKEN": token,
    }
    command = [
        sys.executable, "-m", "uvicorn", "api:app",
        "--host", "127.0.0.1", "--port", "8000",
        "--workers", "1", "--timeout-graceful-shutdown", "5",
    ]
    with log_path.open("ab") as log:
        process = subprocess.Popen(
            command, cwd=backend, env=env, stdout=log, stderr=subprocess.STDOUT,
        )

    try:
        health = wait_for_api(LOCAL_API, graph_sha, process, log_path, timeout=300)
    except BaseException:
        stop_process(process)
        raise
    return process, health


def cloudflared_binary(work):
    installed = shutil.which("cloudflared")
    if installed:
        return Path(installed)

    binary = work / "cloudflared"
    if binary.is_file():
        return binary
    if platform.machine() not in ("x86_64", "AMD64"):
        raise RuntimeError("Cài cloudflared đúng kiến trúc rồi chạy lại.")

    url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"
    temporary = binary.with_suffix(".part")
    with requests.get(url, stream=True, timeout=(15, 90)) as response:
        response.raise_for_status()
        with temporary.open("wb") as file:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                file.write(chunk)
    temporary.chmod(0o755)
    temporary.replace(binary)
    return binary


def start_tunnel(work, graph_sha):
    binary = cloudflared_binary(work)
    log_path = work / "tunnel.log"
    with log_path.open("wb") as log:
        process = subprocess.Popen(
            [str(binary), "tunnel", "--url", LOCAL_API],
            stdout=log,
            stderr=subprocess.STDOUT,
        )

    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"Tunnel đã dừng. Xem {log_path}.")
            match = TUNNEL_URL.search(log_path.read_text(encoding="utf-8", errors="replace"))
            if match:
                public_url = match.group()
                wait_for_api(public_url, graph_sha, process, log_path, timeout=30)
                return process, public_url
            time.sleep(1)
        raise TimeoutError(f"Tunnel chưa trả URL công khai. Xem {log_path}.")
    except BaseException:
        stop_process(process)
        raise
