import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.backup import backup, restore
from app.config import Config
from app.db import engine_for, migrate
from app.main import create_app
from app.security import Security
from app.server import request_stop

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = "http://127.0.0.1:8000"
CODE = "fixture-code-not-a-secret"
P = "/api/v1"


class Clock:
    value = 0.0

    def __call__(self):
        return self.value


@pytest.fixture
def cfg(tmp_path):
    return Config(tmp_path / "日本語 空白", env="test")


@pytest.fixture
def client(cfg):
    with TestClient(create_app(cfg, login_code=CODE), base_url=ORIGIN) as c:
        yield c


def login(client):
    response = client.post(P + "/session", headers={"origin": ORIGIN}, json={"code": CODE})
    assert response.status_code == 201, response.text
    return {"origin": ORIGIN, "x-csrf-token": response.json()["csrf_token"]}


def query(cfg, statement):
    engine = engine_for(cfg.db)
    try:
        with engine.connect() as conn:
            return conn.execute(text(statement)).fetchall()
    finally:
        engine.dispose()


@pytest.mark.skipif(sys.platform != "win32", reason="001 requires Windows PowerShell setup")
def test_001_windows_setup(tmp_path):
    env = os.environ | {"DATA_DIR": str(tmp_path / "日本語 空白"), "APP_ENV": "test"}
    result = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                             "-File", str(ROOT / "scripts/setup.ps1")],
                            cwd=ROOT, env=env, capture_output=True, check=False, timeout=300)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert Path(env["DATA_DIR"], "app.db").exists()
    assert (ROOT / "frontend/dist/index.html").exists()


def test_002_migrate_repeat(cfg):
    migrate(cfg.db)
    migrate(cfg.db)
    assert query(cfg, "SELECT version_num FROM alembic_version") == [("0004_publications",)]
    assert query(cfg, "SELECT COUNT(*) FROM settings") == [(1,)]
    assert query(cfg, "PRAGMA foreign_keys") == [(1,)]
    assert query(cfg, "PRAGMA journal_mode")[0][0] == "wal"


def test_003_start_stop_restart(cfg):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = os.environ | {"DATA_DIR": str(cfg.data_dir), "PORT": str(port), "APP_ENV": "test",
                        "HOST": "127.0.0.1"}
    for iteration in range(2):
        command = (["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "scripts/start.ps1")]
                   if sys.platform == "win32" else [sys.executable, "-m", "app.server"])
        # stdout/stderr suppressed: one-time login codes must never be captured in artifacts.
        with subprocess.Popen(command, cwd=ROOT / "backend", env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as process:
            try:
                for _retry in range(100):
                    try:
                        result = httpx.get(f"http://127.0.0.1:{port}/api/v1/health", timeout=1, trust_env=False)
                        if result.status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    if process.poll() is not None:
                        # Only exception class / diagnostic keywords, never raw terminal output or secrets.
                        stderr = (process.stderr.read() if process.stderr else b"").decode(errors="replace")
                        diagnostics = [word for word in ("UnicodeEncodeError", "OSError", "PermissionError",
                                       "WinError 10048", "WinError 10013", "Address already in use",
                                       "Server did not start", "failed with exit code", "FileExistsError",
                                       "ModuleNotFoundError", "CommandNotFoundException", "ValueError")
                                       if word in stderr]
                        pytest.fail(f"server exited on iteration {iteration+1}, code {process.returncode}, " +
                                    ", ".join(diagnostics))
                    time.sleep(.1)
                else:
                    pytest.fail("server did not start")
                assert result.json() == {"status": "ok"}
                if (ROOT / "frontend/dist/index.html").exists():
                    assert "Affiliate Hub" in httpx.get(f"http://127.0.0.1:{port}/", trust_env=False).text
                if sys.platform == "win32":
                    stopped = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                              str(ROOT / "scripts/stop.ps1")], env=env, check=False,
                                             capture_output=True, timeout=30)
                    assert stopped.returncode == 0
                else:
                    request_stop(cfg.data_dir)
                assert process.wait(timeout=15) == 0
                assert not (cfg.data_dir / "server.json").exists()
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=5)
    assert query(cfg, "SELECT COUNT(*) FROM settings") == [(1,)]


