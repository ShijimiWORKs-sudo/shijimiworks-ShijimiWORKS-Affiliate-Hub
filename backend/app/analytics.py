"""Phase 5: manual metrics, conservative aggregates, weekly review and offline guards."""
import csv
import hashlib
import io
import json
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Annotated, Any, Literal
from uuid import uuid4

from fastapi import FastAPI, File, Form, Request, UploadFile
from pydantic import Field, ValidationError, model_validator
from sqlalchemy import text

from .content import all_rows, approval, draft_context, dump, insert
from .products import MAX_BYTES, MAX_ROWS, Input, digest, error, row, stamp

P="/api/v1"
JST=timezone(timedelta(hours=9),"JST")
FIELDS=("impressions","clicks","orders","approved_orders","commission_minor")
HEADERS=("provider_code","channel_id","period_start","period_end","currency",*FIELDS,"source_ref","correction_reason")
Count=Annotated[int,Field(ge=0,le=10**12)]


def parse_day(value):
    d=date.fromisoformat(value)
    if d.isoformat()!=value: raise ValueError("YYYY-MM-DD required")
    return d


def week_bounds(value=None):
    now=(value or datetime.now(UTC)).astimezone(JST).date()
    start=now-timedelta(days=now.weekday())
    return start.isoformat(),(start+timedelta(days=7)).isoformat()


class Metric(Input):
    provider_id: str
    channel_id: str | None=None
    period_start: str
    period_end: str
    currency: str=Field(pattern=r"^[A-Z]{3}$")
    impressions: Count | None=None
    clicks: Count | None=None
    orders: Count | None=None
    approved_orders: Count | None=None
    commission_minor: int | None=Field(default=None,ge=-10**12,le=10**12)
    source_ref: str=Field(min_length=1,max_length=500)
    correction_reason: str=Field(default="",max_length=500)

    @model_validator(mode="after")
    def check(self):
        if parse_day(self.period_end)<=parse_day(self.period_start):
            raise ValueError("invalid period")
        if not self.source_ref.strip(): raise ValueError("source required")
        if self.commission_minor is not None and self.commission_minor<0 and not self.correction_reason.strip():
            raise ValueError("negative commission requires explanation")
        return self


class ManualMetric(Metric):
    accept_correction: bool=False
    expected_metric_id: str | None=None


class Cost(Input):
    service: str=Field(min_length=1,max_length=120)
    amount_jpy: Count
    incurred_on: str
    status: Literal["estimated","reserved","actual","cancelled"]
    reference: str=Field(default="",max_length=500)

    @model_validator(mode="after")
    def check(self):
        parse_day(self.incurred_on)
        if not self.service.strip() or (self.status=="actual" and not self.reference.strip()):
            raise ValueError("actual cost requires source")
        return self


class Work(Input):
    worked_on: str
    minutes: int=Field(ge=0,le=1440)
    task: str=Field(min_length=1,max_length=120)
    note: str=Field(default="",max_length=500)

    @model_validator(mode="after")
    def check(self):
        parse_day(self.worked_on)
        if not self.task.strip(): raise ValueError("task required")
        return self


class Week(Input):
    week_start: str

    @model_validator(mode="after")
    def check(self):
        if parse_day(self.week_start).weekday()!=0: raise ValueError("Monday required")
        return self


class Decision(Input):
    decision: Literal["accepted","rejected"]
    expected_version: int=Field(ge=1)
    reason: str=Field(min_length=1,max_length=1000)


def metric_values(m):
    return m.model_dump()|{"scope_key":"channel:"+m.channel_id if m.channel_id else "provider_total"}


def metric_compare(conn,m):
    row(conn,"providers",m.provider_id)
    if m.channel_id: row(conn,"channels",m.channel_id)
    values=metric_values(m)
    overlaps=all_rows(conn,"SELECT * FROM metrics WHERE active=1 AND provider_id=:provider_id AND scope_key=:scope_key "
                      "AND currency=:currency AND period_start<:period_end AND period_end>:period_start",values)
    if not overlaps: return "new",None
    if len(overlaps)!=1 or overlaps[0]["period_start"]!=m.period_start or overlaps[0]["period_end"]!=m.period_end:
        error(409,"PERIOD_OVERLAP","重複期間を原資料で分割してください。")
    old=overlaps[0]
    return ("same" if all(old[k]==values[k] for k in FIELDS) else "correction"),old


