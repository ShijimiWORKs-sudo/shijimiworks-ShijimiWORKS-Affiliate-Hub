"""Browser acceptance: real Chromium, and WebKit iPhone emulation (not physical Safari).
Only synthetic fixtures, local servers and a temporary directory.
"""
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import httpx
from playwright.sync_api import expect, sync_playwright

from app.publications import render, write_files

BASE = "http://127.0.0.1:8000"
P = BASE + "/api/v1"
CODE = "browser-fixture-only"


def fixture():
    c=httpx.Client(base_url=P,headers={"origin":BASE},timeout=10)
    login=c.post("/session",json={"code":CODE})
    login.raise_for_status()
    c.headers["x-csrf-token"]=login.json()["csrf_token"]
    def post(path,data):
        r=c.post(path,json=data);r.raise_for_status();return r.json()
    cat=post("/categories",{"slug":"it","name":"架空カテゴリ"})
    channel=post("/channels",{"kind":"web","label":"架空媒体"})
    p=post("/products",{"category_id":cat["id"],"title":"架空商品"})
    now=datetime.now(UTC)
    e=post(f"/products/{p['id']}/evidence",{"kind":"manufacturer","source_ref":"fixture private",
        "fact":"本体の幅は約20センチです。","checked_at":(now-timedelta(days=1)).isoformat(),
        "valid_until":(now+timedelta(days=1)).isoformat(),"permission":"allowed"})
    d=post(f"/products/{p['id']}/drafts",{"channel_id":channel["id"],"content":{"title":"架空商品記事","body":e["fact"],
        "claims":[{"text":e["fact"],"evidence_ids":[e["id"]]}]}})
    # Browser uses a different one-time login code via the existing authenticated session cookie.
    return c,d,p


def ui_044(browser,client,d,p):
    context=browser.new_context(viewport={"width":1280,"height":900})
    context.add_cookies([{"name":"sah_session","value":client.cookies.get("sah_session"),"url":BASE,
                          "httpOnly":True,"sameSite":"Strict"}])
    page=context.new_page()
    page.set_default_timeout(10000)
    errors=[]
    page.on("pageerror",lambda error: errors.append(str(error)))
    page.goto(BASE)
    page.get_by_role("button",name="商品リサーチ").click()
    row=page.get_by_role("row").filter(has_text="架空商品")
    row.get_by_role("button",name="詳細").click()
    expect(page.get_by_text("本体の幅は約20センチです。",exact=False)).to_be_visible()
    evidence(page,"071-product-evidence")
    page.get_by_role("button",name="コンテンツ・承認").click()
    page.get_by_label("商品",exact=True).select_option(p["id"])
    page.get_by_label("保存済み下書き").select_option(d["id"])
    expect(page.get_by_role("heading",name="第1版の編集（保存すると新版）")).to_be_visible()
    page.get_by_label("タイトル",exact=True).fill("架空記事の修正版")
    page.get_by_role("button",name="新版として保存").click()
    expect(page.get_by_role("heading",name="第2版の編集（保存すると新版）")).to_be_visible()
    # The old revision can be selected and its body is displayed alongside current.
    page.get_by_label("旧版と比較").select_option(d["revision"]["id"])
    expect(page.get_by_role("heading",name="版の比較：第1版 → 第2版")).to_be_visible()
    page.get_by_role("button",name="機械検査").click()
    expect(page.get_by_text("機械検査：pass")).to_be_visible()
    page.get_by_role("button",name="審査へ提出").click()
    expect(page.get_by_text("第2版 / review / 承認未取得・失効")).to_be_visible()
    page.get_by_role("button",name="機械検査").click()
    expect(page.get_by_role("button",name="承認する")).to_be_disabled()
    page.get_by_label("差戻し・取消理由").fill("見出しを再確認")
    page.get_by_role("button",name="差戻す").click()
    expect(page.get_by_text("第2版 returned 見出しを再確認")).to_be_visible()
    page.get_by_label("タイトル",exact=True).fill("根拠確認済み記事")
    page.get_by_role("button",name="新版として保存").click()
    expect(page.get_by_role("heading",name="第3版の編集（保存すると新版）")).to_be_visible()
    page.get_by_role("button",name="機械検査").click()
    page.get_by_role("button",name="審査へ提出").click()
    expect(page.get_by_text("第3版 / review / 承認未取得・失効")).to_be_visible()
    page.get_by_role("button",name="機械検査").click()
    for checkbox in page.get_by_role("group",name="10項目の目視確認").get_by_role("checkbox").all():
        checkbox.check()
    page.get_by_role("group",name="10項目の目視確認").scroll_into_view_if_needed()
    evidence(page,"078-checklist")
    page.get_by_role("button",name="承認する").click()
    expect(page.get_by_text("第3版 / approved / 承認有効")).to_be_visible()
    page.get_by_label("差戻し・取消理由").fill("誤承認の取消")
    page.get_by_role("button",name="承認を取り消す").click()
    expect(page.get_by_text("第3版 / withdrawn / 承認未取得・失効")).to_be_visible()
    expect(page.get_by_text("第3版 approved  HUMAN_WITHDRAWAL 誤承認の取消")).to_be_visible()
    # Public-support UI: create a non-distributable preview for the selected version.
    page.get_by_role("button",name="公開支援・掲載").click()
    page.get_by_label("商品",exact=True).select_option(p["id"])
    page.get_by_label("下書き",exact=True).select_option(d["id"])
    page.get_by_role("button",name="プレビュー生成").click()
    with context.expect_page() as popup:
        page.get_by_role("link",name="非公開プレビューを開く").click()
    preview=popup.value
    expect(preview.get_by_text("プレビュー・非公開・配布禁止")).to_be_visible()
    assert not errors,errors
    evidence(page,"044-preview")
    context.close()
    print("044 PASS: actual browser edit/diff/submit/return/approval/withdraw + preview",flush=True)



