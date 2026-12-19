# ローカル運用手順（Phase 6 RC）

## 前提
- Windows 11 x64、Git、PowerShell、uv、Node.js 24.24.0（npm 11.21.3検証環境）
- Python 3.14.11 は setup.ps1 が uv で準備。uv 0.13.15で検証。
- 外部ASP、AI API、投稿、課金、配信は無効。管理画面は127.0.0.1限定。
- GitHubの作業ブランチは試験版。mainへの統合はレビュー後。

## 初回（PowerShell）
```powershell
git clone -b work/mvp-phase-06-release https://github.com/ShijimiWORKs-sudo/shijimiworks-ShijimiWORKS-Affiliate-Hub.git
cd shijimiworks-ShijimiWORKS-Affiliate-Hub
.\scripts\setup.ps1
.\scripts\start.ps1
```
実行ポリシーでブロックされた場合はスクリプトを確認のうえ、組織やPCのルールに従う。起動ターミナルの1回限りコード（5分以内）を http://127.0.0.1:8000 に入力。コードを共有・保存しない。期限切れやログアウト後の再ログインはサーバー再起動で新コード取得。ログインコードの表示をログファイルにリダイレクトしない。
ASP・媒体・カテゴリを登録可能だが審査済み/掲載許可状態の有効化はできない。予算0円。非公開プレビューのみ可能。実公開機能はロック中。

## 停止
別のPowerShellで同じリポジトリを開き `.\scripts\stop.ps1`。起動ターミナルのCtrl+Cも利用可。停止ファイルによる要求のみで他のプロセスをkillしない。異常終了でserver.jsonが残った場合、実行プロセスが停止していることをOSで確認してから当該ファイルを削除する。安易に削除しない。

## DB・バックアップ
既定local-data/app.db。環境変数DATA_DIRを別のローカルディレクトリに指定可（先に明示設定、.envより優先）。クラウド同期フォルダやネットワークドライブ不可。
管理UI「バックアップ作成」、または `.\scripts\backup.ps1` を実行。local-data/backups/backup-ID/ に整合済みDBとSHA-256 manifestが出力される。
現段階は手動保管で、日1回およびmigration前に作成する。自動保持期限・定時実行は未実装。Phase 6では隔離した小規模DBの復元を測定。本番の容量・手動頻度に依存する。
復元は停止後に新規ディレクトリへ行い、既存DBを上書きしない。
```powershell
.\scripts\stop.ps1
.\scripts\restore.ps1 -Source '.\local-data\backups\backup-実際のID' -Destination '.\restored-data'
$env:DATA_DIR = (Resolve-Path '.\restored-data').Path
.\scripts\start.ps1
```
元のデータディレクトリは保全し、確認後に切り替える。バックアップはDB・監査履歴を含むため公開・共有・Git登録禁止。

## テストコマンド
```powershell
cd backend
uv sync --locked
uv run --locked ruff check .
uv run --locked mypy app
uv run --locked pytest -q
cd ../frontend
npm.cmd ci
npm.cmd run lint
npm.cmd run build
npm.cmd run test
```
試験環境には実秘密を設定しない。Windows専用ケースはWindowsのみ実行。環境変数DATA_DIR、APP_ENV、PORTに異なる運用値を残さず試験する。CIはLinux・Windowsマトリクス。起動時ログはコンソール限定、監査履歴はDBに記録。外部サービスは呼び出さない。

## Phase 2 商品リサーチ・候補管理
Phase 2ブランチ: `work/mvp-phase-02-products`。更新前にアプリを停止、バックアップしてからsetup.ps1を再実行。schema 0001のバックアップも復元でき、次回起動で0002へ移行する。旧版へ戻す場合は更新前バックアップを別ディレクトリへ復元する。
1. 管理メニュー「ASP・媒体・カテゴリ」でカテゴリ（必要に応じASP）を登録。
2. 「商品リサーチ」で候補を登録・検索・編集・無効化。ASP商品IDは登録後変更不可（根拠紐付け保護）。
3. 詳細で確認済みの事実、権利、確認日、期限、リンク、評価を入力。購入と使用を区別する。
4. CSVヘッダー（UTF-8/BOM/CP932）：provider_code,provider_product_id,title,category_slug,source_url,description,verified_at。provider_codeとIDは両方空欄で非ASP商品。日時はタイムゾーン付きISO8601。5MiB/5000行上限。プレビューで全エラーを修正してから確定。
5. 出典URLは既定の許可済みHTTPSホストのみ。メーカー等の出典を確認後、起動前にSOURCE_ALLOWED_HOSTSへ完全ホスト名をカンマ区切りで追加可能。リンク台帳はAmazon/楽天の指定ホストとテスト用demo/example.comのみ。リンクを開いたり取得したりしない。実掲載許可にはならない。

