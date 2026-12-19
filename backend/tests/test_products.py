import csv
import io
from datetime import UTC, datetime, timedelta

import pytest
from test_foundation import P, cfg, client, login, query  # noqa: F401

from app.products import MAX_BYTES, csv_safe


def ts(days=0):
    return (datetime.now(UTC)+timedelta(days=days)).isoformat()

@pytest.fixture
def ctx(client):  # noqa: F811
    h=login(client)
    cat=client.post(P+"/categories",headers=h,json={"slug":"it","name":"IT"}).json()
    provider=client.post(P+"/providers",headers=h,json={"code":"demo","name":"Fixture"}).json()
    return client,h,cat["id"],provider["id"]

def payload(ctx,title="商品Ａ",item=None):
    _,_,cat,provider=ctx
    return {"title":title,"category_id":cat,"provider_id":provider if item else None,
        "provider_product_id":item,"description":"架空商品","status":"active"}

def add(ctx,title="商品Ａ",item=None):
    c,h,*_=ctx
    r=c.post(P+"/products",headers=h,json=payload(ctx,title,item))
    assert r.status_code==201,r.text
    return r.json()

def evidence(ctx,pid,kind="used",permission="allowed",expiry=None):
    c,h,*_=ctx
    r=c.post(P+f"/products/{pid}/evidence",headers=h,json={"kind":kind,"source_ref":"fixture note",
        "fact":"確認した架空の事実","checked_at":ts(-2),"permission":permission,"valid_until":expiry})
    assert r.status_code==201,r.text
    return r.json()

def csv_data(rows,encoding="utf-8",header=None):
    s=io.StringIO(newline="")
    w=csv.writer(s)
    w.writerow(header or ["provider_code","provider_product_id","title","category_slug","source_url","description","verified_at"])
    w.writerows(rows)
    return s.getvalue().encode(encoding)

def csvrow(n,title="候補"):
    return ["demo",str(n),title,"it","https://example.com/item","架空",""]

def preview(ctx,data,enc="utf-8",filename="fixture.csv"):
    c,h,*_=ctx
    return c.post(P+"/imports/preview",headers=h,data={"kind":"products","encoding":enc},files={"file":(filename,data,"text/csv")})

def commit(ctx,b):
    c,h,*_=ctx
    return c.post(P+f"/imports/{b['id']}/commit",headers=h,json={"digest":b["digest"]})

def test_015_create_detail_update_search(ctx):
    c,h,*_=ctx
    p=add(ctx)
    assert c.get(P+"/products/"+p["id"]).json()["title"]=="商品Ａ"
    r=c.patch(P+"/products/"+p["id"],headers=h,json=payload(ctx,"新商品")|{"expected_version":1})
    assert r.status_code==200 and r.json()["version"]==2
    assert c.get(P+"/products",params={"q":"新商品"}).json()["total"]==1

def test_016_duplicate_and_editorial(ctx):
    c,h,*_=ctx
    add(ctx,item="A01")
    assert c.post(P+"/products",headers=h,json=payload(ctx,item="A01")).status_code==409
    assert add(ctx)["id"]!=add(ctx)["id"]
    assert c.get(P+"/products").json()["total"]==3

def test_017_version_inactive(ctx):
    c,h,*_=ctx;p=add(ctx)
    edit=payload(ctx)|{"expected_version":1,"status":"inactive"}
    assert c.patch(P+"/products/"+p["id"],headers=h,json=edit).status_code==200
    assert c.patch(P+"/products/"+p["id"],headers=h,json=edit).status_code==409
    assert c.get(P+"/products").json()["total"]==0
    assert c.get(P+"/products",params={"status":"all"}).json()["total"]==1

def test_018_search_pagination(ctx):
    c,_h,cat,_=ctx
    assert c.get(P+"/products").json()["items"]==[]
    for i in range(22): add(ctx,f"商品Ａ {i}")
    page=c.get(P+"/products",params={"q":"商品a","category":cat}).json()
    assert page["total"]==22 and len(page["items"])==20
    p2=c.get(P+"/products",params={"q":"商品a","category":cat,"page":2}).json()
    assert len(p2["items"])==2 and not ({x["id"] for x in page["items"]}&{x["id"] for x in p2["items"]})
    assert c.get(P+"/products",params={"page_size":101}).status_code==422

