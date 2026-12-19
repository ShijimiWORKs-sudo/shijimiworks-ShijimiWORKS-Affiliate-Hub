# ShijimiWORKS Affiliate Hub — 詳細設計書

| 項目 | 内容 |
|---|---|
| 文書ID | SAH-DES-001 |
| 版 | 1.0 (Phase 0) |
| 作成日 | 2026-12-20 JST |
| 上位文書 | [要件定義書](REQUIREMENTS.md) / [技術構成書](ARCHITECTURE.md) |
| 対応 | FR-01〜15（MVP）、FR-16〜18（拡張境界のみ） |

## 1. 設計原則・共通仕様

MVPでは単独運営のためローカル管理者1名、外部API・自動公開なし。独自記事（広告リンクなし）とアフィリエイト記事（ASP・媒体が許可済みで必要表示あり）を区別する。非広告記事をASP申請用に作れるが、未許可のASP商品データ・画像等を勝手に掲載しない。模擬ASP/商品はテスト領域限定、公開可能な成果物に含めない。公開・課金・ASP申請は別ゲート。

- IDはUUID、DB内部はTEXT(36)相当、外部キー必須、日付UTC ISO8601、日本語JST表示。日次/週次はJSTの半開区間［開始,終了）。
- UnicodeはNFCで保存、検索の補助キーのみNFKC・casefold。本文の文字を勝手に置換しない。ユーザー入力は前後空白・長さ・必須を検証。
- DBレコードの更新はversion整数（初回1、更新+1）と更新時刻。論理削除/無効化を優先。履歴保持が必要な版は削除不可。
- 全操作に結果コード、request_id、対象IDを付ける。例外スタックは内部ログのみ（秘密除去）。ユーザー向け表示は日本語の理由と次の操作。
- P0のリスト既定20件、最大100件。作成日時降順＋IDで安定ソート。検索1〜100文字。入力制限をサーバーでも強制する。
- 仕様判断に変更が必要な場合は要件ID・変更理由・テストへの影響を記録する。テスト未実施を合格としない。

## 2. 業務ユースケース

| UC | 操作主 | 手順 | 完了/異常 | 対応 |
|---|---|---|---|---|
| UC-01 | 管理者 | 初期設定、ASP/媒体/カテゴリ設定 | 未登録媒体の広告リンク禁止、未承認課金0 | FR-01 |
| UC-02 | 管理者 | 手入力/CSVプレビュー→確定 | 成功数・エラー行・重複提示、原子的登録 | FR-02/03 |
| UC-03 | 管理者 | 根拠・使用区分・権利を登録、候補評価 | 不足理由明示、評価理由保存 | FR-04/05 |
| UC-04 | 管理者 | 商品選択→最大3企画→記事/SNS下書き→編集 | AI不正時はdraft要確認、手動継続 | FR-06/07 |
| UC-05 | 管理者 | チェック→目視→承認または差戻し | NG理由、編集で再承認 | FR-07/08 |
| UC-06 | 管理者 | 承認済み記事を出力、SNS案をコピー | manifest出力、未承認を拒否 | FR-09/10 |
| UC-07 | 管理者 | 手動掲載を記録、訂正/取り下げ | URL/日時/版を保持、外部成功未確認なら未掲載 | FR-11 |
| UC-08 | 管理者 | 成果入力/CSV、費用記録 | 欠測、重複、通貨、期間を検証 | FR-12 |
| UC-09 | 管理者 | ダッシュボード、週次集計、改善採否 | 係数、根拠、期間、改善履歴 | FR-13/14 |
| UC-10 | 管理者 | 外部停止、診断、バックアップ/復元 | 新規外部処理停止、復元結果確認 | FR-15 |
| UC-11 | 閲覧者 | 公開記事を読む、販売先リンクへ移動 | 広告表示・根拠・更新日明示 | FR-09 |

## 3. 画面・画面遷移設計

管理UI共通: 左サイドナビ（狭幅で折畳）、ヘッダに外部連携停止状態、重要通知。各一覧に検索、フィルタ、空状態、読込、失敗、再試行。操作名の明確なボタン。 destructive操作には対象名を表示し確認、キーボード・スクリーンリーダー用ラベル。管理画面PCを主対象、公開サイトは320pxから。

