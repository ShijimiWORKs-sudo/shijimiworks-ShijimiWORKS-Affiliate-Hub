# Phase 5 — 成果分析・改善支援 試験結果
2026-12-20 JST / work/mvp-phase-05-analytics
Phase 4最終コミット `585a71b09f67d8d278da66dc4cda848f8bf11917` から分岐。

| ケース | 判定 | 確認対象 |
|---|---|---|
| 059 | PASS | 手動/CSV同期間同値no-op、再確定、別期間登録 |
| 060 | PASS | 明示訂正・理由・期待ID、旧値保持、CSV訂正 |
| 061 | PASS | 部分重複409、ASP合計優先、JPY/USD別 |
| 062 | PASS | CTR5%、成約率10%、600円−100円＝500円 |
| 063 | PASS | NULL/0、負数補正根拠必須、費用欠測N/A |
| 064 | PASS | JST月曜境界、部分期間按分なし、coverage不足 |
| 065 | PASS（API・コンポーネント・実ブラウザ） | 期間、要確認、エラー、出典、空/欠測 |
| 066 | PASS | 週次新版・旧snapshot、手動作業時間30→75分、承認/却下、設定不変 |
| 067 | PASS | 予算0/見積不明拒否、実費25+予約75=100境界、並行予約1件のみ、実課金0 |
| 068 | PASS | 停止中のtemplate、CSV、手動成果、外部無効 |
| 069 | PASS | 429/timeout最大3回、曖昧結果1回、冪等・失敗台帳 |
| 070 | PASS | 改変API設定で実API/課金/公開有効化拒否、投稿不存在、実通信0 |

## 方針・制約
- 成果は手動または許可済み原資料のCSVのみ。API同期、実課金、実配布・実投稿は無効。予算成功経路は隔離mockのみ。
- 通貨の最小単位で保持し換算なし。ASPごとに率を表示、定義が異なるASPを無断合算しない。ASP totalがある場合は明細を除外し、期間をまたぐバケットは按分しない。媒体明細のみは登録された媒体の範囲で集計し、未登録媒体の完全性は推定しない。
- 改善判断は記録のみ、設定を自動変更しない。成果履歴・費用/作業・出力は最新100件表示、DBには全履歴を保持。CSVプレビューは100件ずつページ取得可能。
- 065は実ブラウザCIで追加確認済み。Phase 4の053物理iPhone Safari保留は変更なし。既存httpx非推奨警告は継続。

## ローカル回帰・再試験
- 059〜070の自動テスト12件合格。Phase 1〜4を含むpytest 73 passed, 1 skipped (Windows専用001), 1 warning。旧0004バックアップ移行テストも追加。
- Ruff PASS、mypy 14 source files PASS、TypeScript/Vite build PASS、Vitest 8 passed（065の空/欠測・出典/エラー表示2件追加）。
- 型注釈、HTTPException詳細型、ループ束縛を修正。CSV内期間重複、プレビューページ表示、旧DB移行を確認して回帰再実行。
## GitHub Actions 最終確認
対象実装コミット `2325128136a711f3e1fee0fdee99293a1de5e236`。
[CI run 50542302936](https://github.com/ShijimiWORKs-sudo/shijimiworks-ShijimiWORKS-Affiliate-Hub/actions/runs/50542302936)

| 項目 | Windows | Ubuntu |
|---|---|---|
| pytest全体 | 74 passed, 1 warning (61.05s) | 73 passed, 1 skipped (001), 1 warning (20.28s) |
| 059〜070 | 12 passed | 12 passed |
| Ruff/mypy | PASS/PASS | PASS/PASS |
| TypeScript/Vite build | PASS | PASS |
| Vitest | 8 passed | 8 passed |
| 日本語・空白パス setup/backup/restore | PASS | 対象外 |

| ブラウザジョブ（Ubuntu） | 結果 |
|---|---|
| 065 Chromium 空状態、期間、CTR/成約率/差引、出典、エラー、成果画面 | PASS |
| 044 Chromium 版編集・提出・差戻し・承認・取消・プレビュー回帰 | PASS |
| 052/054 Chromium 320/390/430/1280px回帰 | PASS |
| 053 WebKit iPhone 13エミュレーション回帰 | PASS（物理Safari実機は引き続き保留） |

3ジョブ全てsuccess。Phase 5計画12件全合格。実課金・外部API・実公開・投稿なし。
