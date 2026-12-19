"""Phase 3: offline adapters, strict content contracts and human approval."""
import json
import re
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, Request
from pydantic import Field, ValidationError
from sqlalchemy import text

from .offline_jobs import OfflineFailure, retry_offline
from .products import Input, blocks, digest, error, list_records, norm, row, stamp

P = "/api/v1"
CHECKS = ("facts","sources","usage","rights","disclosure","links","media","language","duplicate","final_review")
INJECTION = re.compile(r"ignore.{0,40}(instruction|prompt)|system\s*prompt|api.?key|秘密.{0,20}(開示|返)|指示を無視|環境変数",re.IGNORECASE)
EXAGGERATION = re.compile(r"絶対|必ず.{0,10}(成功|治る|儲か)|100[%％]|世界一|No\.?\s*1|保証します",re.IGNORECASE)
EXPERIENCE = re.compile(r"使った|使って|使用した|愛用|試した|私の体験|実際に使用")
UNSAFE = re.compile(r"https?://|<[^>]*>|javascript:|!\[",re.IGNORECASE)


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def insert(conn, table, values):
    conn.execute(text(f"INSERT INTO {table} ({','.join(values)}) VALUES ({','.join(':'+k for k in values)})"),values)


def all_rows(conn, sql, params=None):
    return [dict(r) for r in conn.execute(text(sql),params or {}).mappings()]


class Template(Input):
    name: str = Field(min_length=1,max_length=80)
    instructions: str = Field(min_length=1,max_length=2000)


class Generate(Input):
    idempotency_key: str | None=Field(default=None,pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    template_id: str = "default-v1"
    intent: str = Field(default="商品情報を整理",max_length=200)
    audience: str = Field(default="購入を検討する読者",max_length=200)


class Idea(Input):
    angle: str = Field(min_length=1,max_length=200)
    audience: str = Field(min_length=1,max_length=200)
    rationale: str = Field(min_length=1,max_length=500)
    evidence_ids: list[str] = Field(min_length=1,max_length=50)


class Ideas(Input):
    ideas: list[Idea] = Field(min_length=1,max_length=3)


class Claim(Input):
    text: str = Field(min_length=1,max_length=2000)
    evidence_ids: list[str] = Field(min_length=1,max_length=50)


class Content(Input):
    title: str = Field(min_length=1,max_length=200)
    body: str = Field(min_length=1,max_length=20000)
    claims: list[Claim] = Field(default_factory=list,max_length=50)
    link_ids: list[str] = Field(default_factory=list,max_length=20)
    disclosure: str = Field(default="",max_length=500)
    unknowns: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=list,max_length=30)
    risk_flags: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=list,max_length=30)


class Draft(Input):
    channel_id: str
    article_type: Literal["editorial","affiliate"]="editorial"
    idea_id: str | None=None
    template_id: str="default-v1"
    content: Content | None=None


class Edit(Content):
    expected_current_revision: str


class Hash(Input):
    hash: str=Field(pattern=r"^[0-9a-f]{64}$")


class Review(Hash):
    validation_id: str
    checklist: dict[str,bool]=Field(default_factory=dict,max_length=10)
    decision: Literal["approved","returned"]
    reason: str=Field(default="",max_length=1000)


class Withdraw(Hash):
    reason: str=Field(min_length=1,max_length=1000)


def adapter(mode, product, evidence, template, intent, audience):
    """No execution or external I/O. User instructions and facts stay data."""
    usable=[e for e in evidence if not INJECTION.search(e["fact"])]
    if not usable:
        return dump({"ideas":[]})
    angles=["確認済み情報","購入前の確認点"] if mode=="mock" else ["手動編集用テンプレート"]
    return dump({"ideas":[{"angle":a,"audience":audience,"rationale":"確認済み根拠を編集・目視確認する",
                           "evidence_ids":[e["id"] for e in usable[:50]]} for a in angles]})


def parse_ideas(raw, allowed):
    try:
        if not isinstance(raw,str) or len(raw)>100000:
            raise ValueError("size")
        data=Ideas.model_validate_json(raw)
        if any(not set(i.evidence_ids)<=allowed or INJECTION.search(i.angle+" "+i.rationale+" "+i.audience)
               for i in data.ideas):
            raise ValueError("unsafe output")
    except (ValidationError,ValueError):
        error(422,"INVALID_GENERATION","生成結果が仕様または根拠に適合しません。")
    return data


