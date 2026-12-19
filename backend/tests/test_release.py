# ruff: noqa: F811
import hashlib
import json
import shutil
import time
from datetime import UTC, datetime

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_analytics import START, dashboard, manual
from test_content import act, approve, body, create, review, setup, validate
from test_foundation import CODE, ORIGIN, P, cfg, client, login, query  # noqa: F401
from test_products import add, ctx, payload, ts  # noqa: F401
from test_publications import config, export, files, publish

from app import backup as archives
from app.db import engine_for
from app.main import create_app


def test_071_integrated(ctx,cfg,monkeypatch):
    def deny(*args,**kwargs):
        raise AssertionError("Unexpected external connection")
    monkeypatch.setattr("socket.create_connection",deny)
    monkeypatch.setattr("socket.socket.connect",deny)
    c,h,*_=ctx
    p,e,ch=setup(ctx)
    ideas=c.post(P+f"/products/{p['id']}/ideas",headers=h).json()["items"]
    assert e["id"] in ideas[0]["evidence_ids"]
    d=c.post(P+f"/products/{p['id']}/drafts",headers=h,json={"channel_id":ch["id"],"idea_id":ideas[0]["id"]}).json()
    r=d["revision"]
    assert r["body"]==e["fact"]
    approve(ctx,r)
    config(ctx)
    preview=export(cfg,r,"preview")
    assert r["body"] in (files(cfg,preview)/"preview.html").read_text(encoding="utf-8")
    # Explicitly isolated mock distribution; production API remains blocked.
    out=export(cfg,r)
    assert out["status"]=="ready"
    published=publish(cfg,r,ch,out)
    assert c.get(P+"/publications").json()["items"][0]["id"]==published["id"]
    assert manual(ctx).status_code==201
    report=c.post(P+"/reports/weekly",headers=h,json={"week_start":START})
    assert report.status_code==201,report.text
    assert report.json()["snapshot"]["current"]["commissions"]==dashboard(ctx)["commissions"]
    assert c.get(P+"/products/"+p["id"]).json()["id"]==p["id"]
    assert len(c.get(P+"/audit-events").json()["items"])>0


def test_072_integrated_expiry(ctx,cfg):
    c,h,*_=ctx
    p,e,ch=setup(ctx)
    config(ctx)
    d=create(ctx,p,e,ch);r=d["revision"]
    with pytest.raises(HTTPException,match="422"):
        export(cfg,r)
    approve(ctx,r)
    patch={k:e[k] for k in ("kind","source_ref","fact","checked_at","permission","public_reference","valid_until")}
    response=c.patch(P+"/evidence/"+e["id"],headers=h,json=patch|{"valid_until":ts(-.5),"expected_version":1})
    assert response.status_code==200,response.text
    with pytest.raises(HTTPException,match="422"):
        export(cfg,r)
    assert "EVIDENCE" in str(validate(ctx,r)["issues"])
    response=c.patch(P+"/evidence/"+e["id"],headers=h,json=patch|{"expected_version":2})
    assert response.status_code==200,response.text
    revised=c.patch(P+"/drafts/"+d["id"],headers=h,json=body(e)|{"expected_current_revision":r["id"]}).json()
    approve(ctx,revised)
    assert export(cfg,revised)["status"]=="ready"
    with pytest.raises(HTTPException,match="422"):
        export(cfg,r)


