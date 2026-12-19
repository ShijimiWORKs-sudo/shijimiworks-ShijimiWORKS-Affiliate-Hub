"""Phase 4: isolated static renderer, export ledger and manual publication records.

Normal HTTP registration never enables distribution or public-side operations.
The internal service's explicit distribution argument is used only by isolated
integration tests until G2/G3 are approved; it is not an environment setting.
"""
import hashlib
import html
import ipaddress
import json
import os
import re
import shutil
import tempfile
import threading
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from pydantic import Field
from sqlalchemy import text

from .content import all_rows, approval, draft_context, dump, insert, policy, verify_hash
from .products import HOSTS, Input, digest, error, norm, row, safe_url, stamp

P = "/api/v1"
CSS = """*{box-sizing:border-box}body{margin:0;font-family:system-ui,sans-serif;color:#233241;background:#f7f8fa;line-height:1.8}
header,main,footer{max-width:920px;margin:auto;padding:1rem}header{border-bottom:1px solid #cbd5e1}nav{display:flex;gap:1rem;flex-wrap:wrap}a{color:#075985;text-decoration:underline;overflow-wrap:anywhere}
a:focus-visible{outline:3px solid #b45309;outline-offset:4px}main{background:white;min-height:50vh}h1,h2,p,li{overflow-wrap:anywhere}h1{font-size:clamp(1.5rem,4vw,2.4rem)}
article{border-bottom:1px solid #e2e8f0;padding:1rem 0}.disclosure{border:2px solid #854d0e;padding:.6rem;font-weight:bold;background:#fffbeb}
ul{padding-left:1.5rem}footer{font-size:.9rem}.preview{background:#fef3c7;padding:.5rem;font-weight:bold}a{min-height:24px}"""
HEX = r"^[0-9a-f]{64}$"


class Selection(Input):
    revision_id: str
    hash: str = Field(pattern=HEX)


class ExportInput(Input):
    kind: Literal["preview","site"]
    revisions: list[Selection] = Field(min_length=1,max_length=100)
    idempotency_key: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")


class SiteSettings(Input):
    site_name: str = Field(max_length=120)
    contact_url: str = Field(max_length=2048)
    privacy_url: str = Field(max_length=2048)
    advertising_url: str = Field(max_length=2048)
    public_url: str = Field(max_length=2048)
    expected_version: int = Field(ge=1)


class CopyInput(Input):
    hash: str = Field(pattern=HEX)


class PublicationInput(Input):
    revision_id: str
    export_id: str | None = None
    channel_id: str
    url: str = Field(max_length=2048)
    published_at: str
    confirmed: bool
    notes: str = Field(default="",max_length=1000)


class Withdraw(Input):
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=1,max_length=1000)
    external_removed_confirmed: bool


def public_url(value):
    if not value or any(c.isspace() or ord(c)<32 for c in value) or "\\" in value:
        raise ValueError("invalid URL")
    u=urlsplit(value)
    h=u.hostname
    if (u.scheme!="https" or not h or "." not in h or h.endswith((".local",".localhost",".internal"))
        or u.username is not None or u.password is not None or u.port not in (None,443)
        or u.netloc.lower() not in {h,h+":443"}):
        raise ValueError("invalid URL")
    try:
        ipaddress.ip_address(h)
    except ValueError:
        return value
    raise ValueError("IP disallowed")


def valid_site(site):
    if not site["site_name"].strip():
        return False
    try:
        for k in ("contact_url","privacy_url","advertising_url","public_url"):
            public_url(site[k])
    except ValueError:
        return False
    return True


def esc(s):
    return html.escape(str(s),quote=True)


def fixed_slug(value):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}",value):
        raise ValueError("unsafe slug")
    return value


def page(title,body,site,depth=0,preview=False):
    prefix="../"*depth
    site_name=esc(site.get("site_name") or "ShijimiWORKS プレビュー")
    nav="" if preview else f'<nav aria-label="サイト内"><a href="{prefix}index.html">トップ</a><a href="{prefix}categories/index.html">カテゴリ</a><a href="{prefix}about/index.html">サイトについて</a></nav>'
    foot="" if preview else " ".join(f'<a href="{prefix}{k}/index.html">{label}</a>' for k,label in
        (("advertising","広告について"),("privacy","プライバシー"),("contact","お問い合わせ")))
    return f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; base-uri 'none'; form-action 'none'">