| UI ID/URL | 主な要素 | 操作・遷移 |
|---|---|---|
| UI-01 / | KPI、期間、要確認、停止状態、最近の失敗 | 商品/承認/成果の該当フィルタへ遷移 |
| UI-02 /products | 商品名、カテゴリ、ASP、状態、スコア、根拠可否 | 新規、CSV、詳細、無効化 |
| UI-02a /products/:id | 商品編集、根拠、使用記録、リンク、出典期限 | 企画/下書き作成→UI-03 |
| UI-02b /imports | ファイル、文字コード、行別preview、重複、確定 | エラー修正→再取込、成功→一覧 |
| UI-03 /drafts/:id | 記事/SNS、出典、主張リスト、警告、差分、プレビュー | 新版保存、検査、審査提出 |
| UI-04 /reviews | 対象版、機械検査、10項目チェック、差戻し理由 | 承認/差戻し→台帳/編集 |
| UI-05 /publications | 承認候補、出力履歴、manifest、掲載URL/日時、状態 | 静的出力、SNSコピー、掲載記録、訂正・取り下げ |
| UI-06 /metrics | ASP、期間、クリック/注文/承認報酬、取込元 | 手動入力、CSV、履歴、費用・作業時間入力 |
| UI-06a /reports | 週次グラフ/表、分母/欠測、費用、改善案 | 作成/再計算、新版、改善承認/却下 |
| UI-07 /settings | ASP/媒体/カテゴリ、予算、AI mock/template、連携状態、ログ | 変更・停止・バックアップ/復元（復元はCLI案内） |
| UI-08 公開サイト | トップ、カテゴリ、一覧、記事詳細、運営者情報、広告方針、プライバシー、問い合わせ | 記事カード→詳細、明示的な外部リンク |

### 3.1 画面フロー

```mermaid
flowchart LR
 A[ダッシュボード] --> B[商品一覧/CSV]
 B --> C[商品詳細/根拠/評価]
 C --> D[企画/編集]
 D --> E[検査/承認]
 E -->|差戻し| D
 E -->|承認| F[出力/掲載台帳]
 F --> G[成果管理]
 G --> H[週次改善]
 H -->|承認済み改善方針| C
 A --> I[設定/停止/バックアップ]
```

### 3.2 公開ページ
/index.html、/categories/index.html、/categories/{slug}/index.html、/articles/{stable-slug}/index.html、/about/、/advertising/、/privacy/、/contact/。相対URL、日付、記事種別、広告表示、出典を掲載。公開サイトの見た目は落ち着いた編集メディア型、見出し階層、フォーカス可視化、十分なコントラスト。広告リンクは別ウィンドウを強制せず、rel="sponsored"（必要に応じnoopener/noreferrer）。リンク先を隠さない。公式な参加者表示はASP設定・媒体に紐づけ、広告のある記事のみ適切な表示を行う。サイト名・連絡先・公開基準URLが未登録なら「公開候補」出力を拒否しプレビューのみにする。公開側にフォーム送信/追跡スクリプト・管理機能を含めない。問い合わせは承認済み連絡方法の案内。

## 4. DB詳細（論理→物理）

略記: PK=主キー、FK=外部キー、UQ=一意制約、NN=NOT NULL、?=NULL可。文字数はアプリと必要なCHECKで制御。全テーブルID/必要なcreated_at,updated_at,versionを共通定義。SQLiteの外部キー削除制限、履歴の参照保護を前提。

