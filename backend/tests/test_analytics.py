# ruff: noqa: F811
import csv
import io
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from test_content import setup
from test_foundation import P, cfg, client  # noqa: F401
from test_products import ctx  # noqa: F401

from app import analytics, content
from app.db import engine_for
from app.offline_jobs import MockAmbiguous, MockRateLimited

START="2026-12-14"
END="2026-12-21"


def data(ctx,**kw):
    return {"provider_id":ctx[3],"period_start":START,"period_end":END,"currency":"JPY","impressions":1000,
            "clicks":50,"orders":5,"approved_orders":4,"commission_minor":600,"source_ref":"fixture ASP"}|kw


def manual(ctx,**kw):
    c,h,*_=ctx
    return c.post(P+"/metrics",headers=h,json=data(ctx,**kw))


def csv_preview(ctx,**kw):
    c,h,*_=ctx
    values={"provider_code":"demo","channel_id":"","period_start":START,"period_end":END,"currency":"JPY","impressions":1000,
            "clicks":50,"orders":5,"approved_orders":4,"commission_minor":600,"source_ref":"fixture CSV","correction_reason":""}|kw
    s=io.StringIO()
    w=csv.DictWriter(s,fieldnames=analytics.HEADERS);w.writeheader();w.writerow(values)
    r=c.post(P+"/metrics/import",headers=h,files={"file":("fixture.csv",s.getvalue().encode(),"text/csv")},data={"encoding":"utf-8"})
    assert r.status_code==201,r.text
    return r.json()


def commit(ctx,b,accept=False):
    c,h,*_=ctx
    return c.post(P+"/imports/"+b["id"]+"/commit",headers=h,json={"digest":b["digest"],"accept_corrections":accept})


def dashboard(ctx,start=START,end=END):
    return ctx[0].get(P+"/dashboard",params={"start":start,"end":end}).json()


def test_059_manual_csv_repeat(ctx):
    c,*_=ctx
    a=manual(ctx);assert a.status_code==201
    b=manual(ctx);assert b.json()["id"]==a.json()["id"] and b.json()["action"]=="same"
    preview=csv_preview(ctx);assert preview["rows"][0]["action"]=="same"
    assert commit(ctx,preview).json()["imported_count"]==0
    assert commit(ctx,preview).json()["imported_count"]==0
    preview=csv_preview(ctx,period_start=END,period_end="2026-12-28",currency="USD")
    assert commit(ctx,preview).json()["imported_count"]==1
    assert commit(ctx,csv_preview(ctx,period_start=END,period_end="2026-12-28",currency="USD")).json()["imported_count"]==0
    assert c.get(P+"/metrics").json()["total"]==2


def test_060_corrections(ctx):
    c,*_=ctx
    old=manual(ctx).json();assert manual(ctx,clicks=55).status_code==409
    assert manual(ctx,clicks=55,accept_correction=True,expected_metric_id=old["id"]).status_code==422
    new=manual(ctx,clicks=55,accept_correction=True,expected_metric_id=old["id"],correction_reason="原資料訂正")
    assert new.status_code==201 and new.json()["supersedes_id"]==old["id"]
    preview=csv_preview(ctx,clicks=60,correction_reason="CSV訂正")
    assert commit(ctx,preview).status_code==409
    assert commit(ctx,preview,True).json()["imported_count"]==1
    history=c.get(P+"/metrics",params={"active":"false"}).json()["items"]
    assert {x["clicks"] for x in history}=={50,55,60} and sum(x["active"] for x in history)==1


def test_061_overlap_scopes_currency(ctx):
    c,h,*_=ctx
    assert manual(ctx).status_code==201
    assert manual(ctx,period_start="2026-12-19",period_end="2026-12-24").status_code==409
    ch=c.post(P+"/channels",headers=h,json={"kind":"web","label":"fixture"}).json()
    assert manual(ctx,channel_id=ch["id"],commission_minor=300).status_code==201
    assert manual(ctx,currency="USD",commission_minor=700).status_code==201
    result=dashboard(ctx)
    assert result["commissions"]["JPY"]["amount_minor"]==600 and result["commissions"]["USD"]["amount_minor"]==700
    assert next(g for g in result["groups"] if g["currency"]=="JPY")["excluded_detail"]==1


def test_062_aggregate_numbers(ctx):
    c,h,*_=ctx
    manual(ctx)
    r=c.post(P+"/costs",headers=h,json={"service":"fixture","amount_jpy":100,"incurred_on":START,"status":"actual","reference":"fixture receipt"})
    assert r.status_code==201
    a=dashboard(ctx);g=a["groups"][0]
    assert g["ctr"]==5 and g["conversion_rate"]==10 and a["net_jpy"]==500
    assert a["costs_jpy"]["actual"]==100 and a["work_minutes"] is None


