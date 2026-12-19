# ruff: noqa: F811
import hashlib
import json
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from test_content import approve, body, create, setup
from test_foundation import P, cfg, client  # noqa: F401
from test_products import ctx, ts  # noqa: F401

from app import publications as pub
from app.db import engine_for

SITE={"site_name":"架空の商品情報サイト","contact_url":"https://example.org/contact","privacy_url":"https://example.org/privacy",
      "advertising_url":"https://example.org/advertising","public_url":"https://example.org"}


def config(ctx):
    c,h,*_=ctx
    s=c.get(P+"/site-settings").json()
    assert c.patch(P+"/site-settings",headers=h,json=SITE|{"expected_version":s["version"]}).status_code==200


def export_body(r,kind="site",key=None):
    return pub.ExportInput(kind=kind,revisions=[pub.Selection(revision_id=r["id"],hash=r["content_hash"])],
                           idempotency_key=key or uuid4().hex)


def export(cfg,r,kind="site",key=None):
    eng=engine_for(cfg.db)
    try: return pub.run_export(eng,cfg.data_dir/"exports",export_body(r,kind,key),allow_distribution=True)
    finally: eng.dispose()


def approved(ctx,**kwargs):
    p,e,ch=setup(ctx,**kwargs)
    d=create(ctx,p,e,ch)
    approve(ctx,d["revision"])
    return p,e,ch,d,d["revision"]


def files(cfg,result):
    return cfg.data_dir/"exports"/result["relative_dir"]


def publish(cfg,r,ch,out,confirmed=True,url="https://example.org/articles/item"):
    eng=engine_for(cfg.db)
    try:
        with eng.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            return pub.record_publication(conn,pub.PublicationInput(revision_id=r["id"],export_id=out["id"],channel_id=ch["id"],
                url=url,published_at=ts(-.01),confirmed=confirmed),allow_distribution=True)
    finally: eng.dispose()


def test_045_unapproved_old_link(ctx,cfg):
    c,h,*_=ctx;config(ctx);p,e,ch=setup(ctx)
    d=create(ctx,p,e,ch);r=d["revision"]
    with pytest.raises(HTTPException,match="422"): export(cfg,r)
    v=c.post(P+f"/revisions/{r['id']}/validate",headers=h,json={"hash":r["content_hash"]}).json()
    assert v["result"]=="pass"
    assert c.post(P+f"/revisions/{r['id']}/submit",headers=h,json={"hash":r["content_hash"]}).status_code==200
    with pytest.raises(HTTPException,match="422"): export(cfg,r)
    v2=c.patch(P+"/drafts/"+d["id"],headers=h,json=body(e)|{"expected_current_revision":r["id"]}).json()
    approve(ctx,v2)
    with pytest.raises(HTTPException,match="422"): export(cfg,r)
    assert not (cfg.data_dir/"exports").exists()
    res=c.post(P+"/exports",headers=h,json=export_body(v2).model_dump())
    assert res.status_code==422
    p2,e2,ch2=setup(ctx,asp=True,fact="広告記事の架空仕様")
    link=c.post(P+f"/products/{p2['id']}/links",headers=h,json={"url":"https://example.com/item","status":"unverified"}).json()
    ar=create(ctx,p2,e2,ch2,"affiliate",disclosure="広告",link_ids=[link["id"]])["revision"]
    v=c.post(P+f"/revisions/{ar['id']}/validate",headers=h,json={"hash":ar["content_hash"]}).json()
    assert "LINK_INVALID" in v["issues"]
    with pytest.raises(HTTPException,match="422"): export(cfg,ar)