| テーブル | 主なカラム（型/制約） | 一意・索引・備考 |
|---|---|---|
| settings | id=singleton PK, timezone TEXT NN, budget_jpy INTEGER≥0 NN, external_paused BOOL, provider TEXT enum, version | 既定予算0、運用フラグは環境とAND |
| providers | id PK, code TEXT 1..50 NN, name TEXT 1..120 NN, status enum(not_registered/pending/approved/suspended), policy_url TEXT?, checked_at UTC?, valid_until UTC? | UQ(code)、登録状態の有効期限 |
| channels | id PK, kind enum(web,x), label TEXT, status enum(draft/eligible/suspended), public_url TEXT?, checked_at UTC?, valid_until UTC? | kind,status index |
| provider_channels | provider_id FK, channel_id FK, status enum(pending/allowed/blocked), checked_at UTC?, valid_until UTC?, disclosure TEXT? | 複合PK、ASP×媒体の許可 |
| categories | id PK, slug ASCII 1..80, name TEXT 1..80, enabled BOOL, prohibited BOOL | UQ(slug) |
| products | id PK, provider_id FK?, provider_product_id TEXT ≤120?, title TEXT 1..200, category_id FK, description TEXT≤2000, status enum(active/inactive), source_url TEXT?, verified_at UTC?, normalized_title TEXT | provider_id+provider_product_idのUQ（両方必須の組または両方NULL）、category/status/date index、非ASP候補は別ID |
| evidence | id PK, product_id FK, kind enum(manufacturer/official_page/owned/purchased/used/not_used/other), source_ref TEXT≤500, fact TEXT≤2000, checked_at UTC, permission enum(allowed/unverified/denied), public_reference TEXT?, valid_until UTC?, revoked BOOL | product_id index、秘密や領収書は不可。根拠変更は版の承認を失効 |
| affiliate_links | id PK, product_id FK, provider_id FK, url TEXT≤2048, status enum(unverified/verified/revoked), checked_at UTC?, valid_until UTC? | product/provider index、ASP一致検査。変更は既存承認を失効 |
| candidate_scores | id PK, product_id FK, relevance/evidence/value/novelty/eligibility INTEGER 0..2, total INTEGER 0..10, rationale JSON, blocked_reasons JSON, evaluated_at UTC | total=sum、製品別履歴 |
| ideas | id PK, product_id FK, generation_id UUID, angle TEXT≤200, audience TEXT≤200, rationale TEXT≤500, evidence_ids JSON | generation_idと番号UQ、1実行最大3 |
| drafts | id PK, product_id FK, idea_id FK?, channel_id FK, article_type enum(editorial/affiliate), current_revision_id FK?, stable_slug TEXT≤80 | slugはwebに一意、固定後に変更不可 |
| revisions | id PK, draft_id FK, revision_no ≥1, title TEXT≤200, body TEXT≤20000, claims JSON, unknowns JSON, risk_flags JSON, disclosure TEXT≤500, content_hash TEXT 64, state enum(draft/review/approved/exported/published/withdrawn), supersedes_id FK?, template_version TEXT, generation_json JSON? | UQ(draft_id,revision_no)、本文・リンク/根拠参照は不変、作成後のみ状態変更可 |
| revision_evidence | revision_id FK, evidence_id FK, snapshot_hash TEXT 64 | 複合PK |
| revision_links | revision_id FK, link_id FK, snapshot_hash TEXT 64 | 複合PK |
| validations | id PK, revision_id FK, input_hash TEXT 64, policy_hash TEXT 64, result enum(pass/fail), issues JSON, checked_at UTC | revision_id/date index |
| reviews | id PK, revision_id FK, validation_id FK, decision enum(approved/returned), checklist JSON, reason TEXT?, reviewer TEXT, decided_at UTC, content_hash TEXT64, policy_hash TEXT64 | revision/date index、承認/差戻しをappend-onlyで保持 |
| exports | id PK, job_id FK, manifest_hash TEXT64?, relative_dir TEXT?, kind enum(preview/site/sns_copy), status enum(queued/running/ready/failed/stale), created_at | manifestとジョブ状態一致。previewは公開配布不可 |
| export_revisions | export_id FK, revision_id FK, path TEXT? | 複合PK |
| publications | id PK, revision_id FK, export_id FK?, channel_id FK, url TEXT≤2048, published_at UTC, checked_at UTC, status enum(published/withdrawal_pending/withdrawn/superseded), withdrawn_at UTC?, notes TEXT? | channel/url/revisionのUQ、1つのURLの現役版を排他、訂正履歴保持 |
| import_batches | id PK, kind enum(products/metrics), digest TEXT64, normalized_digest TEXT64, status enum(preview/committed/expired), valid_rows JSON, errors JSON, created_at UTC, expires_at UTC | kind+digest index、previewのみ短期保持、確定の冪等性 |
| metrics | id PK, provider_id FK, channel_id FK?, period_start DATE, period_end DATE exclusive, currency TEXT3, scope_key TEXT, impressions INTEGER?, clicks INTEGER?, orders INTEGER?, approved_orders INTEGER?, commission_minor INTEGER?, source_ref TEXT, imported_at UTC, supersedes_id FK?, active BOOL | 複合キー(provider,scope_key,period,currency)の現役1件、旧版保持、欠測NULLと0区別 |
| costs | id PK, service TEXT≤120, amount_jpy INTEGER≥0, incurred_on DATE, status enum(estimated/reserved/actual/cancelled), reference TEXT? | 推定/実績区別、期間索引 |
| work_logs | id PK, worked_on DATE JST, minutes INTEGER 0..1440, task TEXT≤120, note TEXT≤500? | 日別インデックス、日次合計1440分以下をトランザクションで検査 |
| weekly_reports | id PK, week_start DATE, version_no≥1, snapshot JSON, suggestions JSON, status enum(draft/accepted/rejected), decided_at UTC? | UQ(week_start,version_no)、改善案は承認後のみ適用 |
| jobs | id PK, type TEXT, idempotency_key TEXT, state enum(queued/running/succeeded/failed/interrupted), attempts INTEGER, created_at, started_at?, finished_at?, error_code TEXT? | UQ(type,idempotency_key)、稼働ジョブの排他 |
| audit_events | id PK, action TEXT, entity_type TEXT, entity_id TEXT?, actor TEXT, request_id TEXT, before_state TEXT?, after_state TEXT?, result TEXT, timestamp UTC | timestamp/entity index、秘密を含めないappend型 |

