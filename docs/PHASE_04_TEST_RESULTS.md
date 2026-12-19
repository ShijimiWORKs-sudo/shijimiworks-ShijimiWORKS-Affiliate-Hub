# Phase 4 — 公開支援・掲載管理 試験結果
2026-12-20 JST / work/mvp-phase-04-publications
Phase 3最終コミット `a1294b03c248d29fb6046c7941456fe512797bf2` から分岐。

| ケース | 結果 | 確認対象 |
|---|---|---|
| 045 | PASS | draft/review/旧版・未確認広告リンク・通常モード出力拒否、成果物なし |
| 046 | PASS | 隔離DBの適格非広告記事、全ページ、manifest・hash |
| 047 | PASS | 隔離renderer広告fixture、広告表示・正規リンク・日付・出典 |
| 048 | PASS | 設定不足/demo/通常モード拒否、非公開プレビュー |
| 049 | PASS | HTML/JSのエスケープ・パストラバーサル・symlink拒否 |
| 050 | PASS | 容量不足模擬・同key再実行・中断後再起動、旧世代保持・失敗台帳 |
| 051 | PASS | 出力途中の権利変更でstale、旧掲載回収要確認 |
| 052 | PASS | Chromium 320/390/430/1280px 遷移・広告表示・横スクロール |
| 053 | WebKitエミュレーションPASS・物理端末保留 | WebKit iPhone 13 emulation。物理iPhone Safariは未実施 |
| 054 | PASS | Chromium Tab/フォーカス/見出し/ナビ |
| 055 | PASS | SNS承認/長さ/重複/未承認広告、実投稿0 |
| 056 | PASS | 出力→未確認掲載拒否→確認済み掲載（隔離DB） |
| 057 | PASS | 新版訂正、旧掲載superseded、未確認取り下げ→確認済み |
| 058 | PASS | ファイルtree/manifest、DB/秘密/管理bundle/原資料不混入 |
| 042残 | PASS | 承認版の配布用renderer・通常HTTPの拒否 |
| 044残 | PASS | Chromiumによる編集・比較・提出・差戻し・承認・取消・プレビュー |

## 方針・制限
- 実公開、外部投稿、API課金なし。通常HTTPの配布、SNSコピー、新規掲載はG2/G3まで閉じる。出力/掲載の成功経路は独立DB/ディレクトリまたは純粋rendererでのみ検証。テスト許可はHTTP、環境変数、UIから指定不可。
- 047は架空の許可済みリンクを使った純粋renderer試験。ASP本番登録は行わない。広告原文・根拠原資料は出力しない。
- 052/053/054/044はGitHub Actionsの実ブラウザジョブで実行済み。物理iPhone Safariはユーザーの端末で別途確認が必要。
- バックアップはDBのみ。生成ファイルは再生成する。承認状態とは別にrevision_deliveryを記録。
- テスト環境の既存httpx非推奨警告は継続。

## ローカル最終回帰・修正
- pytest全体: 59 passed, 1 skipped (Windows専用001), 1 warning (21.74s)。Phase 4 API11件、042追加1件、旧0003バックアップ移行1件を追加。
- Ruff PASS、mypy 12 source files PASS、TypeScript/Vite build PASS、Vitest 6 passed。
- 未使用変数・Optional型を修正後、全回帰再実行。出力対象の安定順序・既存データ移行・配布状態表示を確認。

## CIで発見した問題・修正・再試験
初回 CI run 50540896635: Chromiumの商品selectのアクセシブル名を正確に取得できず044停止。商品・下書き・版比較selectに明示aria-labelを付与。静的候補を隔離HTTPサーバーで配信し、管理API 404も検証。045未確認リンク・050中断復旧試験を追加。最終ローカル60 passed / 1 skipped、Vitest6 passed、lint/mypy/build合格。

## GitHub Actions 最終確認
対象修正実装コミット `9dc0199267431c6c52afe989b3e3441cbceb0a49`。
[CI run 50541163805](https://github.com/ShijimiWORKs-sudo/shijimiworks-ShijimiWORKS-Affiliate-Hub/actions/runs/50541163805)

| 項目 | Windows | Ubuntu |
|---|---|---|
| pytest全体 | 61 passed, 1 warning (48.47s) | 60 passed, 1 skipped (001), 1 warning (14.16s) |
| Ruff / mypy | PASS / PASS | PASS / PASS |
| TypeScript/Vite build | PASS | PASS |
| Vitest | 6 passed | 6 passed |
| 日本語・空白パス setup/backup/restore | PASS | 対象外 |

| 実ブラウザジョブ（Ubuntu） | 結果 |
|---|---|
| 044 Chromium編集・版比較・提出・差戻し・承認・取消・プレビュー | PASS |
| 052 Chromium 320/390/430/1280px横スクロールなし、ページ遷移、広告表示・リンク | PASS (4幅) |
| 054 ChromiumキーボードTab/フォーカス/見出し/ナビ | PASS (4幅) |
| 053 WebKit iPhone 13エミュレーション 390px、静的ページの管理API 404 | PASS（物理iPhone実機ではない） |

3ジョブともsuccess。045〜058は13件合格、053は代替エミュレーション合格・物理Safari実機保留。042/044残項目は合格。非公開テストのみ、配布・実掲載・SNS投稿なし。