def test_074_recovery(ctx,cfg,tmp_path):
    p=add(ctx,"復旧対象")
    started=time.monotonic()
    archive=archives.backup(cfg.db,tmp_path/"archives")
    manifest=json.loads((archive/"manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema"]==archives.SCHEMA
    assert 0 <= (datetime.now(UTC)-datetime.fromisoformat(manifest["utc"])).total_seconds()<=86400
    assert hashlib.sha256((archive/"app.db").read_bytes()).hexdigest()==manifest["sha256"]
    damaged=tmp_path/"damaged";shutil.copytree(archive,damaged)
    (damaged/"app.db").write_bytes(b"broken")
    with pytest.raises(ValueError):
        archives.restore(damaged,tmp_path/"failed")
    assert not (tmp_path/"failed").exists()
    target=tmp_path/"restored";archives.restore(archive,target)
    from app.config import Config
    with TestClient(create_app(Config(target,env="test"),login_code=CODE),base_url=ORIGIN) as recovered:
        login(recovered)
        assert recovered.get(P+"/products/"+p["id"]).json()["title"]=="復旧対象"
    assert archives.inspect_db(target/"app.db")==archives.SCHEMA
    assert query(cfg,"SELECT title FROM products")==[("復旧対象",)]
    assert time.monotonic()-started<7200
    print(f"074 recovery elapsed {time.monotonic()-started:.3f}s; backup timestamp verified")


def test_075_security_combined(ctx,cfg):
    c,h,*_=ctx
    p=add(ctx,"<img src=x onerror=alert(1)>")
    assert c.get(P+"/products",params={"q":"' OR 1=1 --"}).json()["total"]==0
    assert c.get(P+"/products/"+p["id"]).json()["title"]==p["title"]
    assert c.post(P+"/products",headers=h|{"origin":"https://evil.example"},json=payload(ctx)).status_code==403
    assert c.post(P+"/products",headers={"origin":ORIGIN},json=payload(ctx)).status_code==403
    with TestClient(create_app(cfg,login_code=CODE),base_url=ORIGIN) as other:
        other.cookies.set("sah_session","attacker-chosen",domain="127.0.0.1",path="/")
        assert other.get(P+"/products").status_code==401
        login(other)
        assert other.cookies.get("sah_session")!="attacker-chosen"
    assert query(cfg,"SELECT COUNT(*) FROM products")==[(1,)]


def test_076_schema_head(cfg):
    with TestClient(create_app(cfg,login_code=CODE),base_url=ORIGIN):
        assert query(cfg,"SELECT version_num FROM alembic_version")==[(archives.SCHEMA,)]


def test_078_review_not_bypassed(ctx):
    p,e,ch=setup(ctx)
    r=create(ctx,p,e,ch)["revision"]
    v=validate(ctx,r)
    assert act(ctx,r,"submit").status_code==200
    assert review(ctx,r,v,checklist={}).status_code!=201
    assert review(ctx,r,v,decision="returned",reason="出典を再確認").status_code==201
    assert act(ctx,r,"submit").status_code==200
    v=validate(ctx,r)
    assert review(ctx,r,v).status_code==201
    p2,e2,ch2=setup(ctx,fact="確認済み仕様",asp=True)
    r2=create(ctx,p2,e2,ch2,"affiliate",body="私は使った。絶対成功します。",claims=[] )["revision"]
    assert validate(ctx,r2)["result"]!="pass"
    assert act(ctx,r2,"submit").status_code!=200


def test_079_db_backup_restart(ctx,cfg,monkeypatch):
    c,h,*_=ctx
    old=c.post(P+"/operations/backup",headers=h,json={"idempotency_key":"good"}).json()
    assert old["state"]=="succeeded"
    root=cfg.data_dir/"backups"
    before=list(root.iterdir())
    def failure(*a,**kw):
        raise OSError("simulated full disk")
    with monkeypatch.context() as m:
        m.setattr(archives,"checksum",failure)
        failed=c.post(P+"/operations/backup",headers=h,json={"idempotency_key":"bad"}).json()
    assert failed["state"]=="failed" and failed["error_code"]=="BACKUP_FAILED"
    assert list(root.iterdir())==before
    engine=engine_for(cfg.db)
    with engine.connect() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        assert c.post(P+"/products",headers=h,json=payload(ctx)).status_code==503
        conn.rollback()
    assert query(cfg,"SELECT COUNT(*) FROM products")==[(0,)]
    add(ctx,"復旧後")
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO jobs(id,type,idempotency_key,state,attempts,created_at) VALUES ('release-interrupted','backup','restart','running',1,:ts)"),{"ts":ts()})
    engine.dispose()
    with TestClient(create_app(cfg,login_code=CODE),base_url=ORIGIN) as restarted:
        login(restarted)
        assert restarted.get(P+"/jobs/release-interrupted").json()["state"]=="interrupted"
        assert restarted.get(P+"/products").json()["total"]==1
    assert archives.inspect_db(before[0]/"app.db")==archives.SCHEMA
    assert query(cfg,"SELECT COUNT(*) FROM audit_events WHERE action='backup'")[0][0]>=2


def test_074_redirect_rejected(cfg,tmp_path):
    with TestClient(create_app(cfg,login_code=CODE),base_url=ORIGIN):
        archive=archives.backup(cfg.db,tmp_path/"archives")
        redirect=tmp_path/"alias"
        try:
            redirect.symlink_to(archive,target_is_directory=True)
        except OSError:
            pytest.skip("OS account cannot create directory symlinks")
        with pytest.raises(ValueError,match="redirected"):
            archives.restore(redirect,tmp_path/"new")
        assert not (tmp_path/"new").exists()