metrics.scope_keyはソースの集計粒度を表す。例えば「provider_total」または「channel:<id>」。既存合計と内訳を足し合わせない。実際の報酬補正で負数が必要ならcommission_minorのみ許容し、補正根拠を必須にする。クリック/注文は負数不可。期間重複は同じscope/currencyで検知、単純重複取込不可。同じ期間・同じ値ならno-op、値が変われば旧値比較と手動確定後に置換（旧版保全）。別期間が部分重複する場合は取り込み拒否、ASP原資料の非重複期間へ整形。

### 4.1 ER概略

```mermaid
erDiagram
 PROVIDERS ||--o{ PRODUCTS : identifies
 PROVIDERS ||--o{ PROVIDER_CHANNELS : authorizes
 CHANNELS ||--o{ PROVIDER_CHANNELS : allowed_in
 CATEGORIES ||--o{ PRODUCTS : groups
 PRODUCTS ||--o{ EVIDENCE : supports
 PRODUCTS ||--o{ AFFILIATE_LINKS : provides
 PRODUCTS ||--o{ IDEAS : suggests
 PRODUCTS ||--o{ DRAFTS : describes
 DRAFTS ||--o{ REVISIONS : versions
 REVISIONS ||--o{ REVISION_EVIDENCE : cites
 EVIDENCE ||--o{ REVISION_EVIDENCE : referenced
 REVISIONS ||--o{ REVISION_LINKS : uses
 AFFILIATE_LINKS ||--o{ REVISION_LINKS : referenced
 REVISIONS ||--o{ VALIDATIONS : checked
 REVISIONS ||--o{ REVIEWS : reviewed
 REVISIONS ||--o{ PUBLICATIONS : recorded
 EXPORTS ||--o{ EXPORT_REVISIONS : includes
 REVISIONS ||--o{ EXPORT_REVISIONS : exported
 PROVIDERS ||--o{ METRICS : reports
 CHANNELS ||--o{ PUBLICATIONS : appears
```
初回migrationで基礎テーブルと必要index、後続migrationをフェーズ別追加。SQLiteのpartial unique index/同等トランザクションを組み合わせ、一意保証はアプリの事前チェックだけに頼らない。DDLの最終実装はPhase 1以降、テストで保証。

## 5. API基本契約

Base=/api/v1（healthのみ /api/v1/health）、JSON UTF-8。成功は200/201/202、204は本文なし。エラー共通形式:
```json
{"error":{"code":"REVISION_CONFLICT","message":"版が更新されています。再読み込みしてください。","details":[],"request_id":"opaque-id"}}
```
400形式不良、401未認証、403禁止/CSRF、404不存在、409重複・競合、413過大、422入力/検査NG、429制限、500内部障害、503処理停止/DB一時ロック。422はfield pathを返す。公開検査はUIへ原因コード表示。全一覧は `items,total,page,page_size`。PATCH・承認・出力時にはexpected_versionまたは適切なhashを入力し競合を検出。