def test_019_encodings(ctx):
    c,*_=ctx
    for i,enc in enumerate(("utf-8","utf-8-sig","cp932")):
        r=preview(ctx,csv_data([csvrow(i,"日本語商品")],enc),enc)
        assert r.status_code==201 and not r.json()["errors"],r.text
        assert r.json()["rows"][0]["title"]=="日本語商品"
    assert c.get(P+"/products").json()["total"]==0

def test_020_row_errors(ctx):
    for raw in (b"title,title\n",b"\xff",b'"unclosed',csv_data([csvrow(1,"")]),csv_data([csvrow(2),csvrow(2)])):
        r=preview(ctx,raw)
        assert r.status_code==201 and r.json()["errors"],r.text
        assert commit(ctx,r.json()).status_code==422

def test_021_limits(ctx):
    c,*_=ctx
    # Exactly 5000 valid rows and a valid 5 MiB UTF-8 file; no product inserted during preview.
    rows=[csvrow(i) for i in range(5000)]
    base=csv_data(rows)
    remaining=MAX_BYTES-len(base)
    for row in rows:
        n=min(1900,remaining);row[5]+="x"*n;remaining-=n
        if not remaining: break
    raw=csv_data(rows)
    assert len(raw)==MAX_BYTES
    result=preview(ctx,raw)
    assert result.status_code==201 and result.json()["total"]==5000 and not result.json()["errors"],result.text[:500]
    assert preview(ctx,raw+b"x").status_code==413
    assert preview(ctx,csv_data([csvrow(i) for i in range(5001)])).status_code==413
    assert c.get(P+"/products").json()["total"]==0

def test_022_idempotency_expiry(ctx,cfg):  # noqa: F811
    c,*_=ctx
    data=csv_data([csvrow(1)])
    b=preview(ctx,data).json();r=commit(ctx,b)
    assert r.status_code==200 and r.json()["imported_count"]==1
    assert commit(ctx,b).json()==r.json()
    duplicate=preview(ctx,csv_data([csvrow(1)],"utf-8-sig"),"utf-8-sig").json()
    assert duplicate["status"]=="committed" and duplicate["id"]==b["id"]
    expired=preview(ctx,csv_data([csvrow(2)])).json()
    from sqlalchemy import text

    from app.db import engine_for
    e=engine_for(cfg.db)
    with e.begin() as conn: conn.execute(text("UPDATE import_batches SET expires_at='2000-01-01T00:00:00Z' WHERE id=:id"),{"id":expired["id"]})
    e.dispose()
    assert commit(ctx,expired).status_code==409
    assert c.get(P+"/products").json()["total"]==1

def test_023_conflict_rollback(ctx):
    c,*_=ctx
    b=preview(ctx,csv_data([csvrow(1),csvrow(2)])).json()
    add(ctx,item="2")
    assert commit(ctx,b).status_code==409
    assert c.get(P+"/products").json()["total"]==1

def test_024_csv_safety(ctx,tmp_path):
    c,*_=ctx
    data=csv_data([csvrow("=1+1")])
    assert preview(ctx,data).json()["errors"]
    r=preview(ctx,csv_data([csvrow(1,"<script>alert(1)</script>")]),filename=str(tmp_path/"evil.csv"))
    assert r.status_code==201 and not (tmp_path/"evil.csv").exists()
    assert r.json()["rows"][0]["title"]=="<script>alert(1)</script>"
    assert csv_safe("=1+1")=="'=1+1" and csv_safe("\t@foo").startswith("'")
    assert c.get(P+"/products").json()["total"]==0

def test_025_evidence_kinds(ctx):
    c,*_=ctx;p=add(ctx)
    for kind in ("owned","purchased","used","not_used"): evidence(ctx,p["id"],kind)
    data=c.get(P+"/products/"+p["id"]+"/evidence").json()["items"]
    assert {e["kind"] for e in data}=={"owned","purchased","used","not_used"}
    assert sum(e["kind"]=="used" for e in data)==1

