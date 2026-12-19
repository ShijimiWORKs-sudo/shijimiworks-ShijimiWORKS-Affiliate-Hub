# Phase 6 総合試験・リリース判定

試験日：2026-12-20 JST。架空データ・隔離DBのみを使用。実投稿・広告配布・外部API・費用発生なし。

## ケース判定

| ID | 実施結果 | 判定 |
|---|---|---|
| 071 | API横断で商品→根拠→企画→下書き→承認→隔離site出力→模擬掲載→成果→週次。ソケット接続禁止下で成功。実ブラウザの商品・根拠、レビュー・プレビュー、週次画面も照合。ASP集計は記事別帰属を推測しない。 | 合格 |
| 072 | 未承認・根拠期限切れで配布拒否。根拠更新・新版再承認後のみ隔離出力成功、旧版拒否。 | 合格 |
| 073 | 1000件対象のページ・検索・カテゴリ、各warmup1+10回、nearest-rank p95全て2秒以下。 | 合格 |
| 074 | SHA-256、schema、バックアップ時刻、破損コピー拒否、新規復元・再ログイン、原本保全。ローカル小規模復元約0.095秒。 | 合格 |
| 075 | SQL文字列、Origin/CSRF、セッション固定、実ブラウザDOM XSS（HTML文字列の無害化、外部接続0）。 | 合格 |
| 076 | locked install、生成TS契約チェック、migration head、ruff/mypy、ESLint、tsc/build、Python/JS依存監査。 | 合格（最新版CI結果は下記） |
| 077 | Chromium、WebKitモバイルエミュレーション、Windows Edgeで代表画面・異常案内、証跡保存。 | 合格 |
| 078 | 10項目の省略拒否、差戻し、架空広告記事の広告・PR、日付、出典、商品リンクの表示とスクリーンショット確認。実素材の事実・権利等の人間目視は未実施。 | 保留 |
| 079 | DBロック時503・未変更、解除後成功、バックアップ失敗で既存世代保全、再起動時に中断ジョブ・監査確認。 | 合格 |
| 001–070 | Windows/Ubuntuのpytest、Vitest、Chromium/Edge/WebKit、PowerShellの全既存ケースを再実行。053エミュレーション成功、物理iPhone未実施。 | 69合格・1保留 |

**必須79件のうち77合格、2保留（053物理iPhone、078人間の実素材確認）。** 自動試験コードの件数とテスト計画のID数は別。分類：planned=79、passed=77、failed=0、blocked=2、skipped/not_run=0（ケース判定として保留をblockedに集約）。合格率=77/79=97.5%。自動ケースの環境依存skipは別集計。正式G1合格は保留。

## 再試験・定量記録

- 初回 [CI](https://github.com/ShijimiWORKs-sudo/shijimiworks-ShijimiWORKS-Affiliate-Hub/actions/runs/50543643186)：Windows Edgeで画面操作・測定は通過、試験用DB接続の終了漏れで一時フォルダ削除失敗。原因は sqlite3 接続のcontext managerが接続自体をcloseしないこと。closingで明示解放し、症状を解消。製品のDBとは別の隔離fixture。
- 修正後 [CI全5ジョブ成功](https://github.com/ShijimiWORKs-sudo/shijimiworks-ShijimiWORKS-Affiliate-Hub/actions/runs/50543937950)（コード commit c8977cbf8e69d77ba1843adebf6724956081cea2）。Windows 82/82、Ubuntu 81/82（001 Windows専用1件skip）。Vitest 各8/8、Windows PowerShell setup/backup/restore成功。044・065・052/054・053エミュレーション・071/073/075の実ブラウザ証跡を保存。
- ESLintゲートを追加したコード commit 1cc638ffc18f2718e60026d544d0c65382b74f16。ローカルでnpm ci、ESLintエラー・警告0、ビルド、Vitest 8件、npm audit 0件。最新 [CI全5ジョブ成功](https://github.com/ShijimiWORKs-sudo/shijimiworks-ShijimiWORKS-Affiliate-Hub/actions/runs/50544205390)。Windows 82/82、Ubuntu 81/82（Windows専用1skip）、両OS ESLintエラー・警告0、Vitest各8/8、依存監査0件、Chromium/WebKit/Edge成功。
- 初回セッション固定試験のcookie domain不一致によるテスト例外、型生成のmypy型エラーも本登録前に修正・再試験成功。
- Python/JS監査：既知の脆弱性0件（監査時点のDBに基づく）。Ruff/mypy、lock導入、migration head 0005_analytics、生成TypeScript契約の差分なし。契約型はOpenAPIの入力スキーマ等を生成し、全レスポンスを完全型付けするものではない。
- 行カバレッジ（修正後CI）：app全体87%、products 92%、content 97%、publications 90%、analytics 94%、backup 87%、security 98%、offline_jobs 95%。domain/services 80%目標達成。全重要分岐の網羅保証・第三者侵入試験ではない。

### 073 性能再試験（最新版CI、DB 417792 bytes、対象全1000件、別途2件の試験商品あり）

| ブラウザ/環境 | ページp95 | 検索p95 | フィルタp95 |
|---|---:|---:|---:|
| Ubuntu Linux 7.0.0-1021-aws x64 Chromium 151.0.7922.34 | 0.050秒 | 0.014秒 | 0.018秒 |
| Windows Server 2025 / Edge 159.0.4402.72 | 0.063秒 | 0.017秒 | 0.026秒 |

RTO 2時間・RPO 24時間は小規模試験内で達成。運用では日次保管と、実データ量・別媒体障害を想定した復旧リハーサルが必要。負荷試験はローカル単一利用・商品一覧操作の計測であり、多人数同時アクセスや本番規模の保証ではない。

### 証跡
- [Ubuntuブラウザ画像・実機用静的fixture](https://github.com/ShijimiWORKs-sudo/shijimiworks-ShijimiWORKS-Affiliate-Hub/actions/runs/50544205390/artifacts/17331729468)
- [Windows Edge画像](https://github.com/ShijimiWORKs-sudo/shijimiworks-ShijimiWORKS-Affiliate-Hub/actions/runs/50544205390/artifacts/17331973429)
- 画像・静的データは架空のみ。修正後CIから取得した静的fixtureのmanifest 9ファイルのSHA-256一致、内部認証情報・DB・非公開根拠を含まないことも確認した。GitHub artifactには有効期限があるため、必要ならCI再実行で取得。

## リリース判定・残課題

**RC（候補）として作業ブランチ保存、正式G1リリースは保留。** 053は物理iPhone Safari（エミュレーションで代替不可）、078は所有者による素材・広告・体験・権利・出典・リンク等の実物レビューと明示承認が必要。WindowsはCIランナーでの試験であり、オーナーのWindows 11実PCでの導入確認も推奨する。G2/G3以降（規約/権限/API/費用/実配布）は従来通りOFF。外部サービス検証080–085は今回対象外。main統合、公開リリース、実配信、課金を行わない。

- [インストール・実機試験手順](INSTALLATION.md)
- [操作マニュアル](USER_MANUAL.md)
- [テスト計画](TEST_PLAN.md)
