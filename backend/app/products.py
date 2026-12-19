"""Phase 2, local-only catalog. No external URL is fetched."""
import csv
import hashlib
import io
import ipaddress
import json
import os
import unicodedata
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

P = "/api/v1"
MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000
HEADERS = ["provider_code","provider_product_id","title","category_slug","source_url","description","verified_at"]
HOSTS = {"amazon": {"www.amazon.co.jp", "amazon.co.jp"}, "rakuten": {"item.rakuten.co.jp", "www.rakuten.co.jp"},
         "demo": {"example.com"}}
SOURCE_HOSTS = {"example.com", "www.amazon.co.jp", "amazon.co.jp", "item.rakuten.co.jp", "www.rakuten.co.jp"}


def now():
    return datetime.now(UTC)

def stamp():
    return now().isoformat()

def norm(s: str):
    return unicodedata.normalize("NFKC", s).casefold().strip()

def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def error(status, code, message):
    raise HTTPException(status, {"code":code,"message":message})

def date(value: str | None):
    if value is None:
        return None
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("timezone required")
    return dt.astimezone(UTC).isoformat()

def safe_url(value: str | None, hosts: set[str]):
    if value is None:
        return None
    if len(value)>2048 or any(c.isspace() or unicodedata.category(c).startswith("C") for c in value) or "\\" in value:
        raise ValueError("invalid URL")
    u = urlsplit(value)
    if u.hostname is None or "." not in u.hostname or u.hostname.endswith((".localhost", ".local", ".internal")):
        raise ValueError("public host required")
    try:
        ipaddress.ip_address(u.hostname)
    except ValueError:
        pass
    else:
        raise ValueError("IP literal blocked")
    if (u.scheme != "https" or u.hostname not in hosts or u.username is not None or u.password is not None
            or u.port not in (None,443) or u.netloc.lower() not in {u.hostname, f"{u.hostname}:443"}):
        raise ValueError("host not allowed")
    return value

def source_hosts():
    # Explicit local allowlist entries, exact host only, never DNS lookup.
    return SOURCE_HOSTS | {h.strip().lower() for h in os.getenv("SOURCE_ALLOWED_HOSTS","").split(",") if h.strip()}

def text_field(value: str):
    value=unicodedata.normalize("NFC",value).strip()
    if not value or any(unicodedata.category(c).startswith("C") and c not in "\n\t" for c in value):
        raise ValueError("invalid text")
    return value

class Input(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)

class Product(Input):
    provider_id: str | None = None
    provider_product_id: str | None = Field(default=None,min_length=1,max_length=120)
    title: str = Field(min_length=1,max_length=200)
    category_id: str
    description: str = Field(default="",max_length=2000)
    status: Literal["active","inactive"]="active"
    source_url: str | None = None
    verified_at: str | None = None

    @field_validator("title","provider_product_id")
    @classmethod
    def clean(cls,value):
        return text_field(value) if value is not None else None

    @model_validator(mode="after")
    def pair(self):
        if (self.provider_id is None)!=(self.provider_product_id is None):
            raise ValueError("provider and product ID must be paired")
        self.verified_at=date(self.verified_at)
        if self.verified_at and self.verified_at>stamp():
            raise ValueError("future verification date")
        self.source_url=safe_url(self.source_url,source_hosts())
        return self

class ProductPatch(Product):
    expected_version: int = Field(ge=1)

class Evidence(Input):
    kind: Literal["manufacturer","official_page","owned","purchased","used","not_used","other"]
    source_ref: str = Field(min_length=1,max_length=500)
    fact: str = Field(min_length=1,max_length=2000)
    checked_at: str
    permission: Literal["allowed","unverified","denied"]
    public_reference: str | None = None
    valid_until: str | None = None
    revoked: bool=False

    @model_validator(mode="after")
    def check(self):
        self.fact=text_field(self.fact)
        self.source_ref=text_field(self.source_ref)
        self.checked_at=date(self.checked_at)  # type: ignore[assignment]
        self.valid_until=date(self.valid_until)
        self.public_reference=safe_url(self.public_reference,source_hosts())
        if self.checked_at>stamp() or (self.valid_until and self.valid_until<self.checked_at):
            raise ValueError("invalid date range")
        return self

class EvidencePatch(Evidence):
    expected_version: int=Field(ge=1)