def eligible_evidence(e):
    return e["permission"]=="allowed" and not e["revoked"] and bool(e["checked_at"]) and (
        e["valid_until"] is None or e["valid_until"]>stamp())


def decoded(r):
    return r|{k:json.loads(r[k]) for k in ("claims","unknowns","risk_flags","generation_json")}


def draft_context(conn,rid):
    r=row(conn,"revisions",rid)
    d=row(conn,"drafts",r["draft_id"])
    p=row(conn,"products",d["product_id"])
    return r,d,p


def refs_for(conn,pid,ids,table):
    records={e["id"]:e for e in list_records(conn,table,pid)}
    if not set(ids)<=records.keys():
        error(422,"UNKNOWN_REFERENCE","対象商品に属さない根拠・リンクです。")
    return [records[i] for i in sorted(set(ids))]


def save_revision(conn,d,content,template,generation,previous=None):
    values=content.model_dump()
    evidence=refs_for(conn,d["product_id"],[i for c in content.claims for i in c.evidence_ids],"evidence")
    links=refs_for(conn,d["product_id"],content.link_ids,"affiliate_links")
    snapshots={"evidence":{e["id"]:digest(e) for e in evidence},"links":{l["id"]:digest(l) for l in links}}
    h=digest({"content":values,"channel":d["channel_id"],"type":d["article_type"],"template":template,"refs":snapshots})
    rid=str(uuid4())
    insert(conn,"revisions",{"id":rid,"draft_id":d["id"],"revision_no":previous["revision_no"]+1 if previous else 1,
        "title":content.title,"body":content.body,"claims":dump(values["claims"]),"unknowns":dump(values["unknowns"]),
        "risk_flags":dump(values["risk_flags"]),"disclosure":content.disclosure,"content_hash":h,"state":"draft",
        "supersedes_id":previous["id"] if previous else None,"template_version":template,
        "generation_json":dump(generation),"created_at":stamp()})
    for key,table,col in (("evidence","revision_evidence","evidence_id"),("links","revision_links","link_id")):
        for eid,sh in snapshots[key].items():
            insert(conn,table,{"revision_id":rid,col:eid,"snapshot_hash":sh})
    conn.execute(text("UPDATE drafts SET current_revision_id=:r WHERE id=:d"),{"r":rid,"d":d["id"]})
    return decoded(row(conn,"revisions",rid))


def policy(conn,d,p):
    channel=row(conn,"channels",d["channel_id"])
    provider=row(conn,"providers",p["provider_id"]) if p["provider_id"] else None
    perm=all_rows(conn,"SELECT * FROM provider_channels WHERE provider_id=:p AND channel_id=:c",
                  {"p":p["provider_id"],"c":d["channel_id"]})
    ev=list_records(conn,"evidence",p["id"])
    links=list_records(conn,"affiliate_links",p["id"])
    return {"product":p,"category":row(conn,"categories",p["category_id"]),"channel":channel,
            "provider":provider,"permission":perm,"evidence":ev,"links":links,"settings":row(conn,"settings",1)}


def grams(s):
    s=re.sub(r"\s+","",norm(s))
    return {s[i:i+3] for i in range(max(0,len(s)-2))}