| Method / path | 主要入力 | 成功 | 失敗・規則 |
|---|---|---|---|
| GET /health | なし | 200 {status} | 内部情報なし |
| POST /session | 起動時の一時コード | 201 session cookie + CSRF token | 不正401、上限429 |
| GET /session | Cookie | 200 actor/CSRF | 401 |
| DELETE /session | CSRF | 204 | 401/403 |
| GET /settings、PATCH /settings | version、許可設定 | 200 | P0の外部フラグtrue拒否 |
| GET/POST /providers、PATCH /providers/{id} | code/name/state/checked_at | 200/201 | 許可なしの有効化不可 |
| GET/POST /channels、PATCH /channels/{id} | kind、媒体URL、状態 | 200/201 | 不正URL422 |
| PUT /providers/{id}/channels/{channel_id} | status、確認日、期限、表示 | 200 | 不正条件422 |
| GET/POST /categories、PATCH /categories/{id} | slug/name/enabled | 200/201 | 重複409 |
| GET/POST /products | page/q/status/category、または商品情報 | 200/201 | 重複409 |
| GET/PATCH /products/{id} | 商品属性、expected_version | 200 | 404/409/422 |
| GET/POST /products/{id}/evidence | kind/fact/permission/checked_at | 200/201 | 不整合422 |
| PATCH /evidence/{id} | 状態、version | 200 | 更新時に依存承認失効 |
| GET/POST /products/{id}/links | url/status、確認日、期限 | 200/201 | 未許可ホスト等422 |
| PATCH /links/{id} | status/version | 200 | 更新時に依存承認失効 |
| POST /products/{id}/evaluate | 5軸手動評価・理由 | 201 | 自動計算、阻止理由の保持 |
| POST /imports/preview | multipart kind, encoding,file | 201 batch ID/rows/errors | 413/422 |
| POST /imports/{id}/commit | digest, accept_corrections | 200 counts | 期限/競合409、エラー行不可 |
| GET/POST /products/{id}/ideas | template, intent, audience | 200/201 max3 | 必須根拠不足422 |
| GET/POST /products/{id}/drafts | idea/channel/type | 200/201 | blocked422 |
| GET /drafts/{id} | なし | 200 current revision/versions | 404 |
| PATCH /drafts/{id} | expected_current_revision, title/body/claims/link IDs | 201 new revision | 409 stale |
| POST /revisions/{id}/validate | hash | 200 pass/violations | hash不一致409 |
| POST /revisions/{id}/submit | hash | 200 review state | 422 validation fail |
| POST /revisions/{id}/review | hash、validation_id、checklist、decision、reason | 201 | NG422/競合409 |
| POST /exports | kind、revision IDs、hashes、idempotency key | 202 job ID | 422未承認/503停止対象 |
| GET /exports/{id}、GET /jobs/{id} | なし | 200 status/manifest | 404 |
| POST /revisions/{id}/sns-copy | hash | 200 text（承認済み） | 422広告/重複違反 |
| GET/POST /publications | revision/export/channel/url/time | 200/201 | 架空・未確認記録拒否、ユーザー確認必須 |
| POST /publications/{id}/withdraw | reason、external_removed_confirmed | 200 | 未確認ならpending |
| GET/POST /metrics | filter or manual metric | 200/201 | 期間重複409 |
| POST /metrics/import | CSV previewへの共通入口 | 201 | preview/commit共通 |
| GET/POST /costs | filter or cost | 200/201 | 負数422 |
| GET/POST /work-logs | date, minutes, task | 200/201 | 日次合計上限超過422 |
| GET /dashboard | start/end | 200 aggregate/unknown | 期間不正422 |
| POST /reports/weekly | week_start JST Monday | 201 snapshot | 422非月曜 |
| GET /reports/{id}、POST /reports/{id}/decision | decision, expected_version | 200 | 承認競合409 |
| POST /operations/pause | reason | 200 | idempotent、解除は確認付き |
| POST /operations/resume | reason, expected_version | 200 | 実接続不可は継続 |
| POST /operations/backup | idempotency_key | 202 job ID | 既存ジョブ409/容量不足 |
| GET /audit-events | pagination, filter | 200 | 秘密は含まない |

