import logging
import secrets
import sqlite3
import threading
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError

from .analytics import register as register_analytics
from .backup import backup
from .config import Config
from .content import register as register_content
from .db import engine_for, migrate
from .products import register as register_products
from .publications import register as register_publications
from .security import Security

P = "/api/v1"
COOKIE = "sah_session"
log = logging.getLogger("sah")


def now():
    return datetime.now(UTC).isoformat()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Login(Input):
    code: str = Field(min_length=1, max_length=128)


class SettingsPatch(Input):
    expected_version: int = Field(ge=1)
    budget_jpy: Literal[0] = 0
    provider: Literal["mock", "template"]
    timezone: Literal["Asia/Tokyo"] = "Asia/Tokyo"
    external_integrations_enabled: Literal[False] = False
    paid_calls_enabled: Literal[False] = False
    publish_enabled: Literal[False] = False


class Reason(Input):
    reason: str = Field(min_length=1, max_length=200)


class Resume(Reason):
    expected_version: int = Field(ge=1)


class Provider(Input):
    code: str = Field(pattern=r"^[a-z0-9_-]{1,50}$")
    name: str = Field(min_length=1, max_length=120)
    status: Literal["not_registered", "pending", "suspended"] = "not_registered"


class ProviderUpdate(Provider):
    expected_version: int = Field(ge=1)


class Channel(Input):
    kind: Literal["web", "x"]
    label: str = Field(min_length=1, max_length=120)
    status: Literal["draft", "suspended"] = "draft"


class ChannelUpdate(Channel):
    expected_version: int = Field(ge=1)


class Category(Input):
    slug: str = Field(pattern=r"^[a-z0-9_-]{1,80}$")
    name: str = Field(min_length=1, max_length=80)
    enabled: bool = True
    prohibited: bool = False


class CategoryUpdate(Category):
    expected_version: int = Field(ge=1)


class Permission(Input):
    status: Literal["pending", "blocked"]


class BackupRequest(Input):
    idempotency_key: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")


def fail(request: Request, status: int, code: str, message: str, details=None):
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message,
                        "details": details or [], "request_id": getattr(request.state, "request_id", "unknown")}})


def error(status: int, code: str, message: str):
    raise HTTPException(status, {"code": code, "message": message})