class Link(Input):
    url: str=Field(max_length=2048)
    status: Literal["unverified","verified","revoked"]="unverified"
    checked_at: str | None=None
    valid_until: str | None=None

    @model_validator(mode="after")
    def check(self):
        self.checked_at=date(self.checked_at)
        self.valid_until=date(self.valid_until)
        if self.status=="verified" and (not self.checked_at or not self.valid_until or self.valid_until<=stamp()):
            raise ValueError("verification dates required")
        if self.checked_at and (self.checked_at>stamp() or (self.valid_until and self.valid_until<self.checked_at)):
            raise ValueError("invalid date range")
        return self

class LinkPatch(Link):
    expected_version: int=Field(ge=1)

class Score(Input):
    relevance: int=Field(ge=0,le=2)
    evidence: int=Field(ge=0,le=2)
    value: int=Field(ge=0,le=2)
    novelty: int=Field(ge=0,le=2)
    eligibility: int=Field(ge=0,le=2)
    rationale: dict[str,str]

    @model_validator(mode="after")
    def reasons(self):
        if set(self.rationale)!={"relevance","evidence","value","novelty","eligibility"} or any(
            not v.strip() or len(v)>500 for v in self.rationale.values()):
            raise ValueError("five reasons required")
        return self

class Commit(Input):
    digest: str=Field(pattern=r"^[0-9a-f]{64}$")
    accept_corrections: bool=False

def row(conn, table, item_id):
    result=conn.execute(text(f"SELECT * FROM {table} WHERE id=:id"),{"id":item_id}).mappings().first()
    if result is None:
        error(404,"NOT_FOUND","対象がありません。")
    return dict(result)

def refs(conn, p):
    row(conn,"categories",p.category_id)
    if p.provider_id:
        row(conn,"providers",p.provider_id)

def product_values(p):
    d=p.model_dump(exclude={"expected_version"})
    return d | {"normalized_title":norm(p.title),"updated_at":stamp()}

def insert_product(conn,p):
    refs(conn,p)
    values=product_values(p)|{"id":str(uuid4()),"created_at":stamp()}
    conn.execute(text("INSERT INTO products ("+",".join(values)+") VALUES ("+",".join(":"+k for k in values)+")"),values)
    return row(conn,"products",values["id"])

def update(conn,table,item_id,body,extra=None):
    values=body.model_dump(exclude={"expected_version"})|(extra or {})
    result=conn.execute(text(f"UPDATE {table} SET "+",".join(f"{k}=:{k}" for k in values)
        +",version=version+1 WHERE id=:id AND version=:expected"), values|{"id":item_id,"expected":body.expected_version})
    if not result.rowcount:
        error(409,"VERSION_CONFLICT","再読み込みしてください。")
    return row(conn,table,item_id)

def blocks(conn, product_id):
    p=row(conn,"products",product_id)
    c=row(conn,"categories",p["category_id"])
    reasons=[]
    if p["status"]!="active": reasons.append("INACTIVE")
    if c["prohibited"] or not c["enabled"]: reasons.append("FORBIDDEN_CATEGORY")
    ev=list(conn.execute(text("SELECT * FROM evidence WHERE product_id=:p"),{"p":product_id}).mappings())
    if not any(e["permission"]=="allowed" and not e["revoked"] and
               (e["valid_until"] is None or e["valid_until"]>stamp()) for e in ev):
        reasons.append("NO_VALID_EVIDENCE")
    if any(e["permission"]=="denied" or e["revoked"] or (e["valid_until"] and e["valid_until"]<=stamp()) for e in ev):
        reasons.append("EVIDENCE_REVIEW_REQUIRED")
    if any(e["permission"]=="unverified" for e in ev): reasons.append("RIGHTS_UNVERIFIED")
    return reasons

def list_records(conn,table,pid):
    return [dict(r) for r in conn.execute(text(f"SELECT * FROM {table} WHERE product_id=:p ORDER BY id"),
                                         {"p":pid}).mappings()]

def csv_safe(value: str):
    return "'" + value if value.lstrip(" \t\r\n").startswith(("=","+","-","@")) or value.startswith(("\t","\r")) else value