def ui_065(browser,client):
    context=browser.new_context(viewport={"width":1280,"height":900})
    context.add_cookies([{"name":"sah_session","value":client.cookies.get("sah_session"),"url":BASE,
                         "httpOnly":True,"sameSite":"Strict"}])
    page=context.new_page();page.set_default_timeout(10000)
    page.goto(BASE)
    expect(page.get_by_text("成果データがありません（未入力）")).to_be_visible()
    start="2026-12-14";end="2026-12-21"
    page.get_by_label("集計開始日").fill(start)
    page.get_by_label("集計終了日（除外）").fill(end)
    page.get_by_role("button",name="集計する").click()
    expect(page.get_by_text("成果データがありません（未入力）")).to_be_visible()
    provider=client.post("/providers",json={"code":"fixture-metrics","name":"架空ASP"})
    provider.raise_for_status()
    value={"provider_id":provider.json()["id"],"period_start":start,"period_end":end,"currency":"JPY",
           "impressions":1000,"clicks":50,"orders":5,"approved_orders":4,"commission_minor":600,"source_ref":"架空出典"}
    client.post("/metrics",json=value).raise_for_status()
    client.post("/costs",json={"service":"架空費用","amount_jpy":100,"incurred_on":start,"status":"actual","reference":"架空記録"}).raise_for_status()
    page.get_by_role("button",name="集計する").click()
    expect(page.get_by_text("500 円",exact=True)).to_be_visible()
    expect(page.get_by_role("cell",name="5%",exact=True)).to_be_visible()
    expect(page.get_by_role("cell",name="10%",exact=True)).to_be_visible()
    expect(page.get_by_text("出典：架空出典",exact=False)).to_be_visible()
    page.get_by_label("集計終了日（除外）").fill(start)
    page.get_by_role("button",name="集計する").click()
    expect(page.get_by_role("alert")).to_contain_text("期間")
    page.get_by_role("button",name="成果・改善").click()
    expect(page.get_by_role("heading",name="成果データ手動入力")).to_be_visible()
    expect(page.get_by_role("heading",name="週次レポート・改善案")).to_be_visible()
    page.get_by_label("対象週（月曜日）").fill(start)
    page.get_by_role("button",name="週次レポートを生成・再計算").click()
    expect(page.get_by_role("heading",name="改善候補（承認後も自動設定変更なし）")).to_be_visible()
    expect(page.get_by_text("500 円",exact=True)).to_be_visible()
    evidence(page,"071-weekly")
    evidence(page,"065-analytics")
    context.close()
    print("065/071 PASS: browser empty, period, metrics/CTR/conversion/net, source, error and analytics workspace",flush=True)