def test_004_invalid_config_and_port(cfg, monkeypatch):
    monkeypatch.setenv("HOST", "0.0.0.0")
    with pytest.raises(ValueError):
        Config.from_env()
    monkeypatch.setenv("HOST", "127.0.0.1")
    monkeypatch.setenv("PORT", "70000")
    with pytest.raises(ValueError):
        Config.from_env()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        port = sock.getsockname()[1]
        result = subprocess.run([sys.executable, "-m", "app.server"], cwd=ROOT / "backend",
                                env=os.environ | {"PORT": str(port), "DATA_DIR": str(cfg.data_dir),
                                                  "APP_ENV": "test"}, capture_output=True, check=False, timeout=10)
        assert result.returncode != 0
        assert not cfg.db.exists()
    if sys.platform == "win32":
        system32 = Path(os.environ["SystemRoot"]) / "System32"
        powershell = system32 / "WindowsPowerShell/v1.0/powershell.exe"
        isolated = os.environ | {"PATH": str(system32), "DATA_DIR": str(cfg.data_dir)}
        missing = subprocess.run([str(powershell), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                  str(ROOT / "scripts/setup.ps1")], cwd=ROOT, env=isolated,
                                 capture_output=True, check=False, timeout=30)
        assert missing.returncode != 0
        assert b"Required tool not found" in missing.stderr + missing.stdout


def test_005_access_control(client):
    assert client.get(P + "/health").json() == {"status": "ok"}
    for endpoint in ("/settings", "/providers", "/audit-events", "/jobs/not-found", "/products"):
        assert client.get(P + endpoint).status_code == 401


def test_006_one_time_login_rate_and_expiry(client):
    for _ in range(4):
        assert client.post(P + "/session", headers={"origin": ORIGIN}, json={"code": "wrong"}).status_code == 401
    result = client.post(P + "/session", headers={"origin": ORIGIN}, json={"code": CODE})
    assert result.status_code == 201
    assert "httponly" in result.headers["set-cookie"].lower()
    assert "samesite=strict" in result.headers["set-cookie"].lower()
    assert client.post(P + "/session", headers={"origin": ORIGIN}, json={"code": CODE}).status_code == 429
    clock = Clock()
    sec = Security(CODE, clock)
    assert sec.login(CODE)[0] == 201
    assert sec.login(CODE)[0] == 401
    sec = Security(CODE, clock)
    clock.value = 300
    assert sec.login(CODE)[0] == 401


def test_007_csrf_host_origin(client):
    headers = login(client)
    body = {"provider": "template", "expected_version": 1}
    assert client.patch(P + "/settings", headers={"origin": ORIGIN}, json=body).status_code == 403
    assert client.patch(P + "/settings", headers=headers | {"origin": "https://example.com"}, json=body).status_code == 403
    assert client.get(P + "/settings", headers={"host":"example.com"}).status_code == 403
    assert client.get(P + "/settings").json()["version"] == 1


def test_008_session_lifetimes(cfg):
    clock = Clock()
    with TestClient(create_app(cfg, login_code=CODE, clock=clock), base_url=ORIGIN) as c:
        login(c)
        clock.value = 1800
        assert c.get(P + "/settings").status_code == 401
    clock.value = 0
    sec = Security(CODE, clock)
    _, token, csrf = sec.login(CODE)
    for i in range(1, 18):
        clock.value = i * 1600
        assert sec.get(token, csrf, True)
    clock.value = 28800
    assert not sec.get(token)
    with TestClient(create_app(cfg, login_code=CODE), base_url=ORIGIN) as c:
        h = login(c)
        token = c.cookies["sah_session"]
        assert c.delete(P + "/session", headers=h).status_code == 200
        assert c.get(P + "/settings").status_code == 401
    with TestClient(create_app(cfg, login_code=CODE), base_url=ORIGIN) as c:
        c.cookies.set("sah_session", token)
        assert c.get(P + "/settings").status_code == 401


def test_009_settings_registry_safety(client):
    h = login(client)
    assert client.get(P + "/settings").json()["budget_jpy"] == 0
    for fields in ({"budget_jpy":1},{"external_integrations_enabled":True},{"paid_calls_enabled":True},
                   {"publish_enabled":True},{"provider":"openai"}):
        assert client.patch(P+"/settings", headers=h,
                            json={"provider":"mock","expected_version":1}|fields).status_code == 422
    assert client.post(P+"/providers",headers=h,json={"code":"demo","name":"Demo","status":"approved"}).status_code==422
    assert client.post(P+"/providers",headers=h,json={"code":"demo","name":"Demo"}).status_code==201
    assert client.post(P+"/providers",headers=h,json={"code":"demo","name":"Demo"}).status_code==409
    assert client.patch(P+"/settings",headers=h,json={"expected_version":1,"provider":"template"}).status_code==200
    assert client.patch(P+"/settings",headers=h,json={"expected_version":1,"provider":"mock"}).status_code==409


