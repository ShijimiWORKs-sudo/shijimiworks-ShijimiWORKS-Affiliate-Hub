"""Single-process launcher and safe local stop-file protocol."""
import json
import os
import socket
import threading
from pathlib import Path
from uuid import uuid4

import uvicorn

from .config import Config
from .main import create_app


def run():
    cfg = Config.from_env()
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    pid_file = cfg.data_dir / "server.json"
    stop_file = cfg.data_dir / "stop.json"
    # Verify bind before any DB migration; never choose a random external port.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", cfg.port))
    instance = uuid4().hex
    with pid_file.open("x", encoding="utf-8") as stream:
        json.dump({"pid": os.getpid(), "instance": instance, "port": cfg.port}, stream)
    done = threading.Event()
    server = uvicorn.Server(uvicorn.Config(create_app(cfg), host="127.0.0.1",
                                           port=cfg.port, access_log=False, proxy_headers=False))

    def monitor():
        while not done.wait(.25):
            try:
                if json.loads(stop_file.read_text(encoding="utf-8")).get("instance") == instance:
                    server.should_exit = True
                    return
            except (OSError, ValueError):
                continue

    worker = threading.Thread(target=monitor, daemon=True)
    worker.start()
    try:
        server.run()
        if not server.started:
            raise RuntimeError("Server did not start")
    finally:
        done.set()
        worker.join(timeout=1)
        pid_file.unlink(missing_ok=True)
        stop_file.unlink(missing_ok=True)


def request_stop(data_dir: Path):
    pid_file = data_dir / "server.json"
    state = json.loads(pid_file.read_text(encoding="utf-8"))
    tmp = data_dir / "stop.tmp"
    tmp.write_text(json.dumps({"instance": state["instance"]}), encoding="utf-8")
    os.replace(tmp, data_dir / "stop.json")


if __name__ == "__main__":
    run()