def save_metric(conn,m,accept=False,expected=None):
    state,old=metric_compare(conn,m)
    if state=="same": return old,"same"
    if state=="correction":
        assert old is not None
        if not accept or old["id"]!=expected:
            error(409,"CORRECTION_REQUIRED","旧値を確認し、訂正を明示してください。")
        if not m.correction_reason.strip(): error(422,"CORRECTION_REASON_REQUIRED","訂正理由を入力してください。")
        conn.execute(text("UPDATE metrics SET active=0 WHERE id=:i"),{"i":old["id"]})
    elif expected is not None:
        error(409,"VERSION_CONFLICT","再確認してください。")
    v=metric_values(m)|{"id":str(uuid4()),"imported_at":stamp(),"supersedes_id":old["id"] if old else None,"active":1}
    insert(conn,"metrics",v)
    return v,state


def metric_preview(engine,raw,encoding,audit,request):
    if encoding not in ("utf-8","utf-8-sig","cp932"): error(422,"UNSUPPORTED_IMPORT","文字コードを確認してください。")
    if len(raw)>MAX_BYTES: error(413,"FILE_TOO_LARGE","5MiB以内にしてください。")
    rows=[];issues=[];seen=set();intervals: dict[tuple,list[tuple[str,str]]]={}
    with engine.begin() as conn:
        try:
            reader=csv.reader(io.StringIO(raw.decode("utf-8-sig" if encoding=="utf-8" else encoding),newline=""),strict=True)
            header=next(reader,[])
            if len(header)!=len(HEADERS) or set(header)!=set(HEADERS):
                raise ValueError("header")
            for index,record in enumerate(reader,2):
                if index>MAX_ROWS+1: error(413,"TOO_MANY_ROWS","5000行以内にしてください。")
                if len(record)!=len(header):
                    issues.append({"line":index,"field":"row","code":"COLUMN_COUNT"});continue
                d=dict(zip(header,record,strict=True))
                try:
                    provider=conn.execute(text("SELECT id FROM providers WHERE code=:c"),{"c":d["provider_code"]}).scalar()
                    if provider is None: raise ValueError("provider")
                    values={k:int(d[k]) if d[k]!="" and d[k].lstrip("-").isascii() and d[k].lstrip("-").isdigit() else None for k in FIELDS}
                    if any(d[k] and values[k] is None for k in FIELDS): raise ValueError("integer")
                    m=Metric(provider_id=provider,channel_id=d["channel_id"] or None,period_start=d["period_start"],period_end=d["period_end"],
                             currency=d["currency"],source_ref=d["source_ref"],correction_reason=d["correction_reason"],**values)
                    key=(m.provider_id,m.channel_id,m.currency,m.period_start,m.period_end)
                    if key in seen: raise ValueError("duplicate")
                    seen.add(key)
                    scope=key[:3]
                    if any(a<m.period_end and z>m.period_start for a,z in intervals.get(scope,[])):
                        raise ValueError("overlapping rows")
                    intervals.setdefault(scope,[]).append((m.period_start,m.period_end))
                    action,old=metric_compare(conn,m)
                    rows.append({"line":index,"metric":m.model_dump(),"action":action,"old":old})
                except (ValidationError,ValueError):
                    issues.append({"line":index,"field":"row","code":"INVALID_METRIC"})
                except Exception as exc:
                    # HTTPException from registry/overlap; never include submitted values in diagnostics.
                    from fastapi import HTTPException
                    if not isinstance(exc,HTTPException): raise
                    issues.append({"line":index,"field":"period","code":exc.detail.get("code","INVALID_METRIC") if isinstance(exc.detail,dict) else "INVALID_METRIC"})
        except (ValueError,UnicodeError,csv.Error):
            issues.append({"line":1,"field":"file","code":"INVALID_CSV"})
        if not rows and not issues: issues.append({"line":1,"field":"file","code":"EMPTY"})
        bid=str(uuid4());raw_hash=hashlib.sha256(raw).hexdigest()
        insert(conn,"import_batches",{"id":bid,"kind":"metrics","digest":raw_hash,"normalized_digest":digest([r["metric"] for r in rows]),
            "status":"preview","valid_rows":dump(rows),"errors":dump(issues),"created_at":stamp(),
            "expires_at":(datetime.now(UTC)+timedelta(hours=24)).isoformat(),"imported_count":0})
        audit(conn,request,"preview","import_batches",bid)
        return {"id":bid,"digest":raw_hash,"kind":"metrics","status":"preview","total":len(rows),"rows":rows[:100],"errors":issues}


