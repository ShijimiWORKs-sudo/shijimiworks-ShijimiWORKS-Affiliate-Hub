# ShijimiWORKS Affiliate Hub — 技術構成書・アーキテクチャ設計

| 項目 | 内容 |
|---|---|
| 文書ID | SAH-ARC-001 |
| 版 | 1.0（Phase 0 技術選定確定） |
| 作成日 | 2026-12-20 JST |
| 関連 | [要件定義](REQUIREMENTS.md) / [開発指示](DEVELOPMENT_INSTRUCTIONS.md) / [詳細設計](DETAILED_DESIGN.md) / [テスト計画](TEST_PLAN.md) |

## 1. 決定事項と範囲

オーナーは初版要件・Phase 0の進行を承認。ここで開発用の技術構成を確定する。個人運営を前提に、運用負荷・初期費用・機密データの保護を優先して **ローカルファーストのモジュラーモノリス + 静的公開メディア** を採用する。MVPの対象はFR-01〜15。FR-16〜18は境界インターフェースまでで、実接続は後続ゲート。外部契約、ASP審査、公開、課金の承認を意味しない。

## 2. 採用技術

| 領域 | 採用 | 理由・制約 |
|---|---|---|
| OS | Windows 11 x64（開発・管理の基準） | Windows 10等は別途互換確認。Linux CIも用意。実機OS/空き容量は未確認。 |
| Python | CPython 3.14.x | サポート中の安定系列、通常GILビルド。3.15への追随はしない。 |
| Python依存管理 | uv / pyproject.toml / uv.lock | Windows/Linux同一解決、再現性、仮想環境。 |
| API | FastAPI 0.x + Pydantic 2.x + Uvicorn | 型付きOpenAPIと入力検証。FastAPIは実際に解決した版を固定。 |
| ORM/マイグレーション | SQLAlchemy 2.0.x / Alembic 1.x | DB移行・トランザクション。同期処理から開始。 |
| DB | Python同梱SQLite 3.x | 外部DB契約不要、単独利用。実際のSQLite版を記録。FK有効、ローカルディスク。 |
| JS環境 | Node.js 24.x LTS、npm | 保守中LTS、ViteのNode要件を満たす。 |
| 管理UI | React 19.x、TypeScript 5.9.x、Vite 8.x | SPA、型検査、静的ビルド。React Router 7.x for client routing（data routersの軽量利用）。 |
| UI/スタイル | CSS Modules + CSS variables、標準HTML | 最小依存、可読性、レスポンシブ。フォームは標準要素中心。 |
| APIクライアント | fetch、openapi-typescript（型生成） | 独自クライアントを薄く保ち、タイムアウトとエラー統一。 |
| 公開生成 | Jinja2 3.x + Markdown-it-py 4.x（HTML無効） | サーバーで生成する静的HTML。任意HTML/リンクを本文から受理しない。 |
| CSV | Python csv / Decimal / hashlib | 追加サービス不要。UTF-8 BOM/CP932の明示選択、検証、重複排除。 |
| AI | TemplateProvider、MockProvider（既定） | 外部実API契約なしでテストできる。OpenAI API adapterはP1候補・未有効化。 |
| 背景処理 | 同一プロセス、単一ワーカー、SQLiteジョブ台帳 | Celery/Redis等不要。P0の長処理は排他/回復可能な手動実行。 |
| 品質 | pytest + pytest-cov、httpx TestClient、Ruff、mypy、Vitest + Testing Library、ESLint、tsc、Playwright Test | 単体、結合、UI、E2E、Lint、型検査、ビルド。 |
| CI / Git | GitHub Actions / Git | Linux常時、Windows必須リリース検証。実APIキー不要。 |
| 公開先 | 静的ファイル（ホスティング未契約） | 公開先はG2判断。管理画面/APIを公開しない。 |