## Phase 3 コンテンツ・承認
ブランチ `work/mvp-phase-03-content`。停止・バックアップ後にsetup.ps1を再実行。0001/0002のバックアップも復元し0003へ移行できる。
1. 商品に確認済みの事実、権利、確認日、期限を登録。媒体を登録。期限が不明な根拠は審査不可。
2. コンテンツ・承認タブで商品、テンプレート版、読者、意図、媒体、記事種別を選択。企画生成→下書き、または手動で作成。mock/templateはネットワーク通信なし。テンプレート指示は版管理用メタデータであり実LLMプロンプトとして実行しない。
3. 根拠を選んで本文に追加（MVPでは根拠と一致する文のみ）。タイトル・広告表示・リンク・未確認事項を編集して新版を保存。旧版と比較可能。
4. 機械検査→審査提出→再検査→10項目目視確認→承認、または理由を記入し差戻す。承認取消は理由必須。
5. 有効な承認の非公開出力適格性を確認。配布・SNSコピー・投稿は不可。根拠/リンク/商品/設定/媒体等の変更、期限切れ、現行版の変更は出力を拒否。変更明細や失効を旧版履歴で確認し、新版を作成して再承認する。

## Phase 4 公開支援・掲載管理
`work/mvp-phase-04-publications`。停止・バックアップ後にsetup.ps1再実行。旧schema 0001/0002/0003から0004に移行。
- 公開支援・掲載タブでサイト名・公開/問い合わせ/プライバシー/広告案内URLを登録（HTTPS）。実公開承認ではない。
- 商品・下書きを選択しプレビュー生成。出力台帳から認証済みの非公開プレビューを開く。プレビューは透かし付きで、配布用index.htmlを作成しない。
- 出力はDATA_DIR/exportsの固定世代ディレクトリに保存し、manifestと各ファイルSHA-256を検査する。DBバックアップは出力ファイル自体を含まないため、復元後にプレビューを再生成する。配布・投稿をしない。
- G2/G3まで通常HTTPの配布用site・SNSコピー・新規掲載登録は拒否。テストは一時DB/ディレクトリに限定された内部サービスとrendererで確認。環境変数・UI・HTTPからテスト用許可を指定できない。
- 実掲載の取り下げは理由必須、未確認ならwithdrawal_pending、実削除確認後だけwithdrawn。失効は回収要確認フラグを表示し、外部削除を自動化しない。外部配信済みファイルの削除はオーナーが確認する。
- 承認状態（revisions.state）と配布/掲載状態（revision_delivery.state）は別管理。公開履歴を変えても人間レビューの記録を上書きしない。

## Phase 5 成果・改善
停止・バックアップ後setup.ps1再実行。0001〜0004バックアップから0005へ移行。成果・改善タブを利用。
- ASP・媒体を選択し開始日・終了日（除外）をJST日付で入力、通貨3文字・最小通貨単位（JPYは円、USDはセント）で確定報酬を手動登録する。空欄はNULL、0とは異なる。出典必須、負数補正は報酬だけ・理由必須。
- CSVヘッダ: provider_code,channel_id,period_start,period_end,currency,impressions,clicks,orders,approved_orders,commission_minor,source_ref,correction_reason。UTF-8/BOM/CP932、5MiB/5000行、プレビュー後確定。訂正は旧値・理由・明示確認が必須。既存期間との部分重複拒否。画面はプレビューを100件ずつ表示し、前後のページを確認してから確定する。
- ダッシュボード期間を設定。合計・明細を二重合算せず、非JPYを換算しない。部分期間・欠測はN/A/coverage不足と表示。費用欠測なら参考差引N/A。
- 実費、見積、予約、取消を手動記録。実費の出典必須。日別作業時間は合計1440分以内。費用・時間は記録がない場合N/A。
- 月曜を指定し週次レポート生成。前週と同条件で集計、再計算は新版。最新未審査版を理由付きで承認/却下。改善案の判断記録のみで設定・外部処理は自動変更しない。
- 月額上限0円・外部処理無効。停止中も手動、template、CSVは継続。モックの429/timeoutは最大3回、曖昧結果は再試行しない。失敗を台帳に記録する。予約の成功分岐は内部隔離mock試験のみ。