def test_026_expiry_rights_revoke(ctx):
    c,h,*_=ctx;p=add(ctx);pid=p["id"]
    evidence(ctx,pid,"owned","allowed",ts(-1))
    evidence(ctx,pid,"purchased","unverified")
    e=evidence(ctx,pid,"used","allowed",ts(1))
    body={k:e[k] for k in ("kind","source_ref","fact","checked_at","permission","public_reference","valid_until")}
    assert c.patch(P+"/evidence/"+e["id"],headers=h,json=body|{"revoked":True,"expected_version":1}).status_code==200
    reasons=c.get(P+"/products/"+pid).json()["blocked_reasons"]
    assert {"NO_VALID_EVIDENCE","RIGHTS_UNVERIFIED","EVIDENCE_REVIEW_REQUIRED"}.issubset(reasons)
    assert c.post(P+"/products/"+pid+"/ideas",headers=h).status_code==422

def test_027_score_and_prohibited(ctx):
    c,h,cat,_=ctx;p=add(ctx);pid=p["id"];evidence(ctx,pid)
    c.patch(P+"/categories/"+cat,headers=h,json={"slug":"it","name":"IT","enabled":True,"prohibited":True,"expected_version":1})
    axes={"relevance":2,"evidence":1,"value":2,"novelty":1,"eligibility":2}
    r=c.post(P+"/products/"+pid+"/evaluate",headers=h,json=axes|{"rationale":{k:"fixture" for k in axes}})
    assert r.status_code==201 and r.json()["total"]==8
    assert "FORBIDDEN_CATEGORY" in r.json()["blocked_reasons"]

def test_028_urls(ctx,monkeypatch):
    c,h,*_=ctx;p=add(ctx,item="URL")
    def denied(*args,**kwargs): raise AssertionError("network forbidden")
    monkeypatch.setattr("socket.create_connection",denied)
    for url in ("https://example.com.evil.org/x","https://user:pass@example.com","https://127.0.0.1","javascript:alert(1)","http://example.com","https://example.com:444/x"):
        assert c.post(P+"/products/"+p["id"]+"/links",headers=h,json={"url":url}).status_code==422
    assert c.post(P+"/products/"+p["id"]+"/links",headers=h,json={"url":"https://example.com/product"}).status_code==201

def test_029_inactive_gate_audit(ctx):
    c,h,*_=ctx;p=add(ctx);pid=p["id"];evidence(ctx,pid)
    assert c.patch(P+"/products/"+pid,headers=h,json=payload(ctx)|{"status":"inactive","expected_version":1}).status_code==200
    assert c.post(P+"/products/"+pid+"/ideas",headers=h).status_code==422
    assert any(a["action"]=="generation_denied" and a["entity_id"]==pid for a in c.get(P+"/audit-events").json()["items"])


def test_upgrade_phase1_archive(tmp_path):
    from alembic import command
    from alembic.config import Config as AlembicConfig
    from sqlalchemy import text

    from app.backup import backup, restore
    from app.db import BASE, engine_for, migrate

    old=tmp_path/"old.db"
    engine=engine_for(old)
    with engine.connect() as conn:
        cfg=AlembicConfig(str(BASE/"alembic.ini"))
        cfg.attributes["connection"]=conn
        command.upgrade(cfg,"0001_foundation")
        conn.execute(text("INSERT INTO categories(id,slug,name,enabled,prohibited) VALUES ('old','old','fixture',1,0)"))
        conn.commit()
    engine.dispose()
    archive=backup(old,tmp_path/"archives")
    restore(archive,tmp_path/"restored")
    migrate(tmp_path/"restored/app.db")
    engine=engine_for(tmp_path/"restored/app.db")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT name FROM categories WHERE id='old'")).scalar_one()=="fixture"
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()=="0004_publications"
        assert conn.execute(text("SELECT count(*) FROM products")).scalar_one()==0
    engine.dispose()