復元は停止中のCLI専用（HTTPで任意ファイルパスを受け取らない）。設計上のAPI契約をOpenAPIで生成し型を同期。エンドポイントの追加・変更は本表・テスト更新を伴う。

### 5.1 入力例（架空データ）

```json
{"title":"架空USBライト A","category_id":"00000000-0000-4000-8000-000000000001","provider_id":null,"provider_product_id":null,"source_url":"https://example.com/manual","description":"仕様書を確認した紹介候補"}
```

```json
{"title":"机上ライトの選び方","body":"仕様書で確認できる内容を紹介します。","claims":[{"text":"確認できた仕様","evidence_ids":["00000000-0000-4000-8000-000000000002"]}],"link_ids":[],"disclosure":"","unknowns":[],"risk_flags":[],"expected_current_revision":1}
```

## 6. 業務処理詳細

### 6.1 CSV（FR-03/12）

商品CSV: provider_code,provider_product_id,title,category_slug,source_url,description,verified_at。
成果CSV: provider_code,scope_key,period_start,period_end_exclusive,currency,impressions,clicks,orders,approved_orders,commission_minor,source_ref。
ヘッダ完全一致（順序任意）、文字コード選択UTF-8/BOM又はCP932、最大5MiB・5,000行・項目長上限。ファイル名やURLを直接パスに用いない。未知列、重複ヘッダ、デコード不良、欠損、期間不正を行番号付きで返す。CSV式注入はテキスト出力セル先頭の=,+,-,@,TAB,CR等を安全にエスケープ。数値セルは厳密数値検証し、異常な式を拒否。正規化後の同一内容はno-op。

1. 一時読込み→schema→正規化→DB重複・参照検査。全行previewを件数＋ページで表示。
2. 入力sha256と正規化digest、valid rowsを保存、preview期限24h。ファイル本体は保存しない。
3. commitでdigestを照合、DB再検証。全行正常時のみ単一トランザクション。成果の値変更は明示確認。
4. 同一入力の再commitは以前の結果返却。競合時rollback、元件数維持。preview期限切れ/失敗は再preview。

### 6.2 評価（FR-05）

5軸各0〜2、total=sum、評価者と理由を保存。関連性0=対象外/1=一部/2=一致。根拠0=無し/1=限定/2=十分。価値0=不明/1=特定課題/2=明確な用途比較。独自性0=重複/1=別角度/2=独自根拠。掲載可否0=不可/1=要確認/2=許可確認済み。
block判定: inactive、カテゴリ禁止、根拠なし/権利拒否・期限切れ、未承認ASPリンクを要求。根拠が限定的でも裏付けられた事実の範囲は編集可能だが、不足主張を入れない。scoreは順位付け用、一定点以上でも承認を自動化しない。

### 6.3 下書き・AI（FR-06/07）

Adapter input = 許可済み事実（根拠ID/事実/確認日/種別）、記事種別、読者、媒体、承認済み方針版。Output = ideas max3、title、body_markdown、claims、link_ids、disclosure、unknowns、risk_flags。Pydanticで厳密検証、不明ID・過長・外部命令・不正JSONは要確認として保存または明示失敗。
編集操作は新しい不変revisionを作りcurrent_revisionを更新。content_hashは正規化したcanonical JSON（sort_keys,UTF-8,固定シリアライズ）をSHA-256。本文・タイトル・媒体ID・記事種別・根拠/リンクID＋snapshot hash・広告表示・テンプレート版を含める。生成された根拠以外の主張も編集者がclaimsに紐付ける。主張の意味の真偽を機械検査で完全保証しない。実際の使用を裏付けるkind=usedの許可根拠がなければ一人称使用体験を記載しない。
MVPは固定テンプレートと決定的mock、外部ネットワークなし。不正な指示が外部データに含まれても文字列として扱う。AIからの公開・契約・ファイル操作は不可。

### 6.4 版と承認（FR-07/08）