def csv_rows(conn,raw,encoding):
    try:
        decoded=raw.decode({"utf-8":"utf-8-sig","utf-8-sig":"utf-8-sig","cp932":"cp932"}[encoding])
        reader=csv.reader(io.StringIO(decoded,newline=""),strict=True)
        headers=next(reader,[])
        if len(headers)!=len(HEADERS) or set(headers)!=set(HEADERS):
            return [],[],[{"line":1,"field":"header","code":"INVALID_HEADER"}]
        valid=[]; positions=[]; errors=[]; seen=set()
        for index,items in enumerate(reader,2):
            if index>MAX_ROWS+1: error(413,"TOO_MANY_ROWS","5000行以内にしてください。")
            if len(items)!=len(headers):
                errors.append({"line":index,"field":"row","code":"COLUMN_COUNT"});continue
            d=dict(zip(headers,items,strict=True))
            try:
                cat=conn.execute(text("SELECT id FROM categories WHERE slug=:s"),{"s":d["category_slug"]}).scalar()
                provider=conn.execute(text("SELECT id FROM providers WHERE code=:s"),{"s":d["provider_code"]}).scalar() if d["provider_code"] else None
                if not cat or (d["provider_code"] and not provider):
                    raise ValueError("unknown registry")
                if d["provider_product_id"] and d["provider_product_id"][0] in "=+ -@\t\r":
                    raise ValueError("invalid provider ID")
                p=Product(provider_id=provider,provider_product_id=d["provider_product_id"] or None,title=d["title"],
                    category_id=cat,source_url=d["source_url"] or None,description=d["description"],
                    verified_at=d["verified_at"] or None)
                key=(p.provider_id,p.provider_product_id) if p.provider_id else ("editorial",digest(p.model_dump()))
                if key in seen:
                    errors.append({"line":index,"field":"provider_product_id","code":"DUPLICATE_ROW"});continue
                seen.add(key);valid.append(p.model_dump());positions.append(index)
            except ValidationError as exc:
                errors.extend({"line":index,"field":".".join(str(a) for a in e["loc"]) or "row","code":"INVALID_VALUE"} for e in exc.errors())
            except ValueError:
                errors.append({"line":index,"field":"row","code":"INVALID_VALUE"})
        return valid,positions,errors
    except (UnicodeError,KeyError,csv.Error):
        return [],[],[{"line":1,"field":"file","code":"DECODE_OR_CSV_ERROR"}]

def collision(conn,p):
    return p.provider_id and conn.execute(text("SELECT id FROM products WHERE provider_id=:p AND provider_product_id=:i"),
                            {"p":p.provider_id,"i":p.provider_product_id}).scalar()