<title>{esc(title)} | {site_name}</title><link rel="stylesheet" href="{prefix}style.css"></head><body>
<header><strong>{site_name}</strong>{nav}</header><main>{'<p class="preview">プレビュー・非公開・配布禁止</p>' if preview else ''}<h1>{esc(title)}</h1>{body}</main><footer>{foot}</footer></body></html>'''


def article(a,preview=False):
    body="".join(f"<p>{esc(line)}</p>" for line in a["body"].splitlines() if line.strip())
    disclosure=f'<p class="disclosure">{esc(a["disclosure"])}</p>' if a["disclosure"] else ""
    refs=[]
    for url in a["sources"]:
        try: refs.append(f'<li><a href="{esc(public_url(url))}">出典</a></li>')
        except ValueError: continue
    links=[]
    if not preview:
        if a["article_type"]=="affiliate" and (not a["disclosure"] or not a["links"]):
            raise ValueError("advertisement missing")
        if a["article_type"]!="affiliate" and a["links"]:
            raise ValueError("editorial affiliate link")
        for link in a["links"]:
            url=safe_url(link["url"],HOSTS.get(link["provider_code"],set()))
            if not url or link["provider_code"]=="demo":
                raise ValueError("demo or invalid link")
            links.append(f'<li><a rel="sponsored noopener noreferrer" href="{esc(url)}">商品情報（広告）</a></li>')
    return disclosure+f'<p>掲載候補日：{esc(a["date"][:10])} / {("広告記事" if a["article_type"]=="affiliate" else "非広告記事")}</p>'+body+(
        '<h2>商品リンク</h2><ul>'+"".join(links)+"</ul>" if links else "")+(
        '<h2>出典</h2><ul>'+"".join(refs)+"</ul>" if refs else "")


def render(site,articles,preview=False):
    """Pure renderer: returns a strict allowlist of files; no filesystem/network."""
    files={"style.css":CSS}
    if preview:
        files["preview.html"]=page("記事プレビュー","".join("<article><h2>"+esc(a["title"])+"</h2>"+article(a,True)+"</article>" for a in articles),site,preview=True)
        return files
    if not valid_site(site):
        raise ValueError("site settings missing")
    cards=[];categories: dict[str,list]= {}
    for a in articles:
        slug=fixed_slug(a["slug"]);cat=fixed_slug(a["category_slug"])
        path=f"articles/{slug}/index.html"
        if path in files: raise ValueError("duplicate slug")
        files[path]=page(a["title"],article(a),site,2)
        card=f'<article><h2><a href="{{prefix}}{path}">{esc(a["title"])}</a></h2><p>{esc(a["date"][:10])}</p></article>'
        cards.append(card.replace("{prefix}",""));categories.setdefault(cat,[]).append((a["category_name"],card))
    files["index.html"]=page("記事一覧","".join(cards),site)
    files["categories/index.html"]=page("カテゴリ","<ul>"+"".join(f'<li><a href="{cat}/index.html">{esc(entries[0][0])}</a></li>' for cat,entries in sorted(categories.items()))+"</ul>",site,1)
    for cat,entries in categories.items():
        files[f"categories/{cat}/index.html"]=page(entries[0][0],"".join(c.replace("{prefix}","../../") for _,c in entries),site,2)
    files["about/index.html"]=page("サイトについて",f'<p>{esc(site["site_name"])}の商品情報メディアです。</p>',site,1)
    for key,label in (("advertising","広告について"),("privacy","プライバシー"),("contact","お問い合わせ")):
        url=public_url(site[key+"_url"])
        files[f"{key}/index.html"]=page(label,f'<p><a href="{esc(url)}">確認先：{label}</a></p>',site,1)
    return files


def safe_root(root):
    # Do not follow a symlink in any filesystem component.
    for p in (root,*root.parents):
        if p.is_symlink(): raise ValueError("symlink")
    root.mkdir(parents=True,exist_ok=True)
    return root


def safe_path(root,relative):
    p=PurePosixPath(relative)
    if p.is_absolute() or "\\" in relative or ".." in p.parts or any(not re.fullmatch(r"[a-z0-9][a-z0-9.-]*",x) for x in p.parts):
        raise ValueError("unsafe path")
    result=root.joinpath(*p.parts)
    for parent in (result,*result.parents):
        if parent.is_symlink(): raise ValueError("symlink")
    if not result.is_relative_to(root): raise ValueError("outside root")
    return result


def write_files(stage,files,meta):
    hashes={}
    for path,data in files.items():
        target=safe_path(stage,path);target.parent.mkdir(parents=True,exist_ok=True)
        raw=data.encode("utf-8")
        with target.open("xb") as f: f.write(raw)
        hashes[path]=hashlib.sha256(raw).hexdigest()
    manifest=meta|{"files":hashes}
    raw=dump(manifest).encode("utf-8")
    with safe_path(stage,"manifest.json").open("xb") as f: f.write(raw)
    return hashlib.sha256(raw).hexdigest()


def snapshot(conn,items,kind,allow_distribution=False):
    site=row(conn,"site_settings",1)
    if kind=="site" and (not allow_distribution or not valid_site(site)):
        error(422,"DISTRIBUTION_DISABLED","配布用出力は別途公開承認・設定が必要です。")
    if len({i.revision_id for i in items})!=len(items):
        error(422,"DUPLICATE_SELECTION","同一版の重複指定はできません。")
    articles=[];policies=[]
    for item in items:
        r,d,p=draft_context(conn,item.revision_id);verify_hash(r,item.hash)
        state=policy(conn,d,p)
        if kind=="site":
            ok,_=approval(conn,r,d,p)
            if not ok or (state["provider"] and state["provider"]["code"]=="demo") or d["channel_id"]!=state["channel"]["id"] or state["channel"]["kind"]!="web":
                error(422,"OUTPUT_DENIED","現行承認版・媒体・権限を確認してください。")
            if conn.execute(text("SELECT count(*) FROM publications WHERE revision_id=:r AND status IN ('withdrawal_pending','withdrawn')"),{"r":r["id"]}).scalar_one():
                error(422,"WITHDRAWAL_PENDING","取り下げ対象です。")
        sources=[e["public_reference"] for e in state["evidence"] if e["public_reference"] and
                 e["permission"]=="allowed" and not e["revoked"] and e["valid_until"] and e["valid_until"]>stamp() and
                 conn.execute(text("SELECT count(*) FROM revision_evidence WHERE revision_id=:r AND evidence_id=:e"),{"r":r["id"],"e":e["id"]}).scalar_one()]
        links=[{"url":l["url"],"provider_code":state["provider"]["code"]} for l in state["links"] if state["provider"] and
               conn.execute(text("SELECT count(*) FROM revision_links WHERE revision_id=:r AND link_id=:l"),{"r":r["id"],"l":l["id"]}).scalar_one()]
        articles.append({"id":r["id"],"hash":r["content_hash"],"title":r["title"],"body":r["body"],"disclosure":r["disclosure"],
            "date":r["created_at"],"article_type":d["article_type"],"slug":d["stable_slug"],"category_slug":state["category"]["slug"],
            "category_name":state["category"]["name"],"sources":sources,"links":links})
        policies.append(digest(state))
    return site,articles,digest({"site":site,"policies":policies})


def export_result(conn,e):
    e=dict(e)
    e["recovery_required"]=False
    if e["status"]=="ready" and e["kind"]=="site":
        items=[Selection(revision_id=x["revision_id"],hash=x["content_hash"]) for x in
               all_rows(conn,"SELECT * FROM export_revisions WHERE export_id=:e ORDER BY revision_id",{"e":e["id"]})]
        try:
            _,_,ph=snapshot(conn,items,"site",True)
            if ph!=e["policy_hash"]: raise ValueError("policy changed")
        except Exception:  # noqa: BLE001 - a failed recheck is fail closed
            e["status"]="stale"
            e["recovery_required"]=True
    if e["status"]=="stale": e["recovery_required"]=True
    return e


def run_export(engine,root,body,allow_distribution=False):
    """Synchronous local export job; commit job ledger before filesystem work."""
    request_hash=digest(body.model_dump(exclude={"idempotency_key"}))
    items=sorted(body.revisions,key=lambda i:i.revision_id)
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        old=conn.execute(text("SELECT e.* FROM exports e JOIN jobs j ON j.id=e.job_id WHERE j.type='export' AND j.idempotency_key=:k"),{"k":body.idempotency_key}).mappings().first()
        if old:
            if old["request_hash"]!=request_hash: error(409,"IDEMPOTENCY_CONFLICT","同じキーの内容が異なります。")
            return export_result(conn,old)
        if conn.execute(text("SELECT count(*) FROM exports WHERE status='running'")).scalar_one():
            error(409,"EXPORT_BUSY","出力処理中です。")
        site,articles,ph=snapshot(conn,items,body.kind,allow_distribution)
        eid,jid=str(uuid4()),str(uuid4())
        insert(conn,"jobs",{"id":jid,"type":"export","idempotency_key":body.idempotency_key,"state":"running",
                            "attempts":1,"created_at":stamp(),"started_at":stamp()})
        insert(conn,"exports",{"id":eid,"job_id":jid,"kind":body.kind,"status":"running","created_at":stamp(),
                              "policy_hash":ph,"request_hash":request_hash})
        for a in articles:
            insert(conn,"export_revisions",{"export_id":eid,"revision_id":a["id"],"content_hash":a["hash"],
                "path":"preview.html" if body.kind=="preview" else f"articles/{a['slug']}/index.html"})
    stage=None
    status="failed";ec: str | None="EXPORT_FAILED";mh: str | None=None;relative: str | None=None
    try:
        root=safe_root(root)
        stage=Path(tempfile.mkdtemp(prefix="staging-",dir=root))
        files=render(site,articles,body.kind=="preview")
        mh=write_files(stage,files,{"kind":body.kind,"created_at":stamp(),
            "revisions":[{"id":a["id"],"hash":a["hash"]} for a in articles]})
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            try:
                _,_,newph=snapshot(conn,items,body.kind,allow_distribution)
                if newph!=ph: raise ValueError("stale")
            except Exception:  # noqa: BLE001 - fail closed before atomic promotion
                status,ec="stale","POLICY_CHANGED"
            else:
                dest=safe_path(root,eid)
                if dest.exists(): raise ValueError("generation exists")
                os.replace(stage,dest)
                relative=eid;status,ec="ready",None
                if body.kind=="site":
                    for a in articles:
                        conn.execute(text("INSERT INTO revision_delivery VALUES (:r,'exported') ON CONFLICT(revision_id) DO NOTHING"),{"r":a["id"]})
            finish(conn,eid,jid,status,ec,mh if status=="ready" else None,relative)
    except (OSError,ValueError):
        with engine.begin() as conn:
            finish(conn,eid,jid,"failed","EXPORT_FAILED",None,None)
    finally:
        if stage is not None and stage.exists(): shutil.rmtree(stage,ignore_errors=True)
    with engine.connect() as conn:
        return export_result(conn,row(conn,"exports",eid))


def finish(conn,eid,jid,status,ec,mh,relative):
    conn.execute(text("UPDATE exports SET status=:s,error_code=:e,manifest_hash=:m,relative_dir=:d WHERE id=:id"),
                 {"s":status,"e":ec,"m":mh,"d":relative,"id":eid})
    conn.execute(text("UPDATE jobs SET state=:s,error_code=:e,finished_at=:t WHERE id=:id"),
                 {"s":"succeeded" if status=="ready" else "failed","e":ec,"t":stamp(),"id":jid})


def sns_copy(conn,rid,h,allow_distribution=False):
    r,d,p=draft_context(conn,rid);verify_hash(r,h)
    ok,_=approval(conn,r,d,p)
    st=policy(conn,d,p)
    if not allow_distribution or not ok or st["channel"]["kind"]!="x" or (st["provider"] and st["provider"]["code"]=="demo"):
        error(422,"COPY_DENIED","承認・媒体・公開条件の確認が必要です。")
    links=[]
    if d["article_type"]=="affiliate":
        if not r["disclosure"]: error(422,"MISSING_DISCLOSURE","広告表示が必要です。")
        for l in st["links"]:
            if conn.execute(text("SELECT count(*) FROM revision_links WHERE revision_id=:r AND link_id=:l"),{"r":rid,"l":l["id"]}).scalar_one():
                links.append(safe_url(l["url"],HOSTS.get(st["provider"]["code"],set())))
    value="\n".join(x for x in (r["disclosure"],r["title"],r["body"],*links) if x)
    count=sum(1 if ord(c)<128 else 2 for c in value)
    if count>280: error(422,"SNS_TOO_LONG","280相当を超えています。")
    sh=digest(norm(value))
    if conn.execute(text("SELECT count(*) FROM sns_copies WHERE text_hash=:h"),{"h":sh}).scalar_one():
        error(409,"DUPLICATE_COPY","同一文面はコピー済みです。")
    insert(conn,"sns_copies",{"id":str(uuid4()),"revision_id":rid,"text_hash":sh,"policy_hash":digest(st),"created_at":stamp()})
    return {"text":value,"estimated_weight":count,"posted":False}


def record_publication(conn,b,allow_distribution=False):
    if not allow_distribution or not b.confirmed: error(422,"PUBLICATION_UNCONFIRMED","実際の掲載確認と公開承認が必要です。")
    try:
        url=public_url(b.url);dt=datetime.fromisoformat(b.published_at)
        if dt.tzinfo is None or dt>datetime.now(UTC): raise ValueError("date")
    except ValueError: error(422,"INVALID_PUBLICATION","掲載URLと時刻を確認してください。")
    r,d,p=draft_context(conn,b.revision_id)
    ok,_=approval(conn,r,d,p)
    if not ok or d["channel_id"]!=b.channel_id: error(422,"PUBLICATION_DENIED","承認・媒体を確認してください。")
    channel=row(conn,"channels",b.channel_id)
    if channel["kind"]=="web":
        if not b.export_id: error(422,"EXPORT_REQUIRED","出力台帳が必要です。")
        e=export_result(conn,row(conn,"exports",b.export_id))
        if e["kind"]!="site" or e["status"]!="ready" or not conn.execute(text("SELECT count(*) FROM export_revisions WHERE export_id=:e AND revision_id=:r"),{"e":b.export_id,"r":b.revision_id}).scalar_one():
            error(422,"EXPORT_REQUIRED","最新の適格な出力が必要です。")
        site=row(conn,"site_settings",1)
        if urlsplit(url).hostname!=urlsplit(site["public_url"]).hostname:
            error(422,"MEDIA_NOT_ALLOWED","登録済み公開ホストと一致しません。")
    elif not conn.execute(text("SELECT count(*) FROM sns_copies WHERE revision_id=:r"),{"r":b.revision_id}).scalar_one():
        error(422,"COPY_REQUIRED","コピー台帳が必要です。")
    old=conn.execute(text("SELECT * FROM publications WHERE channel_id=:c AND url=:u AND status IN ('published','withdrawal_pending')"),{"c":b.channel_id,"u":url}).mappings().first()
    if old:
        oldr=row(conn,"revisions",old["revision_id"])
        if old["status"]!="published" or oldr["draft_id"]!=r["draft_id"] or oldr["revision_no"]>=r["revision_no"]:
            error(409,"PUBLICATION_CONFLICT","現役掲載の確認が必要です。")
        conn.execute(text("UPDATE publications SET status='superseded',version=version+1 WHERE id=:id"),{"id":old["id"]})
        event(conn,old["id"],"superseded","新版の掲載を確認",True)
    pid=str(uuid4())
    values={"id":pid,"revision_id":r["id"],"export_id":b.export_id,"channel_id":b.channel_id,"url":url,
            "published_at":dt.astimezone(UTC).isoformat(),"checked_at":stamp(),"status":"published","notes":b.notes}
    insert(conn,"publications",values);event(conn,pid,"published",b.notes,True)
    conn.execute(text("INSERT INTO revision_delivery VALUES (:r,'published') ON CONFLICT(revision_id) DO UPDATE SET state='published'"),{"r":r["id"]})
    return row(conn,"publications",pid)


def event(conn,pid,action,reason,confirmed):
    insert(conn,"publication_events",{"id":str(uuid4()),"publication_id":pid,"action":action,"reason":reason,"confirmed":confirmed,"created_at":stamp()})


def withdraw_publication(conn,pid,b):
    p=row(conn,"publications",pid)
    if p["version"]!=b.expected_version or p["status"] not in ("published","withdrawal_pending"):
        error(409,"VERSION_CONFLICT","掲載台帳を再読み込みしてください。")
    if not b.reason.strip(): error(422,"REASON_REQUIRED","理由が必要です。")
    s="withdrawn" if b.external_removed_confirmed else "withdrawal_pending"
    conn.execute(text("UPDATE publications SET status=:s,version=version+1,withdrawn_at=:t WHERE id=:id"),
                 {"s":s,"t":stamp() if s=="withdrawn" else None,"id":pid})
    event(conn,pid,s,b.reason,b.external_removed_confirmed)
    if s=="withdrawn" and not conn.execute(text("SELECT count(*) FROM publications WHERE revision_id=:r AND status IN ('published','withdrawal_pending')"),{"r":p["revision_id"]}).scalar_one():
        conn.execute(text("UPDATE revision_delivery SET state='withdrawn' WHERE revision_id=:r"),{"r":p["revision_id"]})
        conn.execute(text("UPDATE revisions SET state='withdrawn' WHERE id=:r"),{"r":p["revision_id"]})
    return row(conn,"publications",pid)


def register(app: FastAPI,engine,audit,data_dir):
    root=data_dir/"exports"
    lock=threading.Lock()

    @app.get(P+"/site-settings")
    def get_site():
        with engine.connect() as conn: return row(conn,"site_settings",1)|{"distribution_enabled":False}

    @app.patch(P+"/site-settings")
    def set_site(b: SiteSettings,request: Request):
        try:
            for value in (b.contact_url,b.privacy_url,b.advertising_url,b.public_url):
                if value: public_url(value)
        except ValueError: error(422,"INVALID_URL","公開用HTTPS URLを確認してください。")
        with engine.begin() as conn:
            if not conn.execute(text("UPDATE site_settings SET site_name=:site_name,contact_url=:contact_url,privacy_url=:privacy_url,advertising_url=:advertising_url,public_url=:public_url,version=version+1 WHERE id=1 AND version=:expected_version"),b.model_dump()).rowcount:
                error(409,"VERSION_CONFLICT","設定を再読み込みしてください。")
            audit(conn,request,"site_settings","site_settings","1");return row(conn,"site_settings",1)

    @app.post(P+"/exports",status_code=202)
    def export(b: ExportInput,request: Request):
        if not lock.acquire(blocking=False): error(409,"EXPORT_BUSY","出力中です。")
        try:
            result=run_export(engine,root,b)
            with engine.begin() as conn: audit(conn,request,"export","exports",result["id"],result=result["status"])
            return result
        finally: lock.release()

    @app.get(P+"/exports")
    def exports():
        with engine.connect() as conn:
            return {"items":[export_result(conn,e) for e in all_rows(conn,"SELECT * FROM exports ORDER BY created_at DESC LIMIT 100")]}

    @app.get(P+"/exports/{eid}")
    def detail(eid: str):
        with engine.connect() as conn:
            e=export_result(conn,row(conn,"exports",eid))
            if e["status"]=="ready" and e["kind"]=="preview":
                try:
                    path=safe_path(root,e["relative_dir"]+"/manifest.json")
                    e["manifest"]=json.loads(path.read_text(encoding="utf-8"))
                except (ValueError,OSError): error(409,"EXPORT_CORRUPT","出力ファイルを確認してください。")
            return e

    @app.get(P+"/exports/{eid}/files/{relative:path}")
    def files(eid: str,relative: str):
        with engine.connect() as conn:
            e=export_result(conn,row(conn,"exports",eid))
            if e["status"]!="ready" or e["kind"]!="preview" or relative not in ("preview.html","style.css","manifest.json"):
                error(422,"OUTPUT_DENIED","非公開プレビューのみ閲覧可能です。")
            try:
                base=safe_path(root,e["relative_dir"])
                path=safe_path(base,relative)
                manifest=safe_path(base,"manifest.json").read_bytes()
                if hashlib.sha256(manifest).hexdigest()!=e["manifest_hash"]: raise ValueError("hash")
                if relative!="manifest.json" and hashlib.sha256(path.read_bytes()).hexdigest()!=json.loads(manifest)["files"][relative]:
                    raise ValueError("hash")
                return FileResponse(path)
            except (ValueError,OSError,KeyError): error(409,"EXPORT_CORRUPT","出力ファイルを確認してください。")

    @app.post(P+"/revisions/{rid}/sns-copy")
    def copy(rid: str,b: CopyInput,request: Request):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            result=sns_copy(conn,rid,b.hash)
            audit(conn,request,"sns_copy","revisions",rid);return result

    @app.get(P+"/publications")
    def publications():
        with engine.connect() as conn:
            items=all_rows(conn,"SELECT * FROM publications ORDER BY checked_at DESC LIMIT 100")
            for p in items:
                r,d,prod=draft_context(conn,p["revision_id"]);ok,_=approval(conn,r,d,prod)
                p["recovery_required"]=p["status"]=="withdrawal_pending" or (p["status"]=="published" and not ok)
                p["events"]=all_rows(conn,"SELECT * FROM publication_events WHERE publication_id=:p ORDER BY created_at",{"p":p["id"]})
            return {"items":items}

    @app.post(P+"/publications",status_code=201)
    def record(b: PublicationInput,request: Request):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            result=record_publication(conn,b)
            audit(conn,request,"publication","publications",result["id"]);return result

    @app.post(P+"/publications/{pid}/withdraw")
    def withdraw(pid: str,b: Withdraw,request: Request):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            result=withdraw_publication(conn,pid,b)
            audit(conn,request,"withdraw","publications",pid);return result