def test_063_null_zero_negative(ctx):
    c,h,*_=ctx
    assert manual(ctx,clicks=-1).status_code==422
    assert manual(ctx,commission_minor=-100).status_code==422
    assert manual(ctx,commission_minor=-100,correction_reason="確定報酬の取消補正",impressions=0,clicks=0,orders=None).status_code==201
    a=dashboard(ctx);g=a["groups"][0]
    assert g["values"]["orders"] is None and g["values"]["clicks"]==0 and g["ctr"] is None and g["conversion_rate"] is None
    assert a["net_jpy"] is None and a["commissions"]["JPY"]["amount_minor"]==-100
    assert c.post(P+"/costs",headers=h,json={"service":"fixture","amount_jpy":-1,"incurred_on":START,"status":"actual","reference":"x"}).status_code==422


def test_064_jst_partial_coverage(ctx):
    assert analytics.week_bounds(datetime(2026,12,20,14,59,59,tzinfo=UTC))==(START,END)
    assert analytics.week_bounds(datetime(2026,12,20,15,0,0,tzinfo=UTC))==(END,"2026-12-28")
    assert manual(ctx,period_start="2026-12-13",period_end="2026-12-16").status_code==201
    assert manual(ctx,period_start="2026-12-16",period_end="2026-12-19",impressions=None).status_code==201
    g=dashboard(ctx)["groups"][0]
    assert not g["coverage_complete"] and g["excluded_partial"]==1 and g["values"]["impressions"] is None and g["ctr"] is None
    assert dashboard(ctx,"2026-12-28","2027-01-04")["groups"]==[]


def test_065_dashboard_api(ctx,cfg):
    c,*_=ctx
    assert dashboard(ctx)["groups"]==[]
    manual(ctx)
    eng=engine_for(cfg.db)
    with eng.begin() as conn:
        analytics.insert(conn,"jobs",{"id":"fixture-error","type":"generate","idempotency_key":"fixture-error",
             "state":"failed","attempts":3,"created_at":"2026-12-15T00:00:00+00:00","error_code":"MOCK_RETRY_EXHAUSTED"})
    eng.dispose()
    p,e,ch=setup(ctx)
    from test_content import create
    create(ctx,p,e,ch)
    a=dashboard(ctx)
    assert a["needs_review"]==1 and a["products_count"]==1 and a["errors"][0]["error_code"]=="MOCK_RETRY_EXHAUSTED"
    assert a["groups"][0]["sources"][0]["source_ref"]=="fixture ASP"
    assert c.get(P+"/dashboard",params={"start":END,"end":START}).status_code==422


def test_066_weekly_versions(ctx):
    c,h,*_=ctx
    manual(ctx)
    def work(minutes):
        return c.post(P+"/work-logs",headers=h,json={"worked_on":START,"minutes":minutes,"task":"fixture"})
    assert work(30).status_code==201
    assert work(1411).status_code==422
    assert c.post(P+"/reports/weekly",headers=h,json={"week_start":"2026-12-15"}).status_code==422
    r1=c.post(P+"/reports/weekly",headers=h,json={"week_start":START}).json()
    settings=c.get(P+"/settings").json()
    def decide(r,decision):
        return c.post(P+"/reports/"+r["id"]+"/decision",headers=h,json={"decision":decision,"expected_version":r["version"],"reason":"確認"})
    assert decide(r1,"accepted").status_code==200
    assert work(45).status_code==201
    r2=c.post(P+"/reports/weekly",headers=h,json={"week_start":START}).json()
    assert r2["version_no"]==2 and r2["snapshot"]["current"]["work_minutes"]==75
    assert c.get(P+"/reports/"+r1["id"]).json()["snapshot"]["current"]["work_minutes"]==30
    assert decide(r1,"rejected").status_code==409 and decide(r2,"rejected").status_code==200
    assert c.get(P+"/settings").json()==settings