def metric_commit(conn,b,accept):
    rows=json.loads(b["valid_rows"]);count=0
    for item in rows:
        m=Metric.model_validate(item["metric"])
        action,old=metric_compare(conn,m)
        expected=item["old"]["id"] if item["old"] else None
        # Exact re-import is no-op even if another request already committed it.
        if action!="same":
            if action!=item["action"] or (old["id"] if old else None)!=expected:
                error(409,"PREVIEW_CHANGED","再プレビューしてください。")
            _,state=save_metric(conn,m,accept,expected)
            count+=state!="same"
    return count


def covered(rows,start,end):
    cursor=start
    for r in sorted(rows,key=lambda x:x["period_start"]):
        if r["period_start"]!=cursor: return False
        cursor=r["period_end"]
    return cursor==end


def ratio(n,d):
    return None if n is None or d is None or d==0 else round(n/d*100,6)


def aggregate(conn,start,end):
    try:
        if parse_day(end)<=parse_day(start): raise ValueError("range")
    except ValueError: error(422,"INVALID_PERIOD","期間を確認してください。")
    allm=all_rows(conn,"SELECT * FROM metrics WHERE active=1 AND period_start<:e AND period_end>:s ORDER BY provider_id,currency,scope_key,period_start",
                  {"s":start,"e":end})
    groups: dict[tuple[str,str],list[dict[str,Any]]]={}
    for m in allm: groups.setdefault((m["provider_id"],m["currency"]),[]).append(m)
    results=[]
    for (pid,currency),records in groups.items():
        total=any(r["scope_key"]=="provider_total" for r in records)
        considered=[r for r in records if not total or r["scope_key"]=="provider_total"]
        chosen=[r for r in considered if r["period_start"]>=start and r["period_end"]<=end]
        scopes={r["scope_key"] for r in considered}
        coverage=bool(chosen) and all(covered([x for x in chosen if x["scope_key"]==scope],start,end) for scope in scopes)
        values={};complete={}
        for f in FIELDS:
            known=[r[f] for r in chosen if r[f] is not None]
            values[f]=sum(known) if known else None
            complete[f]=coverage and len(known)==len(chosen)
        provider=row(conn,"providers",pid)
        results.append({"provider_id":pid,"provider_name":provider["name"],"currency":currency,"scope":"provider_total" if total else "channel_detail",
            "coverage_complete":coverage,"excluded_partial":len(considered)-len(chosen),"excluded_detail":len(records)-len(considered),
            "values":values,"complete_fields":complete,"sources":[{"source_ref":r["source_ref"],"imported_at":r["imported_at"],
                "period_start":r["period_start"],"period_end":r["period_end"],"scope_key":r["scope_key"]} for r in chosen],
            "ctr":ratio(values["clicks"],values["impressions"]) if complete["clicks"] and complete["impressions"] else None,
            "conversion_rate":ratio(values["orders"],values["clicks"]) if complete["orders"] and complete["clicks"] else None})
    costs=all_rows(conn,"SELECT * FROM costs WHERE incurred_on>=:s AND incurred_on<:e",{"s":start,"e":end})
    cost_totals={status:sum(r["amount_jpy"] for r in costs if r["status"]==status) if any(r["status"]==status for r in costs) else None
                 for status in ("actual","estimated","reserved","cancelled")}
    currencies: dict[str,list[dict[str,Any]]]={}
    for g in results:
        currencies.setdefault(g["currency"],[]).append(g)
    commissions={currency:{"amount_minor":sum(g["values"]["commission_minor"] for g in gs if g["values"]["commission_minor"] is not None)
        if any(g["values"]["commission_minor"] is not None for g in gs) else None,
        "complete":all(g["complete_fields"]["commission_minor"] for g in gs)} for currency,gs in currencies.items()}
    jpy=commissions.get("JPY");actual=cost_totals["actual"]
    net=jpy["amount_minor"]-actual if jpy and jpy["complete"] and jpy["amount_minor"] is not None and actual is not None else None
    logs=all_rows(conn,"SELECT * FROM work_logs WHERE worked_on>=:s AND worked_on<:e",{"s":start,"e":end})
    # Count publication confirmations by JST day, not UTC calendar date.
    start_utc=datetime.combine(parse_day(start),datetime.min.time(),JST).astimezone(UTC).isoformat()
    end_utc=datetime.combine(parse_day(end),datetime.min.time(),JST).astimezone(UTC).isoformat()
    publications=conn.execute(text("SELECT count(*) FROM publications WHERE published_at>=:s AND published_at<:e AND status IN ('published','superseded','withdrawal_pending','withdrawn')"),{"s":start_utc,"e":end_utc}).scalar_one()
    errors=all_rows(conn,"SELECT id,type,state,error_code,created_at FROM jobs WHERE state IN ('failed','interrupted') AND created_at>=:s AND created_at<:e ORDER BY created_at DESC",{"s":start_utc,"e":end_utc})
    return {"period_start":start,"period_end":end,"timezone":"Asia/Tokyo","groups":results,"commissions":commissions,
            "costs_jpy":cost_totals,"cost_sources":[{"service":r["service"],"reference":r["reference"],"incurred_on":r["incurred_on"],"status":r["status"],"amount_jpy":r["amount_jpy"]} for r in costs],
            "net_jpy":net,"work_minutes":sum(r["minutes"] for r in logs) if logs else None,"published_count":publications,
            "errors":errors,"coverage_complete":bool(results) and all(g["coverage_complete"] for g in results)}