def test_010_pause_resume_audit(client):
    h = login(client)
    first = client.post(P+"/operations/pause",headers=h,json={"reason":"fixture"}).json()
    second = client.post(P+"/operations/pause",headers=h,json={"reason":"fixture"}).json()
    assert first["version"]==second["version"]
    resumed = client.post(P+"/operations/resume",headers=h,json={"reason":"fixture","expected_version":second["version"]})
    assert resumed.status_code==200 and resumed.json()["external_integrations_enabled"] is False
    assert client.post(P+"/categories",headers=h,json={"slug":"test","name":"Fixture"}).status_code==201
    audit = client.get(P+"/audit-events").json()["items"]
    assert {"pause","resume_local","create"}.issubset({a["action"] for a in audit})
    assert all(a["actor"]=="local-admin" and a["timestamp"] for a in audit)


def test_011_backup_restore(client,cfg,tmp_path):
    h = login(client)
    client.post(P+"/categories",headers=h,json={"slug":"fixture","name":"Fixture"})
    r = client.post(P+"/operations/backup",headers=h,json={"idempotency_key":"fixture-1"})
    assert r.status_code==202 and r.json()["state"]=="succeeded",r.text
    r2 = client.post(P+"/operations/backup",headers=h,json={"idempotency_key":"fixture-1"})
    assert r2.json()["id"]==r.json()["id"]
    source = next((cfg.data_dir/"backups").iterdir())
    dest = tmp_path/"restore"
    restore(source,dest)
    restored = Config(dest,env="test")
    assert query(restored,"SELECT slug,name FROM categories")==query(cfg,"SELECT slug,name FROM categories")
    assert query(restored,"PRAGMA integrity_check")==[("ok",)]


def test_012_corrupt_restore_and_capacity(cfg,tmp_path,monkeypatch):
    migrate(cfg.db)
    source = backup(cfg.db,cfg.data_dir/"backups")
    old_bytes = cfg.db.read_bytes()
    with (source/"app.db").open("ab") as handle:
        handle.write(b"corrupt")
    with pytest.raises(ValueError):
        restore(source,tmp_path/"bad")
    assert cfg.db.read_bytes()==old_bytes
    source = backup(cfg.db,cfg.data_dir/"backups")
    manifest = source/"manifest.json"
    m = json.loads(manifest.read_text())
    m["schema"]="unknown"
    manifest.write_text(json.dumps(m))
    with pytest.raises(ValueError):
        restore(source,tmp_path/"bad2")
    def no_space(*args,**kwargs):
        raise OSError("simulated capacity failure")
    monkeypatch.setattr("app.backup.shutil.copyfile",no_space)
    source = backup(cfg.db,cfg.data_dir/"backups")
    with pytest.raises(OSError):
        restore(source,tmp_path/"bad3")
    assert not (tmp_path/"bad3").exists()
    assert query(cfg,"PRAGMA integrity_check")==[("ok",)]


def test_013_secret_redaction(client,caplog,cfg):
    h = login(client)
    secret = "TEST_SECRET_SENTINEL"
    r=client.patch(P+"/settings",headers=h,json={"expected_version":1,"provider":secret})
    assert r.status_code==422 and secret not in r.text
    events=client.get(P+"/audit-events").text
    assert secret not in events and CODE not in events and h["x-csrf-token"] not in events
    assert secret not in caplog.text and CODE not in caplog.text
    ignore=(ROOT/".gitignore").read_text()
    for pattern in (".env","local-data/","*.db","*.log",".venv/"):
        assert pattern in ignore


def test_014_interrupted_and_db_busy(cfg):
    migrate(cfg.db)
    with sqlite3.connect(cfg.db) as db:
        db.execute("INSERT INTO jobs(id,type,idempotency_key,state,attempts,created_at) VALUES ('j','backup','k','running',1,'fixture')")
    with TestClient(create_app(cfg,login_code=CODE),base_url=ORIGIN) as c:
        h=login(c)
        assert c.get(P+"/jobs/j").json()["state"]=="interrupted"
        lock=sqlite3.connect(cfg.db)
        try:
            lock.execute("BEGIN IMMEDIATE")
            result=c.post(P+"/categories",headers=h,json={"slug":"blocked","name":"Fixture"})
            assert result.status_code==503,result.text
        finally:
            lock.rollback()
            lock.close()
        assert c.get(P+"/categories").json()["total"]==0
        assert c.post(P+"/categories",headers=h,json={"slug":"blocked","name":"Fixture"}).status_code==201
        assert c.get(P+"/categories").json()["total"]==1