def test_046_approved_editorial(ctx,cfg):
    config(ctx);_,_,_,_,r=approved(ctx)
    out=export(cfg,r);assert out["status"]=="ready",out
    base=files(cfg,out);manifest=json.loads((base/"manifest.json").read_text(encoding="utf-8"))
    assert hashlib.sha256((base/"manifest.json").read_bytes()).hexdigest()==out["manifest_hash"]
    assert {"index.html","categories/index.html","categories/it/index.html","about/index.html","advertising/index.html",
            "privacy/index.html","contact/index.html","style.css"}<=manifest["files"].keys()
    for name,sh in manifest["files"].items(): assert hashlib.sha256((base/name).read_bytes()).hexdigest()==sh
    article=next(base.glob("articles/*/index.html")).read_text(encoding="utf-8")
    assert 'rel="sponsored' not in article and r["body"] in article


def test_047_affiliate_renderer(tmp_path):
    a={"title":"架空広告記事","body":"確認済み情報","date":"2026-12-20T00:00:00Z","disclosure":"広告・PR",
       "article_type":"affiliate","slug":"fixture","category_slug":"it","category_name":"IT",
       "sources":["https://example.org/source"],"links":[{"url":"https://www.amazon.co.jp/dp/FIXTURE","provider_code":"amazon"}]}
    rendered=pub.render(SITE,[a])
    base=tmp_path/"render";base.mkdir()
    pub.write_files(base,rendered,{"kind":"site"})
    html=rendered["articles/fixture/index.html"]
    assert all(x in html for x in ("広告・PR","2026-12-20","出典","https://www.amazon.co.jp/dp/FIXTURE",'rel="sponsored'))
    assert "source_ref" not in html and "管理者" not in html
    with pytest.raises(ValueError): pub.render(SITE,[a|{"links":[{"url":"https://www.amazon.co.jp.evil.org","provider_code":"amazon"}]}])


def test_048_demo_missing_settings(ctx,cfg):
    c,h,*_=ctx;_,_,_,_,r=approved(ctx)
    with pytest.raises(HTTPException,match="422"): export(cfg,r)
    preview=c.post(P+"/exports",headers=h,json=export_body(r,"preview").model_dump())
    assert preview.status_code==202 and preview.json()["status"]=="ready"
    assert not (files(cfg,preview.json())/"index.html").exists()
    assert c.get(P+"/exports/"+preview.json()["id"]+"/files/preview.html").status_code==200
    config(ctx)
    p,e,ch=setup(ctx,asp=True,fact="別の確認済み仕様")
    d=create(ctx,p,e,ch);approve(ctx,d["revision"])
    with pytest.raises(HTTPException,match="422"): export(cfg,d["revision"])


def test_049_escape_and_paths(ctx,cfg,tmp_path):
    c,_h,*_=ctx;p,e,ch=setup(ctx)
    r=create(ctx,p,e,ch,title="<script>alert(1)</script>",body="<img src=x onerror=alert(1)> javascript:alert(1)")["revision"]
    out=export(cfg,r,"preview")
    html=(files(cfg,out)/"preview.html").read_text(encoding="utf-8")
    assert "<script>" not in html and "&lt;script&gt;" in html and "<img" not in html
    assert not (files(cfg,out)/"index.html").exists()
    assert c.get(P+"/exports/"+out["id"]+"/files/%2e%2e/%2e%2e/app.db").status_code!=200
    for path in ("../escape","/etc/passwd","a\\b"):
        with pytest.raises(ValueError): pub.safe_path(tmp_path,path)
    outside=tmp_path/"outside";outside.mkdir()
    symlink=tmp_path/"redirect"
    try: symlink.symlink_to(outside,target_is_directory=True)
    except OSError: pass  # Windows non-admin may not permit creating symlinks.
    else:
        with pytest.raises(ValueError): pub.safe_path(tmp_path,"redirect/file")
    assert not (outside/"file").exists()


def test_050_failure_idempotency(ctx,cfg,monkeypatch):
    config(ctx);_,_,_,_,r=approved(ctx)
    old=export(cfg,r,key="same");again=export(cfg,r,key="same")
    assert old["id"]==again["id"]
    def fail(*args,**kw): raise OSError("disk full")
    monkeypatch.setattr(pub,"write_files",fail)
    failed=export(cfg,r,key="fail")
    assert failed["status"]=="failed" and failed["relative_dir"] is None
    assert (files(cfg,old)/"index.html").exists()
    assert export(cfg,r,key="fail")["id"]==failed["id"]
    eng=engine_for(cfg.db)
    with eng.connect() as conn:
        assert conn.execute(text("SELECT state FROM jobs WHERE id=:j"),{"j":failed["job_id"]}).scalar_one()=="failed"
    eng.dispose()