def dashboard(conn,start,end):
    a=aggregate(conn,start,end)
    current=all_rows(conn,"SELECT current_revision_id FROM drafts WHERE current_revision_id IS NOT NULL")
    review_count=0
    for r in current:
        rev,d,p=draft_context(conn,r["current_revision_id"])
        ok,_=approval(conn,rev,d,p)
        if not ok: review_count+=1
    return a|{"needs_review":review_count,"products_count":conn.execute(text("SELECT count(*) FROM products WHERE status='active'")).scalar_one(),
              "external_enabled":False}


def report_row(r):
    return r|{"snapshot":json.loads(r["snapshot"]),"suggestions":json.loads(r["suggestions"])}


def reserve_mock(engine,key,month,estimate,limit):
    """Isolated mock ledger only. No route, provider calls, or actual charges."""
    if estimate is None or estimate<0 or limit<0: error(422,"ESTIMATE_UNKNOWN","見積額を確認してください。")
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        old=conn.execute(text("SELECT * FROM mock_reservations WHERE idem_key=:k"),{"k":key}).mappings().first()
        if old:
            if old["estimate_jpy"]!=estimate or old["month"]!=month: error(409,"IDEMPOTENCY_CONFLICT","予約内容が異なります。")
            return dict(old)
        day=parse_day(month+"-01");end=(day.replace(day=28)+timedelta(days=4)).replace(day=1).isoformat()
        used=conn.execute(text("SELECT coalesce(sum(amount_jpy),0) FROM costs WHERE status IN ('actual','reserved') AND incurred_on>=:s AND incurred_on<:e"),
                          {"s":day.isoformat(),"e":end}).scalar_one()
        reserved=conn.execute(text("SELECT coalesce(sum(estimate_jpy),0) FROM mock_reservations WHERE month=:m"),{"m":month}).scalar_one()
        if limit==0 or used+reserved+estimate>limit: error(422,"BUDGET_DENIED","予算上限を超えるか、有料処理は無効です。")
        v={"id":str(uuid4()),"idem_key":key,"month":month,"estimate_jpy":estimate,"created_at":stamp()}
        insert(conn,"mock_reservations",v);return v