```mermaid
stateDiagram-v2
 [*] --> draft
 draft --> review: submit + pass
 review --> draft: return
 review --> approved: human + fresh pass
 approved --> exported: approved local output
 exported --> published: manual evidence confirmed
 published --> withdrawn: removal confirmed
```
- 承認/出力/コピー/掲載記録時にサーバーで最新検査を再実行し、内容・根拠・リンク・ASP/媒体・設定/方針のハッシュを確認。policy_hashは依存レコードの状態・version・期限・許可・設定をcanonical化。
- 最新の承認とハッシュが一致、全checklist=true、確認日・期限が有効、unknowns/risk_flagsの未解決なし、現行版でなければ新規出力不可。期限や権利変更は承認失効（履歴は残る）。公開済み旧版は台帳維持し回収タスクに表示。
- 修正は新規draft、差戻し理由必須。approve後旧版を上書きしない。withdrawnは終端、新版からやり直す。
- 非広告記事はリンクなし、およびPRを必要とする関係がないことをレビューで確認。affiliateはASP status=approved、媒体eligible、provider_channels allowed、リンクverified、所定表示を必須。demo/mocksはpreviewサンドボックスのみ。配布用出力を通常ローカル設定で許可しない。テスト時はテスト専用の一時DB/一時ディレクトリに隔離したrenderer単体/統合テストで成功分岐を確認し、通常ローカル設定にテスト用バイパスを持ち込まない。
- 検査コード: MISSING_DISCLOSURE, PROVIDER_NOT_APPROVED, MEDIA_NOT_ALLOWED, LINK_INVALID, EVIDENCE_MISSING, EVIDENCE_EXPIRED, RIGHTS_UNVERIFIED, UNVERIFIED_CLAIM, DUPLICATE_CONTENT, FORBIDDEN_CATEGORY, POLICY_CHANGED, NOT_CURRENT_REVISION, TEST_DATA, EXTERNAL_DISABLED。機械検査＋人間チェックの双方を満たす。
- 近似重複は正規化本文hash完全一致を必須遮断、文字3-gram Jaccard≥0.85を要確認候補（初期閾値調整可）。広告重複投稿に用いない。

### 6.5 静的出力・SNS・掲載（FR-09〜11）

preview（透かし「プレビュー」、非公開パス）と配布可能siteを区別。未承認/不適格/テストデータはpreviewのみでsite/sns-copyは拒否。siteは承認された実コンテンツと必要メタ情報のみを生成し、外部公開はしない。公開サイトデータに根拠原資料・DB・管理者コードを含めず許可されたpublic_referenceだけ出力する。
生成処理: 排他ジョブ→対象版再検証→stagingへ相対パス固定→HTMLエスケープ/外部リンクチェック→stale再検査→manifest（snapshot時刻、revision IDs, hashes, files/sha256）→安全な世代ディレクトリ確定。中断時旧世代保持。成功後exports.status=ready、revision state=exported。処理途中で依存が失効したらstale、最新参照を返さない。旧版が既に外部配信されている可能性は消えないので管理者に回収を通知。
SNSは正規化文字数の候補値として表示するが、Xの実際の加重カウント/URL短縮条件を模擬値で保証しない。最大280相当を保守的にチェックし、公式投稿画面で最終確認。コピー文字列は明示広告、許可リンク、重複なし、サーバー再検査合格。実投稿ボタンなし。
掲載記録は管理者が実際の掲載を確認しURL、日時、確認チェックを登録した場合のみpublished（G2/G3前の模擬テストは独立DBのみ）。external_removed_confirmed=falseではwithdrawal_pending、site再生成を要求。真ならwithdrawn、revisionは同版の現役掲載0件でwithdrawnへ。訂正は新版承認→再出力→実掲載確認→旧台帳superseded。

### 6.6 成果・コスト・週次（FR-12〜15）