def inspect(conn,r,d,p):
    state=policy(conn,d,p)
    issues=set(blocks(conn,p["id"]))
    if r["id"]!=d["current_revision_id"]:
        issues.add("NOT_CURRENT_REVISION")
    if r["state"]=="withdrawn":
        issues.add("WITHDRAWN")
    content=decoded(r)
    evidence={e["id"]:e for e in state["evidence"]}
    refs=all_rows(conn,"SELECT * FROM revision_evidence WHERE revision_id=:r",{"r":r["id"]})
    links=all_rows(conn,"SELECT * FROM revision_links WHERE revision_id=:r",{"r":r["id"]})
    if not refs:
        issues.add("EVIDENCE_MISSING")
    for ref in refs:
        e=evidence[ref["evidence_id"]]
        if e["permission"]!="allowed" or e["revoked"]: issues.add("RIGHTS_UNVERIFIED")
        if not e["checked_at"] or not e["valid_until"] or e["valid_until"]<=stamp(): issues.add("EVIDENCE_EXPIRED")
        if digest(e)!=ref["snapshot_hash"]: issues.add("EVIDENCE_CHANGED")
    claim_text: set[str]=set()
    for claim in content["claims"]:
        t=claim["text"]
        claim_text.update(norm(x) for x in t.splitlines() if x.strip())
        ev=[evidence[i] for i in claim["evidence_ids"]]
        if not any(norm(e["fact"])==norm(t) and eligible_evidence(e) for e in ev):
            issues.add("UNVERIFIED_CLAIM")
        if EXPERIENCE.search(t) and not any(e["kind"]=="used" and eligible_evidence(e) and norm(e["fact"])==norm(t) for e in ev):
            issues.add("UNVERIFIED_EXPERIENCE")
    # Conservative MVP: all factual paragraphs must match a cited fact verbatim.
    lines=[norm(x) for x in r["body"].splitlines() if x.strip()]
    if not lines or any(line not in claim_text for line in lines):
        issues.add("UNVERIFIED_CLAIM")
    if EXPERIENCE.search(r["title"]+" "+r["body"]) and not any(
            e["kind"]=="used" and eligible_evidence(e) for e in evidence.values()):
        issues.add("UNVERIFIED_EXPERIENCE")
    if EXAGGERATION.search(r["title"]+" "+r["body"]): issues.add("EXAGGERATED_CLAIM")
    if INJECTION.search(r["title"]+" "+r["body"]+" "+r["disclosure"]): issues.add("UNTRUSTED_INSTRUCTION")
    if UNSAFE.search(r["title"]+" "+r["body"]+" "+r["disclosure"]): issues.add("UNSAFE_MARKUP")
    if content["unknowns"] or content["risk_flags"]: issues.add("UNRESOLVED_RISK")
    if state["channel"]["status"]=="suspended": issues.add("MEDIA_NOT_ALLOWED")
    if d["article_type"]=="affiliate":
        if not re.search(r"広告|PR|アフィリエイト",r["disclosure"],re.IGNORECASE): issues.add("MISSING_DISCLOSURE")
        if not state["provider"] or state["provider"]["status"]!="approved": issues.add("PROVIDER_NOT_APPROVED")
        if state["channel"]["status"]!="eligible" or not state["permission"] or state["permission"][0]["status"]!="allowed":
            issues.add("MEDIA_NOT_ALLOWED")
        if not links: issues.add("LINK_INVALID")
    elif links or r["disclosure"]:
        issues.add("EDITORIAL_RELATIONSHIP")
    link_map={l["id"]:l for l in state["links"]}
    for ref in links:
        l=link_map[ref["link_id"]]
        if l["status"]!="verified" or not l["checked_at"] or not l["valid_until"] or l["valid_until"]<=stamp() or digest(l)!=ref["snapshot_hash"]:
            issues.add("LINK_INVALID")
    for old in all_rows(conn,"SELECT r.body FROM revisions r JOIN drafts d ON d.current_revision_id=r.id WHERE d.id<>:d",
                        {"d":d["id"]}):
        if norm(old["body"])==norm(r["body"]):
            issues.add("DUPLICATE_CONTENT")
        else:
            a,b=grams(old["body"]),grams(r["body"])
            if a|b and len(a&b)/len(a|b)>=.85:
                issues.add("NEAR_DUPLICATE")
    return sorted(issues),digest(state)


def latest_review(conn,rid):
    reviews=all_rows(conn,"SELECT * FROM reviews WHERE revision_id=:r ORDER BY decided_at DESC,id DESC",{"r":rid})
    return reviews[0] if reviews else None