def register(app: FastAPI,engine,audit):
    @app.get(P+"/metrics")
    def metrics(active: bool=True,page: int=1,page_size: int=20,provider_id: str | None=None):
        if page<1 or not 1<=page_size<=100: error(422,"BAD_PAGE","ページを確認してください。")
        with engine.connect() as conn:
            where=" WHERE (:a=0 OR active=1) AND (:p IS NULL OR provider_id=:p)"
            params={"a":int(active),"p":provider_id}
            total=conn.execute(text("SELECT count(*) FROM metrics"+where),params).scalar_one()
            return {"items":all_rows(conn,"SELECT * FROM metrics"+where+" ORDER BY imported_at DESC,id LIMIT :n OFFSET :o",params|{"n":page_size,"o":(page-1)*page_size}),
                    "total":total,"page":page,"page_size":page_size}

    @app.post(P+"/metrics",status_code=201)
    def add_metric(b: ManualMetric,request: Request):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            m=Metric.model_validate(b.model_dump(exclude={"accept_correction","expected_metric_id"}))
            result,state=save_metric(conn,m,b.accept_correction,b.expected_metric_id)
            audit(conn,request,"metric_"+state,"metrics",result["id"])
            return result|{"action":state}

    @app.post(P+"/metrics/import",status_code=201)
    def preview(request: Request,file: Annotated[UploadFile,File()],encoding: Annotated[str,Form()]="utf-8"):
        raw=file.file.read(MAX_BYTES+1);file.file.close()
        return metric_preview(engine,raw,encoding,audit,request)

    @app.get(P+"/costs")
    def costs():
        with engine.connect() as conn: return {"items":all_rows(conn,"SELECT * FROM costs ORDER BY incurred_on DESC,id LIMIT 100")}

    @app.post(P+"/costs",status_code=201)
    def add_cost(b: Cost,request: Request):
        v=b.model_dump()|{"id":str(uuid4()),"created_at":stamp()}
        with engine.begin() as conn:
            insert(conn,"costs",v);audit(conn,request,"create","costs",v["id"]);return v

    @app.get(P+"/work-logs")
    def logs():
        with engine.connect() as conn: return {"items":all_rows(conn,"SELECT * FROM work_logs ORDER BY worked_on DESC,id LIMIT 100")}

    @app.post(P+"/work-logs",status_code=201)
    def add_log(b: Work,request: Request):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            used=conn.execute(text("SELECT coalesce(sum(minutes),0) FROM work_logs WHERE worked_on=:d"),{"d":b.worked_on}).scalar_one()
            if used+b.minutes>1440: error(422,"WORK_TIME_LIMIT","1日1440分以内にしてください。")
            v=b.model_dump()|{"id":str(uuid4()),"created_at":stamp()}
            insert(conn,"work_logs",v);audit(conn,request,"create","work_logs",v["id"]);return v

    @app.get(P+"/dashboard")
    def get_dashboard(start: str | None=None,end: str | None=None):
        if (start is None)!=(end is None): error(422,"INVALID_PERIOD","開始・終了を指定してください。")
        if start is None: start,end=week_bounds()
        with engine.connect() as conn: return dashboard(conn,start,end)

    @app.get(P+"/reports")
    def reports():
        with engine.connect() as conn: return {"items":[report_row(r) for r in all_rows(conn,"SELECT * FROM weekly_reports ORDER BY week_start DESC,version_no DESC LIMIT 100")]}

    @app.post(P+"/reports/weekly",status_code=201)
    def weekly(b: Week,request: Request):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            first=parse_day(b.week_start);end=(first+timedelta(days=7)).isoformat()
            current=aggregate(conn,b.week_start,end);previous=aggregate(conn,(first-timedelta(days=7)).isoformat(),b.week_start)
            version=conn.execute(text("SELECT coalesce(max(version_no),0) FROM weekly_reports WHERE week_start=:s"),{"s":b.week_start}).scalar_one()+1
            suggestions=[]
            if not current["coverage_complete"] or any(not g["complete_fields"]["commission_minor"] for g in current["groups"]):
                suggestions.append("成果原資料の期間・欠測・確定報酬を確認する")
            if current["costs_jpy"]["actual"] is None: suggestions.append("実費の記録を確認する")
            if current["work_minutes"] is None: suggestions.append("作業時間の手動記録を検討する")
            if current["errors"]: suggestions.append("失敗ジョブの原因と再実行条件を確認する")
            if not suggestions: suggestions.append("前週の出典と同条件で成果を比較し、次週の施策を人間が判断する")
            v={"id":str(uuid4()),"week_start":b.week_start,"version_no":version,"snapshot":dump({"current":current,"previous":previous}),
                "suggestions":dump(suggestions),"status":"draft","created_at":stamp(),"version":1}
            insert(conn,"weekly_reports",v);audit(conn,request,"create","weekly_reports",v["id"]);return report_row(v)

    @app.get(P+"/reports/{rid}")
    def report(rid: str):
        with engine.connect() as conn: return report_row(row(conn,"weekly_reports",rid))

    @app.post(P+"/reports/{rid}/decision")
    def decide(rid: str,b: Decision,request: Request):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            r=row(conn,"weekly_reports",rid)
            latest=conn.execute(text("SELECT max(version_no) FROM weekly_reports WHERE week_start=:s"),{"s":r["week_start"]}).scalar_one()
            if r["version"]!=b.expected_version or r["status"]!="draft" or r["version_no"]!=latest:
                error(409,"VERSION_CONFLICT","最新の未審査版を指定してください。")
            if not b.reason.strip(): error(422,"REASON_REQUIRED","理由を入力してください。")
            conn.execute(text("UPDATE weekly_reports SET status=:s,decided_at=:t,decision_reason=:r,version=version+1 WHERE id=:id"),
                         {"s":b.decision,"t":stamp(),"r":b.reason,"id":rid})
            audit(conn,request,b.decision,"weekly_reports",rid);return report_row(row(conn,"weekly_reports",rid))