def evidence(page,name):
    path=os.getenv("SAH_TEST_EVIDENCE")
    if path:
        root=Path(path);root.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=root/(name+".png"))


def ui_073_075(browser,client,db):
    categories=[]
    for slug in ("load-a","load-b"):
        r=client.post("/categories",json={"slug":slug,"name":slug})
        r.raise_for_status();categories.append(r.json()["id"])
    stamp=datetime.now(UTC).isoformat()
    with closing(sqlite3.connect(db)) as conn:
        conn.executemany(
            "INSERT INTO products(id,title,normalized_title,category_id,description,status,created_at,updated_at) "
            "VALUES (?,?,?,?,?,'active',?,?)",
            [(f"load-{i:04}",f"load-{i:04}",f"load-{i:04}",categories[i%2],"synthetic",stamp,stamp) for i in range(1000)])
        conn.commit()
    attack="<img src=x onerror=alert(1)>"
    client.post("/products",json={"title":attack,"category_id":categories[0]}).raise_for_status()
    context=browser.new_context(viewport={"width":1280,"height":900})
    context.add_cookies([{"name":"sah_session","value":client.cookies.get("sah_session"),"url":BASE,
                         "httpOnly":True,"sameSite":"Strict"}])
    page=context.new_page();dialogs=[]
    def dialog(d):
        dialogs.append(d.message);d.dismiss()
    page.on("dialog",dialog)
    # No external network in browser, even for a malicious fixture.
    external=[]
    def route(r):
        if r.request.url.startswith(BASE+"/"):
            r.continue_()
        else:
            external.append(r.request.url);r.abort()
    page.route("**/*",route)
    page.goto(BASE)
    page.get_by_role("button",name="商品リサーチ").click()
    listing=page.locator("section").filter(has=page.get_by_role("heading",name="商品候補一覧"))
    search=listing.get_by_label("商品名")
    expect(listing.get_by_text("1002件",exact=True)).to_be_visible()
    search.fill(attack)
    expect(listing.get_by_role("cell",name=attack,exact=True)).to_be_visible()
    assert listing.locator("img").count()==0 and not dialogs and not external
    print("075 DOM XSS fixture rendered as text; no external requests",flush=True)
    search.fill("load-")
    expect(listing.get_by_text("1000件",exact=True)).to_be_visible()
    def measure(label,action,check):
        samples=[]
        for j in range(11):
            start=time.perf_counter()
            with page.expect_response(lambda r: "/api/v1/products?" in r.url and r.status==200):
                action(j)
            check(j)
            elapsed=time.perf_counter()-start
            if j: samples.append(elapsed)
        # Nearest-rank p95 for n=10 = maximum.
        p95=max(samples)
        print(f"073 {label} n=10 p95={p95:.3f}s samples={samples}",flush=True)
        assert p95<=2.0,(label,p95)
    measure("page",lambda j:listing.get_by_role("button",name="次へ" if j%2==0 else "前へ").click(),
            lambda j:expect(listing.get_by_role("cell",name="load-0979" if j%2==0 else "load-0999",exact=True)).to_be_visible())
    measure("search",lambda j:search.fill("load-0000" if j%2==0 else "load-0001"),
            lambda j:expect(listing.get_by_role("cell",name="load-0000" if j%2==0 else "load-0001",exact=True)).to_be_visible())
    search.fill("load-");expect(listing.get_by_text("1000件",exact=True)).to_be_visible()
    measure("filter",lambda j:listing.get_by_label("カテゴリ").select_option(categories[j%2]),
            lambda j:expect(listing.get_by_role("cell",name="load-0998" if j%2==0 else "load-0999",exact=True)).to_be_visible())
    expect(listing.get_by_text("500件",exact=True)).to_be_visible()
    print(f"073 environment {platform.platform()} browser={browser.version} DB={db.stat().st_size} bytes",flush=True)
    evidence(page,"073-load")
    context.close()