def register(app: FastAPI,engine,audit):
    @app.get(P+"/products")
    def products(q: str="",status: Literal["active","inactive","all"]="active",category: str="",page: int=1,page_size: int=20):
        if page<1 or not 1<=page_size<=100 or len(q)>100: error(422,"BAD_PAGE","検索条件を確認してください。")
        clauses=["1=1"]; args: dict[str, Any]={"n":page_size,"o":(page-1)*page_size}
        if status!="all": clauses.append("status=:status");args["status"]=status
        if category: clauses.append("category_id=:cat");args["cat"]=category
        if q: clauses.append("instr(normalized_title,:q)>0");args["q"]=norm(q)
        where=" AND ".join(clauses)
        with engine.connect() as conn:
            count=conn.execute(text("SELECT count(*) FROM products WHERE "+where),args).scalar_one()
            items=[dict(x) for x in conn.execute(text("SELECT * FROM products WHERE "+where+" ORDER BY created_at DESC,id DESC LIMIT :n OFFSET :o"),args).mappings()]
            for item in items:
                item["blocked_reasons"]=blocks(conn,item["id"])
                item["score"]=conn.execute(text("SELECT total FROM candidate_scores WHERE product_id=:p ORDER BY evaluated_at DESC,id DESC LIMIT 1"),{"p":item["id"]}).scalar()
            return {"items":items,"total":count,"page":page,"page_size":page_size}

    @app.post(P+"/products",status_code=201)
    def add(p: Product,request: Request):
        try:
            with engine.begin() as conn:
                r=insert_product(conn,p);audit(conn,request,"create","products",r["id"]);return r
        except IntegrityError: error(409,"DUPLICATE","商品が登録済みです。")

    @app.get(P+"/products/{pid}")
    def detail(pid: str):
        with engine.connect() as conn:
            p=row(conn,"products",pid)
            return p|{"blocked_reasons":blocks(conn,pid),"evidence":list_records(conn,"evidence",pid),
                "links":list_records(conn,"affiliate_links",pid),"scores":list_records(conn,"candidate_scores",pid)}

    @app.patch(P+"/products/{pid}")
    def edit(pid: str,p: ProductPatch,request: Request):
        try:
            with engine.begin() as conn:
                old=row(conn,"products",pid);refs(conn,p)
                # Identity changes would invalidate evidence/link association: immutable after registration.
                if (p.provider_id,p.provider_product_id)!=(old["provider_id"],old["provider_product_id"]):
                    error(422,"IDENTITY_IMMUTABLE","商品識別子は変更できません。")
                r=update(conn,"products",pid,p,{"normalized_title":norm(p.title),"updated_at":stamp()})
                audit(conn,request,"update","products",pid);return r
        except IntegrityError: error(409,"DUPLICATE","商品が登録済みです。")

    @app.get(P+"/products/{pid}/evidence")
    def evidence(pid: str):
        with engine.connect() as conn:
            row(conn,"products",pid);return {"items":list_records(conn,"evidence",pid)}

    @app.post(P+"/products/{pid}/evidence",status_code=201)
    def add_evidence(pid: str,body: Evidence,request: Request):
        with engine.begin() as conn:
            row(conn,"products",pid)
            values=body.model_dump()|{"id":str(uuid4()),"product_id":pid}
            conn.execute(text("INSERT INTO evidence ("+",".join(values)+") VALUES ("+",".join(":"+k for k in values)+")"),values)
            audit(conn,request,"create","evidence",values["id"]);return row(conn,"evidence",values["id"])

    @app.patch(P+"/evidence/{eid}")
    def edit_evidence(eid: str,body: EvidencePatch,request: Request):
        with engine.begin() as conn:
            row(conn,"evidence",eid);r=update(conn,"evidence",eid,body)
            audit(conn,request,"update","evidence",eid);return r

    @app.get(P+"/products/{pid}/links")
    def links(pid: str):
        with engine.connect() as conn:
            row(conn,"products",pid);return {"items":list_records(conn,"affiliate_links",pid)}

    def check_link(conn,pid,body):
        p=row(conn,"products",pid)
        if p["provider_id"] is None: error(422,"NO_PROVIDER","ASPのない商品です。")
        provider=row(conn,"providers",p["provider_id"])
        try: safe_url(body.url,HOSTS.get(provider["code"],set()))
        except ValueError: error(422,"INVALID_LINK","許可済みHTTPSホストのみ利用できます。")
        return p["provider_id"]

    @app.post(P+"/products/{pid}/links",status_code=201)
    def add_link(pid: str,body: Link,request: Request):
        with engine.begin() as conn:
            provider=check_link(conn,pid,body);values=body.model_dump()|{"id":str(uuid4()),"product_id":pid,"provider_id":provider}
            conn.execute(text("INSERT INTO affiliate_links ("+",".join(values)+") VALUES ("+",".join(":"+k for k in values)+")"),values)
            audit(conn,request,"create","affiliate_links",values["id"]);return row(conn,"affiliate_links",values["id"])

    @app.patch(P+"/links/{lid}")
    def edit_link(lid: str,body: LinkPatch,request: Request):
        with engine.begin() as conn:
            old=row(conn,"affiliate_links",lid);check_link(conn,old["product_id"],body)
            r=update(conn,"affiliate_links",lid,body);audit(conn,request,"update","affiliate_links",lid);return r

    @app.post(P+"/products/{pid}/evaluate",status_code=201)
    def evaluate(pid: str,body: Score,request: Request):
        with engine.begin() as conn:
            reasons=blocks(conn,pid)
            values=body.model_dump();total=sum(values[k] for k in ("relevance","evidence","value","novelty","eligibility"))
            values.update(id=str(uuid4()),product_id=pid,total=total,rationale=json.dumps(body.rationale,ensure_ascii=False),
                          blocked_reasons=json.dumps(reasons),evaluated_at=stamp())
            conn.execute(text("INSERT INTO candidate_scores ("+",".join(values)+") VALUES ("+",".join(":"+k for k in values)+")"),values)
            audit(conn,request,"evaluate","products",pid);return values|{"blocked_reasons":reasons,"rationale":body.rationale}

    @app.post(P+"/imports/preview",status_code=201)
    def preview(request: Request,file: Annotated[UploadFile, File()],kind: Annotated[str, Form()],encoding: Annotated[str, Form()]="utf-8"):
        if kind not in ("products","metrics") or encoding not in ("utf-8","utf-8-sig","cp932"):
            error(422,"UNSUPPORTED_IMPORT","取込形式を確認してください。")
        raw=file.file.read(MAX_BYTES+1);file.file.close()
        if len(raw)>MAX_BYTES: error(413,"FILE_TOO_LARGE","5MiB以内にしてください。")
        if kind=="metrics":
            from .analytics import metric_preview
            return metric_preview(engine,raw,encoding,audit,request)
        with engine.begin() as conn:
            rows,positions,errors=csv_rows(conn,raw,encoding)
            normalized=digest(sorted(digest(r) for r in rows))
            prev=conn.execute(text("SELECT * FROM import_batches WHERE kind='products' AND normalized_digest=:d AND status='committed'"),{"d":normalized}).mappings().first()
            if prev and not errors:
                return {"id":prev["id"],"digest":prev["digest"],"status":"committed","rows":[],"errors":[],"total":prev["imported_count"]}
            for index,data in zip(positions,rows,strict=True):
                if collision(conn,Product.model_validate(data)):
                    errors.append({"line":index,"field":"provider_product_id","code":"DUPLICATE_EXISTING"})
            if not rows and not errors: errors.append({"line":1,"field":"file","code":"EMPTY"})
            bid=str(uuid4());d=hashlib.sha256(raw).hexdigest()
            conn.execute(text("UPDATE import_batches SET status='expired',valid_rows='[]',errors='[]' WHERE status='preview' AND expires_at<=:t"),{"t":stamp()})
            conn.execute(text("INSERT INTO import_batches (id,kind,digest,normalized_digest,status,valid_rows,errors,created_at,expires_at) VALUES (:id,'products',:d,:n,'preview',:r,:e,:t,:x)"),
                {"id":bid,"d":d,"n":normalized,"r":json.dumps(rows,ensure_ascii=False),"e":json.dumps(errors),"t":stamp(),"x":(now()+timedelta(hours=24)).isoformat()})
            audit(conn,request,"preview","import_batches",bid)
            return {"id":bid,"digest":d,"status":"preview","rows":rows[:100],"errors":errors,"total":len(rows),"page":1,"page_size":100}

    @app.get(P+"/imports/{bid}")
    def preview_page(bid: str,page: int=1,page_size: int=100):
        if page<1 or not 1<=page_size<=100: error(422,"BAD_PAGE","ページ指定が不正です。")
        with engine.connect() as conn:
            b=row(conn,"import_batches",bid);rows=json.loads(b["valid_rows"])
            return {"id":bid,"digest":b["digest"],"status":b["status"],"rows":rows[(page-1)*page_size:page*page_size],
                    "errors":json.loads(b["errors"]),"total":len(rows),"page":page,"page_size":page_size}

    @app.post(P+"/imports/{bid}/commit")
    def commit(bid: str,body: Commit,request: Request):
        try:
            with engine.begin() as conn:
                conn.exec_driver_sql("BEGIN IMMEDIATE")
                b=row(conn,"import_batches",bid)
                if b["digest"]!=body.digest: error(409,"DIGEST_MISMATCH","再プレビューしてください。")
                if b["status"]=="committed": return {"id":bid,"imported_count":b["imported_count"],"status":"committed"}
                if b["status"]=="expired" or b["expires_at"]<=stamp(): error(409,"EXPIRED","プレビュー期限切れです。")
                if json.loads(b["errors"]): error(422,"INVALID_ROWS","エラーを修正してください。")
                if b["kind"]=="metrics":
                    from .analytics import metric_commit
                    count=metric_commit(conn,b,body.accept_corrections)
                    conn.execute(text("UPDATE import_batches SET status='committed',imported_count=:n WHERE id=:id"),{"n":count,"id":bid})
                    audit(conn,request,"commit","import_batches",bid)
                    return {"id":bid,"imported_count":count,"status":"committed"}

                old=conn.execute(text("SELECT imported_count FROM import_batches WHERE kind='products' AND normalized_digest=:d AND status='committed'"),{"d":b["normalized_digest"]}).scalar()
                if old is None:
                    rows=json.loads(b["valid_rows"])
                    for data in rows: insert_product(conn,Product.model_validate(data))
                    count=len(rows)
                else: count=old
                conn.execute(text("UPDATE import_batches SET status='committed',imported_count=:c,valid_rows='[]' WHERE id=:id"),{"c":count,"id":bid})
                audit(conn,request,"commit","import_batches",bid)
                return {"id":bid,"imported_count":count,"status":"committed"}
        except IntegrityError: error(409,"IMPORT_CONFLICT","商品が重複しました。再プレビューしてください。")