def test_051_stale_during_output(ctx,cfg,monkeypatch):
    c,h,*_=ctx;config(ctx);_p,e,ch,_d,r=approved(ctx)
    old=export(cfg,r);published=publish(cfg,r,ch,old)
    original=pub.write_files
    def change(*args,**kwargs):
        result=original(*args,**kwargs)
        patch={k:e[k] for k in ("kind","source_ref","fact","checked_at","permission","public_reference","valid_until")}
        assert c.patch(P+"/evidence/"+e["id"],headers=h,json=patch|{"permission":"denied","expected_version":1}).status_code==200
        return result
    monkeypatch.setattr(pub,"write_files",change)
    result=export(cfg,r)
    assert result["status"]=="stale" and result["relative_dir"] is None and result["recovery_required"]
    assert c.get(P+"/exports/"+old["id"]).json()["status"]=="stale"
    assert c.get(P+"/publications").json()["items"][0]["id"]==published["id"]
    assert c.get(P+"/publications").json()["items"][0]["recovery_required"]


def test_055_sns_copy(ctx,cfg):
    c,h,*_=ctx;p,e,_=setup(ctx)
    ch=c.post(P+"/channels",headers=h,json={"kind":"x","label":"X fixture"}).json()
    d=create(ctx,p,e,ch);r=d["revision"];eng=engine_for(cfg.db)
    def copy(rev):
        with eng.begin() as conn: return pub.sns_copy(conn,rev["id"],rev["content_hash"],True)
    try:
        with pytest.raises(HTTPException,match="422"): copy(r)
        approve(ctx,r)
        v=copy(r)
        assert v["posted"] is False and r["body"] in v["text"] and v["estimated_weight"]<=280
        with pytest.raises(HTTPException,match="409"): copy(r)
        assert c.post(P+f"/revisions/{r['id']}/sns-copy",headers=h,json={"hash":r["content_hash"]}).status_code==422
        p2,e2,_=setup(ctx,fact="長文確認済み"+"文"*300);r2=create(ctx,p2,e2,ch)["revision"];approve(ctx,r2)
        with pytest.raises(HTTPException,match="422"): copy(r2)
        p3,e3,_=setup(ctx,fact="広告仕様",asp=True);r3=create(ctx,p3,e3,ch,"affiliate")["revision"]
        with pytest.raises(HTTPException,match="422"): copy(r3)
    finally: eng.dispose()


def test_056_manual_confirm(ctx,cfg):
    config(ctx);_,_,ch,_,r=approved(ctx)
    out=export(cfg,r);eng=engine_for(cfg.db)
    with eng.connect() as conn: assert conn.execute(text("SELECT state FROM revision_delivery WHERE revision_id=:r"),{"r":r["id"]}).scalar_one()=="exported"
    with pytest.raises(HTTPException,match="422"): publish(cfg,r,ch,out,False)
    p=publish(cfg,r,ch,out)
    assert p["status"]=="published" and p["published_at"] and p["url"].startswith("https://")
    with eng.connect() as conn: assert conn.execute(text("SELECT state FROM revision_delivery WHERE revision_id=:r"),{"r":r["id"]}).scalar_one()=="published"
    eng.dispose()