**版固定ルール:** 上記の採用系列・構成を確定する。現在はアプリ未実装なので、個別パッチ・全推移依存の互換性を実測済みとはしない。Phase 1の初回セットアップで公式リリース・ライセンス・脆弱性・対応Windowsホイールを確認し、CPython/Node/uv/npmの実際のパッチを .python-version、.node-version、ツール版台帳に固定。pyproject.toml のFastAPI等直接依存を解決済み互換版へ固定しuv.lockをコミット、frontend/package-lock.jsonをコミットする。npm ci / uv sync --locked をCIとローカルに統一。未対応の場合はADRを追加し、採用系列変更はオーナーに報告する（黙って最新版やEOL版へ変更しない）。

### 2.1 採用しない構成

- Docker/WSL必須化、Kubernetes、Redis、常時稼働クラウドDB: 単独運用には導入・維持負荷が大きい。
- Next.js等のSSR: 管理SPAと公開静的サイトを分離できれば不要。
- 直接スクレイピング・非公式X API・ブラウザ自動投稿: 規約・アカウントリスクから対象外。
- 無人自動承認、AIによる外部操作、公開本番データのテスト利用: 禁止。
- PostgreSQL、認証付きリモート管理はP2。必要性・運用費・セキュリティ確認後に切替。

## 3. 論理・物理構成

```mermaid
flowchart LR
    A[ローカル管理者] --> B[React 管理画面]
    B -->|同一オリジン API| C[FastAPI / Uvicorn]
    subgraph LOCAL[Windows ローカル環境]
      B
      C --> D[商品・根拠 / 企画・審査 / 成果・設定]
      D --> E[(SQLite)]
      D --> F[Template / Mock AI]
      D --> G[静的ファイル生成器]
      D --> H[監査・バックアップ]
      G --> I[ローカル承認済み出力]
    end
    I -. G2 別途承認・手動配信 .-> J[公開静的Web]
    B -. 承認済みコピー・手動 .-> K[X]
    C -. G4 別途承認・P1 .-> L[公式ASP / AI API]
```

- 開発: Vite 127.0.0.1:5173、API 127.0.0.1:8000、Vite proxy が /api に転送。ポート競合時は停止して設定を案内、自動で外部待受しない。
- 通常ローカル運用: FastAPIが frontend/dist を配信し、同じ127.0.0.1:8000でUIとAPI。公開用ビルドは別ディレクトリへ出力。
- APIは localhost限定。同一オリジンのみ、Host許可リスト・Origin/CSRF検証・ローカルセッション必須。ローカルマルウェアや同じOSユーザーからの完全な防御は保証しない。詳細設計参照。
- ASP/AI接続なしでも有用な独自記事を作成し、リンクなしの記事をプレビューできる。未承認ASPの広告リンクを有効にしない。
- 実際の静的サイト公開、外向き配信、スマホからの管理画面接続はMVP対象外。スマホ表示はE2Eエミュレーション及び公開候補の非機密静的ページを実機で確認（許可済み転送方法）。
- 管理画面の実データはPC内に保存、公開サイトの assets/HTMLに最低限の許可済み商品情報のみ存在。公開サーバーにDBや設定を配置しない。

## 4. ディレクトリ・責務

```text
backend/
  pyproject.toml / uv.lock / .python-version
  app/
    main.py             # App factory、設定・router登録
    core/               # config, auth, errors, logging, clock
    api/v1/             # HTTP変換・スキーマ
    domain/             # 状態遷移、評価、公開可否ルール、集計
    services/           # ユースケース、トランザクション境界
    repositories/       # 抽象/ORM実装
    models/             # ORMテーブル
    adapters/           # template/mock、将来外部API
  migrations/
  tests/{unit,integration,contract}
frontend/
  package.json / package-lock.json / .node-version
  src/{api,components,pages,routes,styles,types}
  tests/{unit,component,e2e}
public_site/{templates,assets}
scripts/{setup,start,stop,backup,restore}.ps1
fixtures/               # 架空商品のみ
docs/
local-data/             # DB、バックアップ、ログ、生成物（Git対象外）
.github/workflows/ci.yml
```
依存方向: UI → API → application service → domain / repository interface、adapter/ORMはinterfaceを実装。domainはFastAPI/DBに依存しない。日時と外部呼出はDI、テストで固定時計とmockに交換可能。設定による本番/テスト混在は禁止。