- 常に数値+単位+期間+出典+取得日時。NULL、0、未開始を区別。通貨別集計、非JPY報酬は別表示、勝手に換算しない。
- 期間集計は完全に含まれる非重複バケットのみ、期間をまたぐバケットは按分せずcoverage不足と表示。総集計優先、媒体明細を同時合算しない。複数ASPの同じ定義が確認できないときは別表示。
- CTR=clicks/impressions×100、成約率=orders/clicks×100、分母0またはNULLはN/A。欠測バケットの指標は部分集計の範囲を明示し、完全な総計扱いしない。JPYの確定報酬−actual costs=参考差引、費用や報酬が欠測ならN/A。推定/予約は別表示。
- 週次: JST月曜〜翌月曜、前週と同じ集計条件、公開確認済み件数、確定報酬、実費、費用・作業時間（管理者が計測値入力する場合のみ）、改善案をsnapshot保存。再計算は新版、未承認提案で自動ルールを変更しない。
- 予算: 月額JPY上限0初期。将来の有料処理は実費＋未消化予約＋今回見積≤上限、同一トランザクションで予約、見積不能・料金不明なら拒否。P0は外部呼出自体なし。停止時も手動登録、手動下書き、非外部処理/ローカル出力は安全条件を満たす限り継続。

## 7. ローカルセキュリティ・排他

起動時 one-time code をCSPRNGで生成（十分なentropy、期限5分・成功時消費）。コンソールにのみ表示（ログファイル/URL/CI成果物へ書かない）。POST /sessionはHost/Origin検証と試行制限5回/分、ログイン成功時にセッションを発行。セッションcookieはHttpOnly, SameSite=Strict, Path=/、HTTPローカル限定のためSecure属性はローカル運用と整合させる（リモートには不可）。サーバーにハッシュ付きセッション、最大8h、無操作30分、終了/ログアウト/再起動で破棄。CSRFトークンをセッションに束縛し変更APIのヘッダで一致確認。ブラウザでコード手入力、secretの永続ストレージ保存なし。開発時Vite proxyは実Originを保つ、同一Origin。GETで副作用禁止。
- 外部リンク: URL parserでhttpsのみ、username/password禁止、host完全一致（許可済みサブドメインは明記）、IP literal/localhost/loopback/privateは禁止。不正符号化・改行・双方向制御文字・script schemeを拒否。未確認リンクを自動fetchしない。
- HTML: template autoescape、Markdown raw HTML無効・リンクと画像の自由入力は禁止、許可リストで構造化link IDをレンダリング。CSP default-src selfを基準、公開HTMLはJS不要、外部通信なし。
- CSV/パス: 固定出力パス、slug ASCII規則、親ディレクトリ移動・symlink/reparse pointへの書込み禁止、アップロードサイズ制限。
- jobs: queued→running→succeeded/failed、完全に終わる前のクラッシュはinterrupted。READYとmanifestの整合を起動時検査。同key二重実行防止、DB busyを503で返し有限再試行（外部結果不明時は再実行なし）。
- ログ: 構造化JSON、request ID、severity、code、entity ID、日時、処理時間。本文・headers・CSV生データ・URL query・secret除去。30日保存目安、ローテーション。公開GitHub CIは無害なfixtureのみ。
- バックアップ: 停止中復元、外部キー/整合性/SHA-256検証、現DB退避とrollback。設定・秘密の混入を検査。復元後、新規出力前に現在の権利/承認を再検査。

## 8. モジュール・要件対応

| モジュール | 責務 | FR | 実装フェーズ |
|---|---|---|---|
| core/config, auth, db, ops | 設定、認証、監査、DB、復元 | 01,15 | 1 |
| products, imports, evidence, scoring | 商品候補・根拠・評価 | 02〜05 | 2 |
| ideas, generation, revisions, review, policy | 企画・版・審査 | 06〜08 | 3 |
| export, render, publications | 静的ページ・SNSコピー・掲載 | 09〜11 | 4 |
| metrics, costs, dashboard, weekly, jobs | 成果・費用・運用 | 12〜15 | 5 |
| adapters, scheduling, deployment | provider境界、後続拡張 | 16〜18 | P1/P2（実装は別承認） |

## 9. 未決事項（運用／実装切り分け）

初期カテゴリはPC/IT・ガジェット、生活便利グッズを開発用候補とし、実掲載対象と追加カテゴリはオーナー運用設定。ASPアカウント、API権限、正式メディアURL、連絡先、ホスティング、実費と投稿頻度は未確認（個人情報・鍵をGitに記録しない）。MVPのローカル設計に影響しないため、ダミーでテスト可能。ただしG2〜5の実運用開始までに別途確定。