def create_app(config: Config | None = None, *, login_code: str | None = None, clock=time.monotonic):
    cfg = config or Config.from_env()
    engine = engine_for(cfg.db)
    code = login_code or secrets.token_urlsafe(24)
    # Auth starts at server startup, not during module import.
    sec: Security
    job_lock = threading.Lock()

    @asynccontextmanager
    async def lifespan(_):
        nonlocal sec
        migrate(cfg.db)
        with engine.begin() as conn:
            conn.execute(text("UPDATE jobs SET state='interrupted', finished_at=:t, error_code='INTERRUPTED' "
                              "WHERE state IN ('queued','running')"), {"t": now()})
        with engine.begin() as conn:
            conn.execute(text("UPDATE exports SET status='failed',error_code='INTERRUPTED' WHERE status='running'"))
        sec = Security(code, clock)
        if login_code is None:
            # Interactive terminal only; startup script does not redirect stdout to files.
            print("One-time login code (valid for 5 minutes): " + code, flush=True)
        yield
        engine.dispose()

    app = FastAPI(title="ShijimiWORKS Affiliate Hub", version="0.6.0", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        request.state.request_id = uuid4().hex
        path = request.url.path
        method = request.method
        if request.headers.get("host") != f"127.0.0.1:{cfg.port}":
            return fail(request, 403, "HOST_DENIED", "ローカル接続のみ許可されています。")
        if method not in {"GET", "HEAD", "OPTIONS"} and request.headers.get("origin") != cfg.origin:
            return fail(request, 403, "ORIGIN_DENIED", "同一オリジンのみ許可されています。")
        if path.startswith(P + "/") and path not in {P + "/health", P + "/session"}:
            token = request.cookies.get(COOKIE)
            if not sec.get(token):
                return fail(request, 401, "AUTH_REQUIRED", "ログインしてください。")
            if method not in {"GET", "HEAD", "OPTIONS"} and not sec.get(
                    token, request.headers.get("x-csrf-token"), True):
                return fail(request, 403, "CSRF_DENIED", "操作が拒否されました。")
        if path in {P + "/imports/preview", P + "/metrics/import"} and method == "POST":
            length = request.headers.get("content-length", "")
            if not length.isdecimal() or int(length) > 5 * 1024 * 1024 + 64 * 1024:
                return fail(request, 413, "FILE_TOO_LARGE", "5MiB以内にしてください。")
        try:
            response = await call_next(request)
        except OperationalError:
            log.warning("database unavailable request_id=%s", request.state.request_id)
            response = fail(request, 503, "DB_UNAVAILABLE", "データベースを利用できません。")
        except Exception:  # noqa: BLE001 - security boundary intentionally masks internal errors
            # Never emit exception message, body, headers, or stack containing secrets.
            log.error("internal failure request_id=%s", request.state.request_id)
            response = fail(request, 500, "INTERNAL", "内部エラーが発生しました。")
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = ("default-src 'self'; object-src 'none'; "
                                                         "frame-ancestors 'none'; base-uri 'none'")
        return response

    @app.exception_handler(RequestValidationError)
    async def validation(request: Request, exc: RequestValidationError):
        # Only field locations (not submitted values).
        details = [{"field": ".".join(str(x) for x in e["loc"]), "type": e["type"]} for e in exc.errors()]
        return fail(request, 422, "INVALID_INPUT", "入力内容を確認してください。", details)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        detail: dict[str, Any] = exc.detail if isinstance(exc.detail, dict) else {}
        return fail(request, exc.status_code, detail.get("code", "HTTP_ERROR"),
                    detail.get("message", "操作できませんでした。"))

    def audit(conn, request: Request, action: str, entity: str, entity_id: str | None = None,
              before: str | None = None, after: str | None = None, result: str = "ok"):
        conn.execute(text("INSERT INTO audit_events VALUES "
                          "(:id,:action,:entity,:eid,'local-admin',:rid,:before,:after,:result,:ts)"),
                     {"id": str(uuid4()), "action": action, "entity": entity, "eid": entity_id,
                      "rid": request.state.request_id, "before": before, "after": after, "result": result, "ts": now()})

    @app.get(P + "/health")
    def health():
        return {"status": "ok"}

    @app.post(P + "/session", status_code=201)
    def login(body: Login, request: Request):
        status, token, csrf = sec.login(body.code)
        with engine.begin() as conn:
            audit(conn, request, "login", "session", result="ok" if token else "denied")
        if not token:
            return fail(request, status, "LOGIN_DENIED", "コードが無効か試行上限です。")
        response = JSONResponse({"actor": "local-admin", "csrf_token": csrf}, status_code=201)
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict", path="/", max_age=28800)
        return response

    @app.get(P + "/session")
    def session(request: Request):
        s = sec.get(request.cookies.get(COOKIE))
        if not s:
            error(401, "AUTH_REQUIRED", "ログインしてください。")
        return {"actor": "local-admin", "csrf_token": s.csrf}

    @app.delete(P + "/session", status_code=200)
    def logout(request: Request):
        token = request.cookies.get(COOKIE, "")
        if not sec.get(token):
            error(401, "AUTH_REQUIRED", "ログインしてください。")
        if not sec.get(token, request.headers.get("x-csrf-token"), True):
            error(403, "CSRF_DENIED", "操作が拒否されました。")
        sec.logout(token)
        with engine.begin() as conn:
            audit(conn, request, "logout", "session")
        response = JSONResponse({"ok": True})
        response.delete_cookie(COOKIE, path="/")
        return response

    def settings_row(conn):
        return dict(conn.execute(text("SELECT * FROM settings WHERE id=1")).mappings().one())

    @app.get(P + "/settings")
    def settings():
        with engine.connect() as conn:
            return settings_row(conn) | {"external_integrations_enabled": False,
                                        "paid_calls_enabled": False, "publish_enabled": False}

    @app.patch(P + "/settings")
    def edit_settings(body: SettingsPatch, request: Request):
        with engine.begin() as conn:
            count = conn.execute(text("UPDATE settings SET provider=:provider, version=version+1 "
                                      "WHERE id=1 AND version=:v"),
                                 {"provider": body.provider, "v": body.expected_version}).rowcount
            if not count:
                error(409, "VERSION_CONFLICT", "設定を再読み込みしてください。")
            audit(conn, request, "settings_update", "settings", "1")
            return settings_row(conn)

    @app.post(P + "/operations/pause")
    def pause(body: Reason, request: Request):
        with engine.begin() as conn:
            previous = settings_row(conn)
            if not previous["external_paused"]:
                conn.execute(text("UPDATE settings SET external_paused=1,version=version+1 WHERE id=1"))
            audit(conn, request, "pause", "settings", "1", str(previous["external_paused"]), "1")
            return settings_row(conn)

    @app.post(P + "/operations/resume")
    def resume(body: Resume, request: Request):
        with engine.begin() as conn:
            count = conn.execute(text("UPDATE settings SET external_paused=0,version=version+1 "
                                      "WHERE id=1 AND version=:v"), {"v": body.expected_version}).rowcount
            if not count:
                error(409, "VERSION_CONFLICT", "設定を再読み込みしてください。")
            audit(conn, request, "resume_local", "settings", "1", after="0")
            return settings_row(conn) | {"external_integrations_enabled": False}

    # Tables and identifiers are fixed by source, never supplied by clients.
    TABLES = {"providers": ("code", "name", "status"), "channels": ("kind", "label", "status"),
              "categories": ("slug", "name", "enabled", "prohibited")}

    def list_rows(table: str, page: int, page_size: int):
        if page < 1 or not 1 <= page_size <= 100:
            error(422, "BAD_PAGE", "ページ指定が不正です。")
        with engine.connect() as conn:
            total = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
            rows = conn.execute(text(f"SELECT * FROM {table} ORDER BY id LIMIT :n OFFSET :o"),
                                {"n": page_size, "o": (page-1)*page_size}).mappings()
            return {"items": [dict(x) for x in rows], "total": total, "page": page, "page_size": page_size}

    def save_row(table: str, body: Input, request: Request, item_id: str | None = None):
        values = body.model_dump()
        cols = TABLES[table]
        row_id = item_id or str(uuid4())
        try:
            with engine.begin() as conn:
                if item_id:
                    fields = ",".join(f"{col}=:{col}" for col in cols)
                    count = conn.execute(text(f"UPDATE {table} SET {fields},version=version+1 "
                                              "WHERE id=:id AND version=:expected_version"),
                                         values | {"id": row_id}).rowcount
                    if not count:
                        error(409, "VERSION_CONFLICT", "対象が変更されています。")
                else:
                    conn.execute(text(f"INSERT INTO {table} (id,{','.join(cols)}) "
                                      f"VALUES (:id,{','.join(':'+c for c in cols)})"), values | {"id": row_id})
                audit(conn, request, "update" if item_id else "create", table, row_id)
                return dict(conn.execute(text(f"SELECT * FROM {table} WHERE id=:id"),
                                         {"id": row_id}).mappings().one())
        except IntegrityError:
            error(409, "DUPLICATE", "同じ識別子が登録済みです。")

    @app.get(P + "/providers")
    def providers(page: int = 1, page_size: int = 20):
        return list_rows("providers", page, page_size)

    @app.post(P + "/providers", status_code=201)
    def add_provider(body: Provider, request: Request):
        return save_row("providers", body, request)

    @app.patch(P + "/providers/{item_id}")
    def update_provider(item_id: str, body: ProviderUpdate, request: Request):
        return save_row("providers", body, request, item_id)

    @app.get(P + "/channels")
    def channels(page: int = 1, page_size: int = 20):
        return list_rows("channels", page, page_size)

    @app.post(P + "/channels", status_code=201)
    def add_channel(body: Channel, request: Request):
        return save_row("channels", body, request)

    @app.patch(P + "/channels/{item_id}")
    def update_channel(item_id: str, body: ChannelUpdate, request: Request):
        return save_row("channels", body, request, item_id)

    @app.get(P + "/categories")
    def categories(page: int = 1, page_size: int = 20):
        return list_rows("categories", page, page_size)

    @app.post(P + "/categories", status_code=201)
    def add_category(body: Category, request: Request):
        return save_row("categories", body, request)

    @app.patch(P + "/categories/{item_id}")
    def update_category(item_id: str, body: CategoryUpdate, request: Request):
        return save_row("categories", body, request, item_id)

    @app.put(P + "/providers/{provider_id}/channels/{channel_id}")
    def permission(provider_id: str, channel_id: str, body: Permission, request: Request):
        try:
            with engine.begin() as conn:
                conn.execute(text("INSERT INTO provider_channels(provider_id,channel_id,status) VALUES "
                                  "(:p,:c,:s) ON CONFLICT(provider_id,channel_id) DO UPDATE SET status=:s"),
                             {"p": provider_id, "c": channel_id, "s": body.status})
                audit(conn, request, "permission", "provider_channels", provider_id)
                return {"provider_id": provider_id, "channel_id": channel_id, "status": body.status}
        except IntegrityError:
            error(404, "UNKNOWN_REGISTRY", "ASPまたは媒体がありません。")

    @app.post(P + "/operations/backup", status_code=202)
    def run_backup(body: BackupRequest, request: Request):
        if not job_lock.acquire(blocking=False):
            error(409, "JOB_BUSY", "バックアップ実行中です。")
        try:
            job_id = str(uuid4())
            with engine.begin() as conn:
                previous = conn.execute(text("SELECT * FROM jobs WHERE type='backup' AND idempotency_key=:k"),
                                        {"k": body.idempotency_key}).mappings().first()
                if previous:
                    return dict(previous)
                conn.execute(text("INSERT INTO jobs(id,type,idempotency_key,state,attempts,created_at,started_at) "
                                  "VALUES (:id,'backup',:k,'running',1,:t,:t)"),
                             {"id": job_id, "k": body.idempotency_key, "t": now()})
            try:
                backup(cfg.db, cfg.data_dir / "backups")
                state, ec = "succeeded", None
            except (OSError, ValueError, sqlite3.Error):
                state, ec = "failed", "BACKUP_FAILED"
            with engine.begin() as conn:
                conn.execute(text("UPDATE jobs SET state=:s,finished_at=:t,error_code=:ec WHERE id=:id"),
                             {"s": state, "t": now(), "ec": ec, "id": job_id})
                audit(conn, request, "backup", "job", job_id, result=state)
                return dict(conn.execute(text("SELECT * FROM jobs WHERE id=:id"), {"id": job_id}).mappings().one())
        finally:
            job_lock.release()

    @app.get(P + "/jobs/{job_id}")
    def job(job_id: str):
        with engine.connect() as conn:
            result = conn.execute(text("SELECT * FROM jobs WHERE id=:id"), {"id": job_id}).mappings().first()
            if not result:
                error(404, "NOT_FOUND", "処理が見つかりません。")
            assert result is not None
            return dict(result)

    @app.get(P + "/audit-events")
    def audits(page: int = 1, page_size: Annotated[int, Field(ge=1, le=100)] = 20):
        if page < 1:
            error(422, "BAD_PAGE", "ページ指定が不正です。")
        with engine.connect() as conn:
            total = conn.execute(text("SELECT COUNT(*) FROM audit_events")).scalar_one()
            rows = conn.execute(text("SELECT * FROM audit_events ORDER BY timestamp DESC,id LIMIT :n OFFSET :o"),
                                {"n": page_size, "o": (page-1)*page_size}).mappings()
            return {"items": [dict(x) for x in rows], "total": total, "page": page, "page_size": page_size}

    register_products(app, engine, audit)
    register_content(app, engine, audit)
    register_publications(app, engine, audit, cfg.data_dir)
    register_analytics(app, engine, audit)

    if (cfg.frontend / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=cfg.frontend / "assets"), name="assets")

    @app.get("/")
    def home():
        index = cfg.frontend / "index.html"
        if not index.is_file():
            error(503, "UI_NOT_BUILT", "管理画面をビルドしてください。")
        return FileResponse(index)

    return app