## 5. ストレージ・整合性

SQLiteはローカルSSD等、ネットワークドライブ/クラウド同期フォルダでの使用は避ける。全接続でforeign_keys=ON、busy_timeout=5000ms、WAL設定を初期化時検証。1 API workerを既定とし、長いDBトランザクション中に外部通信を行わない。書込みの競合はversion比較または条件付きUPDATE、DB制約で拒否。uniqueキーとidempotency、原子的なbatch importを採用。外部公開物の再生成は新しい版ディレクトリにステージし、検証後に参照を切替（異常時は旧出力を保持）。DBとファイルをまたぐ状態はジョブ台帳とmanifestで照合。

日時UTC、JST期間は半開区間。金額は通貨と整数最小単位。SQLite/PostgreSQL移行時に浮動小数点・日時・照合順序・NULL unique・外部キーを再検証し、DBのみを差し替えられる構造を維持する。

## 6. セキュリティと運用境界

- 起動時ランダムなローカルセッション資格情報を使う。シークレットは画面URL/ログ/Gitに出さない。UI操作にはセッション、変更APIにはCSRFとOrigin確認。ログインを除く各APIは認証必須（healthは最小応答）。
- Host許可: 127.0.0.1:8000 と開発時127.0.0.1:5173に限定し、プロキシ信頼を設定しない。ヘッダ偽装だけではセッションを発行しない。CORS全開放禁止。
- DB・バックアップ・ログは現在ユーザーのアクセス権限で保護。OS暗号化を推奨。金額・注文・個人情報の原データを書かない。
- AI出力は非信頼入力。サニタイズ、schema、根拠チェック、独立した人間承認。リンクはシステムがIDから生成、許可スキームと完全ホスト照合。
- 課金/外部実接続/公開は初期false、予算有効上限0円。どの設定を変更してもP0には実API/外部公開経路が存在しない。
- 環境変数、.env、DB、logs、出力、秘密キー、原資料を.gitignore。GitHub Actions 権限はcontents:readを基本、外部投稿なし。PRの非信頼コードに秘密を渡さない。
- 監査ログはactor ID、操作、対象ID、前後の状態、request ID、UTC、結果コード。本文・URLクエリ・認証ヘッダ・トークンは記録しない。

## 7. 設定基準

| 変数 | 既定 | 効力 |
|---|---|---|
| APP_ENV | local | testは一時DBのみ |
| HOST / PORT | 127.0.0.1 / 8000 | 変更時もループバックに制限 |
| UI_ORIGIN | http://127.0.0.1:8000 | dev時のみ5173 |
| TIMEZONE | Asia/Tokyo | 表示/期間区切り |
| DATA_DIR | local-data（絶対解決） | リポジトリ外も指定可、公開除外 |
| DATABASE_URL | sqlite DB in DATA_DIR | 絶対パスを構築 |
| AI_PROVIDER | mock | templateも可 |
| EXTERNAL_INTEGRATIONS_ENABLED | false | P0ではtrueを拒否 |
| PAID_CALLS_ENABLED | false | P0ではtrueを拒否 |
| PUBLISH_ENABLED | false | 外部公開フラグ、P0は不可。ローカル出力とは別 |
| MONTHLY_BUDGET_JPY | 0 | 承認された場合のみ変更 |
| LOG_LEVEL | INFO | DEBUGでも機密は出さない |

ポリシー設定は DB（ASP・媒体・カテゴリ等）、安全境界は環境とアプリの双方で制御。停止フラグが安全制御を緩めることはない。

## 8. 運用・環境・費用