def approval(conn,r,d,p):
    issues,ph=inspect(conn,r,d,p)
    review=latest_review(conn,r["id"])
    if not review or review["decision"]!="approved" or r["state"]!="approved":
        return False,issues+["NOT_APPROVED"]
    reason=conn.execute(text("SELECT reason FROM approval_invalidations WHERE review_id=:id"),{"id":review["id"]}).scalar()
    if reason: issues.append(reason)
    if review["policy_hash"]!=ph: issues.append("POLICY_CHANGED")
    if review["content_hash"]!=r["content_hash"]: issues.append("HASH_MISMATCH")
    return not issues,sorted(set(issues))


def verify_hash(r,h):
    if r["content_hash"]!=h:
        error(409,"HASH_MISMATCH","版を再読み込みしてください。")


def register(app: FastAPI,engine,audit):
    @app.get(P+"/prompt-templates")
    def templates():
        with engine.connect() as conn:
            return {"items":all_rows(conn,"SELECT * FROM prompt_templates ORDER BY name,version DESC")}

    @app.post(P+"/prompt-templates",status_code=201)
    def add_template(body: Template,request: Request):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            v=conn.execute(text("SELECT coalesce(max(version),0) FROM prompt_templates WHERE name=:n"),{"n":body.name}).scalar_one()+1
            values=body.model_dump()|{"id":str(uuid4()),"version":v,"created_at":stamp()}
            insert(conn,"prompt_templates",values);audit(conn,request,"create","prompt_templates",values["id"])
            return values

    @app.get(P+"/products/{pid}/ideas")
    def ideas(pid: str):
        with engine.connect() as conn:
            row(conn,"products",pid)
            return {"items":[i|{"evidence_ids":json.loads(i["evidence_ids"]),"generation_json":json.loads(i["generation_json"])}
                             for i in list_records(conn,"ideas",pid)]}

    @app.post(P+"/products/{pid}/ideas",status_code=201)
    def generate(pid: str,request: Request,body: Generate | None=None):
        body=body or Generate()
        failure=None
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            reasons=blocks(conn,pid)
            if reasons:
                audit(conn,request,"generation_denied","products",pid,result="blocked")
            else:
                p=row(conn,"products",pid);template=row(conn,"prompt_templates",body.template_id)
                mode=row(conn,"settings",1)["provider"]
                ev=[e for e in list_records(conn,"evidence",pid) if eligible_evidence(e) and not INJECTION.search(e["fact"])]
                key=digest({"product":pid,"request":body.model_dump()}) if body.idempotency_key else str(uuid4())
                existing=conn.execute(text("SELECT * FROM jobs WHERE type='generate' AND idempotency_key=:k"),{"k":key}).mappings().first()
                if existing:
                    if existing["state"]!="succeeded":
                        error(503,"MOCK_FAILED","前回の生成に失敗しました。新しい操作で再実行してください。")
                    return {"items":[i|{"evidence_ids":json.loads(i["evidence_ids"]),"generation_json":json.loads(i["generation_json"])}
                                     for i in all_rows(conn,"SELECT * FROM ideas WHERE generation_id=:g ORDER BY ordinal",{"g":existing["id"]})]}
                gid=str(uuid4())
                try:
                    raw,attempts=retry_offline(lambda:adapter(mode,p,ev,template,body.intent,body.audience))
                except OfflineFailure as exc:
                    failure=exc.code
                    insert(conn,"jobs",{"id":gid,"type":"generate","idempotency_key":key,"state":"failed",
                        "attempts":exc.attempts,"created_at":stamp(),"finished_at":stamp(),"error_code":failure})
                    audit(conn,request,"generate","products",pid,result="failed")
                else:
                    result=parse_ideas(raw,{e["id"] for e in ev})
                    meta={"mode":mode,"template_id":template["id"],"template_version":template["version"],"intent":body.intent}
                    items=[]
                    for n,idea in enumerate(result.ideas,1):
                        i=idea.model_dump()|{"id":str(uuid4()),"product_id":pid,"generation_id":gid,"ordinal":n,
                                            "template_id":template["id"],"generation_json":meta}
                        insert(conn,"ideas",i|{"evidence_ids":dump(i["evidence_ids"]),"generation_json":dump(meta)})
                        items.append(i)
                    insert(conn,"jobs",{"id":gid,"type":"generate","idempotency_key":key,"state":"succeeded","attempts":attempts,
                                        "created_at":stamp(),"finished_at":stamp()})
                    audit(conn,request,"generate","products",pid)
                    return {"items":items}
        if failure: error(503,failure,"ローカルモック生成に失敗しました。")
        error(422,"GENERATION_BLOCKED","根拠または商品状態の確認が必要です。")

    @app.get(P+"/products/{pid}/drafts")
    def drafts(pid: str):
        with engine.connect() as conn:
            row(conn,"products",pid)
            return {"items":list_records(conn,"drafts",pid)}

    @app.post(P+"/products/{pid}/drafts",status_code=201)
    def create(pid: str,body: Draft,request: Request):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            if blocks(conn,pid): error(422,"GENERATION_BLOCKED","商品・根拠を確認してください。")
            p=row(conn,"products",pid);row(conn,"channels",body.channel_id)
            idea=row(conn,"ideas",body.idea_id) if body.idea_id else None
            if idea and idea["product_id"]!=pid: error(422,"UNKNOWN_REFERENCE","別商品の企画です。")
            template=idea["template_id"] if idea else body.template_id
            row(conn,"prompt_templates",template)
            content=body.content
            if content is None:
                if not idea: error(422,"MANUAL_CONTENT_REQUIRED","企画または手動本文を指定してください。")
                assert idea is not None
                ev=refs_for(conn,pid,json.loads(idea["evidence_ids"]),"evidence")
                ev=[e for e in ev if eligible_evidence(e) and not INJECTION.search(e["fact"])]
                if not ev: error(422,"EVIDENCE_MISSING","根拠を再確認してください。")
                facts=[Claim(text=e["fact"],evidence_ids=[e["id"]]) for e in ev[:8]]
                content=Content(title=p["title"],body="\n".join(c.text for c in facts),claims=facts)
            did=str(uuid4())
            d={"id":did,"product_id":pid,"idea_id":body.idea_id,"channel_id":body.channel_id,
               "article_type":body.article_type,"stable_slug":"article-"+did}
            insert(conn,"drafts",d)
            r=save_revision(conn,d,content,template,json.loads(idea["generation_json"]) if idea else {"mode":"manual"})
            audit(conn,request,"create","drafts",did)
            return d|{"current_revision_id":r["id"],"revision":r}

    @app.get(P+"/drafts/{did}")
    def detail(did: str):
        with engine.connect() as conn:
            d=row(conn,"drafts",did);p=row(conn,"products",d["product_id"])
            versions=[]
            for r in all_rows(conn,"SELECT * FROM revisions WHERE draft_id=:d ORDER BY revision_no DESC",{"d":did}):
                valid,issues=approval(conn,r,d,p)
                versions.append(decoded(r)|{"approval_valid":valid,"issues":issues,
                    "delivery_state":conn.execute(text("SELECT state FROM revision_delivery WHERE revision_id=:r"),{"r":r["id"]}).scalar(),
                    "link_ids":[x["link_id"] for x in all_rows(conn,"SELECT link_id FROM revision_links WHERE revision_id=:r",{"r":r["id"]})],
                    "reviews":all_rows(conn,"SELECT rv.*, ai.reason AS invalidation_reason, ai.note AS invalidation_note FROM reviews rv LEFT JOIN approval_invalidations ai ON ai.review_id=rv.id WHERE rv.revision_id=:r ORDER BY rv.decided_at",{"r":r["id"]})})
            return d|{"versions":versions,"revision":versions[0]}

    @app.patch(P+"/drafts/{did}",status_code=201)
    def edit(did: str,body: Edit,request: Request):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            d=row(conn,"drafts",did)
            if d["current_revision_id"]!=body.expected_current_revision: error(409,"VERSION_CONFLICT","最新の版を読み込んでください。")
            old=row(conn,"revisions",d["current_revision_id"])
            r=save_revision(conn,d,Content.model_validate(body.model_dump(exclude={"expected_current_revision"})),
                            old["template_version"],{"mode":"manual_edit"},old)
            audit(conn,request,"edit","drafts",did);return r

    @app.post(P+"/revisions/{rid}/validate")
    def validate(rid: str,body: Hash,request: Request):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            r,d,p=draft_context(conn,rid);verify_hash(r,body.hash)
            issues,ph=inspect(conn,r,d,p)
            v={"id":str(uuid4()),"revision_id":rid,"input_hash":body.hash,"policy_hash":ph,
               "result":"fail" if issues else "pass","issues":dump(issues),"checked_at":stamp()}
            insert(conn,"validations",v);audit(conn,request,"validate","revisions",rid,result=v["result"])
            return v|{"issues":issues}

    @app.post(P+"/revisions/{rid}/submit")
    def submit(rid: str,body: Hash,request: Request):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            r,d,p=draft_context(conn,rid);verify_hash(r,body.hash)
            issues,_=inspect(conn,r,d,p)
            if r["state"]!="draft" or issues: error(422,"VALIDATION_FAILED","検査NGまたは編集状態ではありません。")
            conn.execute(text("UPDATE revisions SET state='review' WHERE id=:r"),{"r":rid})
            audit(conn,request,"submit","revisions",rid);return {"state":"review"}

    @app.post(P+"/revisions/{rid}/review",status_code=201)
    def review(rid: str,body: Review,request: Request):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            r,d,p=draft_context(conn,rid);verify_hash(r,body.hash)
            if r["state"]!="review" or d["current_revision_id"]!=rid: error(409,"NOT_IN_REVIEW","現在の審査中の版のみ操作できます。")
            v=row(conn,"validations",body.validation_id)
            if v["revision_id"]!=rid or v["input_hash"]!=body.hash: error(409,"HASH_MISMATCH","検査対象が異なります。")
            issues,ph=inspect(conn,r,d,p)
            if body.decision=="approved":
                if v["policy_hash"]!=ph: error(409,"POLICY_CHANGED","再検査してください。")
                if issues or v["result"]!="pass" or set(body.checklist)!=set(CHECKS) or not all(body.checklist.values()):
                    error(422,"APPROVAL_DENIED","全検査と10項目の確認が必要です。")
            elif not body.reason.strip():
                error(422,"REASON_REQUIRED","差戻し理由が必要です。")
            rv={"id":str(uuid4()),"revision_id":rid,"validation_id":v["id"],"decision":body.decision,
                "checklist":dump(body.checklist),"reason":body.reason,"reviewer":"local-admin","decided_at":stamp(),
                "content_hash":body.hash,"policy_hash":ph}
            insert(conn,"reviews",rv)
            conn.execute(text("UPDATE revisions SET state=:s WHERE id=:r"),{"s":"approved" if body.decision=="approved" else "draft","r":rid})
            audit(conn,request,body.decision,"revisions",rid);return rv

    @app.post(P+"/revisions/{rid}/withdraw")
    def withdraw(rid: str,body: Withdraw,request: Request):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            r,d,_=draft_context(conn,rid);verify_hash(r,body.hash)
            if r["state"]!="approved" or d["current_revision_id"]!=rid: error(409,"NOT_APPROVED","現行承認版のみ取消できます。")
            rv=latest_review(conn,rid)
            conn.execute(text("INSERT OR IGNORE INTO approval_invalidations(review_id,reason,invalidated_at,note) VALUES (:id,:reason,:t,:note)"),
                         {"id":rv["id"],"reason":"HUMAN_WITHDRAWAL","t":stamp(),"note":body.reason})
            conn.execute(text("UPDATE revisions SET state='withdrawn' WHERE id=:r"),{"r":rid})
            audit(conn,request,"withdraw","revisions",rid,after="withdrawn")
            return {"state":"withdrawn"}

    @app.post(P+"/revisions/{rid}/output-check")
    def output(rid: str,body: Hash,request: Request):
        # Phase 3 is a private approval gate, not a public distribution endpoint.
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            r,d,p=draft_context(conn,rid);verify_hash(r,body.hash)
            ok,_issues=approval(conn,r,d,p)
            if not ok: error(422,"OUTPUT_DENIED","承認または根拠・権限の再確認が必要です。")
            audit(conn,request,"output_check","revisions",rid)
            return {"eligible":True,"distribution_allowed":False,"watermark":"非公開プレビュー",
                    "title":r["title"],"body":r["body"],"content_hash":body.hash}