def static_browser(browser,base,webkit=False,device=None):
    for width in ([390] if webkit else [320,390,430,1280]):
        context=browser.new_context(**(device if webkit else {"viewport":{"width":width,"height":844}}))
        page=context.new_page()
        page.goto(base+"/index.html")
        expect(page.get_by_role("heading",level=1)).to_have_text("記事一覧")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),width
        if not webkit:
            page.keyboard.press("Tab")
            assert page.evaluate("document.activeElement.tagName==='A' && getComputedStyle(document.activeElement).outlineStyle!=='none'")
            assert page.get_by_role("navigation",name="サイト内").count()==1
        page.get_by_role("link",name="カテゴリ",exact=True).click()
        expect(page.get_by_role("heading",level=1)).to_have_text("カテゴリ")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.get_by_role("link",name="架空カテゴリ").click()
        page.get_by_role("link",name="架空の広告記事").click()
        expect(page.get_by_role("heading",level=1)).to_have_text("架空の広告記事")
        expect(page.get_by_text("広告・PR",exact=True)).to_be_visible()
        expect(page.get_by_role("link",name="商品情報（広告）")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert page.locator("script").count()==0 and page.locator("form").count()==0
        assert page.request.get(base+"/api/v1/health").status==404
        assert page.get_by_role("link",name="商品情報（広告）").get_attribute("rel")=="sponsored noopener noreferrer"
        evidence(page,("053-webkit" if webkit else f"052-{width}"))
        context.close()
        print(f"{'053 WebKit iPhone emulation (not physical device)' if webkit else '052/054 Chromium'} PASS width {width}",flush=True)


def main():
    with tempfile.TemporaryDirectory(prefix="sah-browser-") as tmp:
        path=Path(tmp)
        env=os.environ|{"DATA_DIR":str(path/"db"),"APP_ENV":"test"}
        server=subprocess.Popen([sys.executable,"-c",
            "import uvicorn; from app.main import create_app; uvicorn.run(create_app(login_code='browser-fixture-only'),host='127.0.0.1',port=8000,access_log=False)"],
            env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try:
                    if httpx.get(P+"/health",timeout=.5).status_code==200: break
                except httpx.HTTPError: pass
                time.sleep(.2)
            else: raise RuntimeError("server did not start")
            client,d,p=fixture()
            site={"site_name":"架空サイト","contact_url":"https://example.org/contact","privacy_url":"https://example.org/privacy",
                  "advertising_url":"https://example.org/advertising","public_url":"https://example.org"}
            a={"title":"架空の広告記事","body":"幅は約20センチです。","disclosure":"広告・PR","date":"2026-12-20",
               "article_type":"affiliate","slug":"fixture","category_slug":"it","category_name":"架空カテゴリ",
               "sources":["https://example.org/source"],"links":[{"url":"https://www.amazon.co.jp/dp/FIXTURE","provider_code":"amazon"}]}
            static=path/"static";static.mkdir();write_files(static,render(site,[a]),{"kind":"site"})
            if os.getenv("SAH_TEST_EVIDENCE"):
                shutil.copytree(static,Path(os.environ["SAH_TEST_EVIDENCE"])/"iphone-static-fixture",dirs_exist_ok=True)
            with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(static))) as web:
                thread=Thread(target=web.serve_forever,daemon=True);thread.start()
                try:
                    address=f"http://127.0.0.1:{web.server_port}"
                    with sync_playwright() as pw:
                        browser=pw.chromium.launch(channel="msedge" if "--edge" in sys.argv else None)
                        ui_044(browser,client,d,p);ui_065(browser,client);static_browser(browser,address)
                        ui_073_075(browser,client,path/"db"/"app.db");browser.close()
                        if "--edge" not in sys.argv:
                            browser=pw.webkit.launch()
                            static_browser(browser,address,True,pw.devices["iPhone 13"]);browser.close()
                finally:
                    web.shutdown();thread.join()
            client.close()
        finally:
            server.terminate();server.wait(timeout=15)


if __name__=="__main__":
    main()