def test_067_budget_mock(ctx,cfg):
    c,h,*_=ctx
    assert c.get(P+"/settings").json()["budget_jpy"]==0
    eng=engine_for(cfg.db)
    with pytest.raises(HTTPException,match="422"): analytics.reserve_mock(eng,"zero","2026-12",1,0)
    with pytest.raises(HTTPException,match="422"): analytics.reserve_mock(eng,"unknown","2026-12",None,100)
    assert c.post(P+"/costs",headers=h,json={"service":"fixture","amount_jpy":25,"incurred_on":START,"status":"actual","reference":"fixture"}).status_code==201
    def reserve(key):
        try: return analytics.reserve_mock(eng,key,"2026-12",75,100)
        except HTTPException as exc: return exc.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        result=list(pool.map(reserve,["one","two"]))
    assert result.count(422)==1
    winner=next(x for x in result if isinstance(x,dict))
    assert reserve(winner["idem_key"])==winner
    with eng.connect() as conn: assert conn.execute(text("SELECT count(*) FROM mock_reservations")).scalar_one()==1
    eng.dispose()
    assert c.get(P+"/settings").json()["paid_calls_enabled"] is False


def test_068_pause_internal(ctx,monkeypatch):
    c,h,*_=ctx;p,_e,_ch=setup(ctx)
    def deny(*a,**kw): raise AssertionError("network")
    monkeypatch.setattr("socket.create_connection",deny)
    s=c.get(P+"/settings").json()
    assert c.patch(P+"/settings",headers=h,json={"expected_version":s["version"],"provider":"template"}).status_code==200
    assert c.post(P+"/operations/pause",headers=h,json={"reason":"fixture"}).status_code==200
    assert c.post(P+f"/products/{p['id']}/ideas",headers=h).status_code==201
    assert manual(ctx).status_code==201 and commit(ctx,csv_preview(ctx)).status_code==200
    assert c.get(P+"/settings").json()["external_integrations_enabled"] is False


def test_069_mock_retry(ctx,monkeypatch,cfg):
    c,h,*_=ctx;p,_e,_ch=setup(ctx);path=P+f"/products/{p['id']}/ideas"
    original=content.adapter;calls=[]
    def retry(*a):
        calls.append(1)
        if len(calls)==1: raise MockRateLimited()
        if len(calls)==2: raise TimeoutError()
        return original(*a)
    monkeypatch.setattr(content,"adapter",retry)
    a=c.post(path,headers=h,json={"idempotency_key":"same"})
    assert a.status_code==201 and len(calls)==3
    assert c.post(path,headers=h,json={"idempotency_key":"same"}).json()==a.json() and len(calls)==3
    before=len(c.get(path).json()["items"])
    for failure,expected in [(TimeoutError,3),(MockAmbiguous,1)]:
        calls.clear()
        def fail(*a,failure=failure): calls.append(1);raise failure()
        monkeypatch.setattr(content,"adapter",fail)
        assert c.post(path,headers=h,json={"idempotency_key":failure.__name__}).status_code==503
        assert len(calls)==expected and len(c.get(path).json()["items"])==before
    eng=engine_for(cfg.db)
    with eng.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM jobs WHERE type='generate' AND state='failed'")).scalar_one()==2
    eng.dispose()


def test_070_external_disabled(ctx,monkeypatch):
    c,h,*_=ctx
    def deny(*a,**kw): raise AssertionError("network")
    monkeypatch.setattr("socket.create_connection",deny)
    s=c.get(P+"/settings").json()
    for flag in ("external_integrations_enabled","paid_calls_enabled","publish_enabled"):
        assert c.patch(P+"/settings",headers=h,json={"expected_version":s["version"],"provider":"mock",flag:True}).status_code==422
    assert c.patch(P+"/settings",headers=h,json={"expected_version":s["version"],"provider":"openai"}).status_code==422
    assert c.post(P+"/publish",headers=h,json={"url":"https://example.org"}).status_code==404
    assert c.post(P+"/operations/resume",headers=h,json={"reason":"local","expected_version":s["version"]}).status_code==200
    assert not c.get(P+"/settings").json()["external_integrations_enabled"]


def test_phase4_backup_upgrade(tmp_path):
    from alembic import command
    from alembic.config import Config as AlembicConfig

    from app.backup import backup, restore
    from app.db import BASE, migrate

    old=tmp_path/"old.db";engine=engine_for(old)
    with engine.connect() as conn:
        conf=AlembicConfig(str(BASE/"alembic.ini"));conf.attributes["connection"]=conn
        command.upgrade(conf,"0004_publications")
        conn.commit()
    engine.dispose()
    archive=backup(old,tmp_path/"archives")
    restore(archive,tmp_path/"restored");migrate(tmp_path/"restored/app.db")
    engine=engine_for(tmp_path/"restored/app.db")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()=="0005_analytics"
        assert conn.execute(text("SELECT count(*) FROM site_settings")).scalar_one()==1
        assert conn.execute(text("SELECT count(*) FROM metrics")).scalar_one()==0
    engine.dispose()