def test_057_correct_withdraw(ctx,cfg):
    c,h,*_=ctx;config(ctx);_,e,ch,d,r=approved(ctx)
    p=publish(cfg,r,ch,export(cfg,r))
    v2=c.patch(P+"/drafts/"+d["id"],headers=h,json=body(e,title="訂正記事")|{"expected_current_revision":r["id"]}).json()
    approve(ctx,v2)
    new=publish(cfg,v2,ch,export(cfg,v2))
    items=c.get(P+"/publications").json()["items"]
    assert {x["id"]:x["status"] for x in items}=={p["id"]:"superseded",new["id"]:"published"}
    path=P+"/publications/"+new["id"]+"/withdraw"
    pending=c.post(path,headers=h,json={"expected_version":1,"reason":"訂正","external_removed_confirmed":False})
    assert pending.json()["status"]=="withdrawal_pending"
    with pytest.raises(HTTPException,match="422"): export(cfg,v2)
    done=c.post(path,headers=h,json={"expected_version":2,"reason":"削除確認","external_removed_confirmed":True})
    assert done.json()["status"]=="withdrawn"


def test_058_no_internal_artifacts(ctx,cfg):
    config(ctx);_,_,_,_,r=approved(ctx)
    out=export(cfg,r);base=files(cfg,out)
    manifest=json.loads((base/"manifest.json").read_text(encoding="utf-8"))
    assert {str(x.relative_to(base).as_posix()) for x in base.rglob("*") if x.is_file()}==set(manifest["files"])|{"manifest.json"}
    for x in base.rglob("*"):
        if x.is_file():
            assert x.suffix in (".html",".css",".json")
            assert not any(t in x.read_text(encoding="utf-8") for t in ("fixture-code-not-a-secret","source_ref","app.db","/api/v1","csrf_token","local-admin","<script"))
    assert not any(x.is_symlink() for x in base.rglob("*"))


def test_042_real_distribution_gate(ctx,cfg):
    c,h,*_=ctx;config(ctx);_,_,_,_,r=approved(ctx)
    assert c.post(P+"/exports",headers=h,json=export_body(r).model_dump()).status_code==422
    result=export(cfg,r)
    assert result["status"]=="ready" and (files(cfg,result)/"index.html").exists()
    assert c.get(P+"/exports/"+result["id"]+"/files/index.html").status_code==422


def test_phase3_backup_upgrade(tmp_path):
    from alembic import command
    from alembic.config import Config as AlembicConfig

    from app.backup import backup, restore
    from app.db import BASE, migrate

    old=tmp_path/"old.db";engine=engine_for(old)
    with engine.connect() as conn:
        conf=AlembicConfig(str(BASE/"alembic.ini"));conf.attributes["connection"]=conn
        command.upgrade(conf,"0003_content")
        conn.commit()
    engine.dispose()
    archive=backup(old,tmp_path/"archives")
    restore(archive,tmp_path/"restored");migrate(tmp_path/"restored/app.db")
    engine=engine_for(tmp_path/"restored/app.db")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()=="0004_publications"
        assert conn.execute(text("SELECT count(*) FROM prompt_templates")).scalar_one()==1
        assert conn.execute(text("SELECT count(*) FROM exports")).scalar_one()==0
    engine.dispose()


def test_050_restart_interrupted_export(ctx,cfg):
    from fastapi.testclient import TestClient

    from app.main import create_app

    config(ctx);_,_,_,_,r=approved(ctx)
    ready=export(cfg,r)
    eng=engine_for(cfg.db)
    with eng.begin() as conn:
        pub.insert(conn,"jobs",{"id":"interrupted-job","type":"export","idempotency_key":"interrupted",
            "state":"running","created_at":ts(),"attempts":1})
        pub.insert(conn,"exports",{"id":"interrupted-export","job_id":"interrupted-job","kind":"site",
            "status":"running","created_at":ts(),"request_hash":"fixture"})
    eng.dispose()
    with TestClient(create_app(cfg,login_code="restart-fixture"),base_url="http://127.0.0.1:8000"):
        eng=engine_for(cfg.db)
        with eng.connect() as conn:
            assert conn.execute(text("SELECT status,error_code FROM exports WHERE id='interrupted-export'")).one()==("failed","INTERRUPTED")
            assert conn.execute(text("SELECT state FROM jobs WHERE id='interrupted-job'")).scalar_one()=="interrupted"
        eng.dispose()
    assert (files(cfg,ready)/"index.html").exists()