### 8.1 Phase 1で用意する環境手順（現時点では未作成、コマンド案）
前提: Windows x64、Git、CPython 3.14.x、uv、Node 24 LTS、npm、ブラウザ。推奨 RAM 8GB以上・空きディスク10GB以上（設計目安、実測なし）。

```powershell
git clone https://github.com/ShijimiWORKs-sudo/shijimiworks-ShijimiWORKS-Affiliate-Hub.git
Set-Location shijimiworks-ShijimiWORKS-Affiliate-Hub
# Phase 1 で作成するファイル・スクリプト
# powershell -File .\scripts\setup.ps1
# powershell -File .\scripts\start.ps1
# powershell -File .\scripts\stop.ps1
```
setupでは版の確認、依存のlockedインストール、.env初回生成、DB migration、サンプルは明示オプションのみ。停止は自身のプロセスのみ。実機パス/OSはPhase 1で確認。アプリが存在するまでは実行手順を完成済みとみなさない。

### 8.2 費用の決定

| 項目 | MVP想定（円） | 根拠 |
|---|---:|---|
| Python/Node/OSSライブラリ | 0 | OSSを選択しライセンス確認 |
| ローカルDB/Mock AI | 0 | 契約不要 |
| GitHubリポジトリ/CI | 0を目標 | 現契約・使用枠・設定で確認。課金runner不可 |
| ドメイン/ホスティング | 0（未契約） | G2で料金確認 |
| 実AI/ASP/X API | 0（未使用） | G4で見積・承認 |
| **追加サービス費** | **0を開発目標** | 電気・既存PC・通信・Codex既存契約費は別。実請求保証ではない。 |

従来の初期/月額それぞれ3,000円は運用上限候補、実行時上限0円を維持。料金・外部契約が必要な時点で再見積をし、承認なしに増額しない。

### 8.3 バックアップ
1日1回および変更前にSQLite backup API利用、DB以外の必要資料はmanifest（サイズ、SHA-256、schema version、UTC）でまとめる。直近7日分、週次4世代をローカルで保持する初期方針。復元は新規ディレクトリに展開しintegrity_checkと外部キー、件数、刊行版を確認後、明示操作で切替。ネットワーク転送・クラウド同期なし。RPO 24h/RTO 2h目標は実測して判定。

## 9. ADR（設計判断履歴）

| ID | 決定 | 代替・再評価条件 |
|---|---|---|
| ADR-01 | ローカル、モジュラーモノリス | 遠隔利用/複数作業者が必要ならクラウド再設計 |
| ADR-02 | SQLite、将来PostgreSQL対応 | 書込み集中・運用規模拡大時に計測して移行 |
| ADR-03 | React SPA / Jinja静的サイト | 公開サイトのサーバー機能が必要なら別設計 |
| ADR-04 | AIモック/テンプレート優先 | G4承認後だけ実API |
| ADR-05 | 版固定＋手承認 | 自動化拡大でも無人承認しない |
| ADR-06 | uv/npmロックとCI | 互換性に問題が出た場合のみ記録して変更 |
| ADR-07 | ローカル同一Originセッション | リモート化時HTTPS・認証・RBAC等再設計 |

## 10. 公式技術資料（2026-12-20確認）

- [Python support matrix](https://devguide.python.org/versions/)
- [Node.js release schedule](https://nodejs.org/en/about/previous-releases)
- [React versions](https://react.dev/versions)
- [Vite prerequisites](https://vite.dev/guide/) / [Vite 8 migration](https://vite.dev/guide/migration.html)
- [FastAPI version pinning](https://fastapi.tiangolo.com/deployment/versions/)
- [SQLAlchemy SQLite dialect](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html)
- [uv locking/syncing](https://docs.astral.sh/uv/concepts/projects/sync/)
- [Playwright test](https://playwright.dev/docs/intro)

公式ページでサポート系列・選定根拠を確認。個別組合せの依存解決、ライセンス監査、Windows実機検証はPhase 1の作業であり、現時点で合格とはしていない。
