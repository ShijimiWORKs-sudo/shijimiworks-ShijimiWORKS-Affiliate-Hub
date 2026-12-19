# Phase 3 — コンテンツ生成・編集・承認 試験結果
2026-12-20 JST / work/mvp-phase-03-content
Phase 2最終コミット `301ab3623abb37e700b2e31113fde90c3790c808` から分岐。main・Phase 1/2は変更しない。

| ケース | Phase 3実装範囲 | 確認対象 |
|---|---|---|
| 030 | PASS | mock企画1〜3、根拠ID、プロンプト版、下書き |
| 031 | PASS | template切替・手動案・審査 |
| 032 | PASS | 4案、不正JSON、未知ID、過長出力・本文の拒否 |
| 033 | PASS | 命令注入と秘密参照、外部通信なし、承認不可 |
| 034 | PASS | 未使用体験、根拠なし・誇大表現の拒否 |
| 035 | PASS | v1承認の履歴不変、新版draft、旧/新版出力拒否 |
| 036 | PASS | 並行編集201/409、版番号重複なし |
| 037 | PASS | 広告表示なし、検査・提出・承認・出力拒否 |
| 038 | PASS | ASP pending/suspended、媒体blocked、出力拒否 |
| 039 | PASS | リンク期限切れ・根拠期限不明、出力拒否 (026で権利失効) |
| 040 | PASS | 検査後policy変更、承認409 |
| 041 | PASS | 未解決unknown/risk、チェック不足、差戻し理由なし拒否 |
| 042 | PASS（Phase 3範囲） | 人間承認、hash一致、非公開出力適格性のみ |
| 043 | PASS | 完全一致・3-gram近似0.85以上を阻止 |
| 044 | PASS（自動試験範囲） | 編集・提出・差戻し・取消と履歴API、UIの差分・警告・操作表示のコンポーネントテスト |
| 026 残項目 | PASS | 承認済み版の権利拒否・撤回・期限切れ、権利を戻しても旧承認復活なし、履歴保持 |

## 実装上の判断・残事項
- 実AIは呼び出さず、決定的mock/templateアダプター。プロンプトは版登録・選択とメタデータ保持のみ。外部AIの実行・公開配布は禁止。
- 事実の意味的検証は完全ではない。MVPは本文の各行を根拠文と照合する保守的制限と人間の10項目チェック。根拠のない主張は拒否する。
- ASP承認済み・媒体eligible・allowedは既存の運用ゲートで登録不可。テストデータを含む配布用出力・SNSコピーはPhase 4。042は承認済み版の非公開出力適格性の成功/拒否を確認。
- 044のコンポーネント静的レンダリング試験とAPI統合試験は実施。実ブラウザ操作・所有者PCでの目視は未実施。
- バックアップschema 0001/0002/0003対応。既存のTestClient httpx非推奨警告は継続。
- 外部API・SNS投稿・課金・実データ・公開配布なし。

## ローカル最終回帰・修正
- 030〜044 + 026残項目: 16/16自動テスト合格。
- pytest全体: 46 passed, 1 skipped (Windows専用001), 1 warning (18.39s)。Phase 1/2回帰とPhase 1/2旧DB移行を含む。
- Ruff PASS、mypy 11 source files PASS、TypeScript/Vite build PASS、Vitest 6 passed (044の表示・差分2件追加)。
- Ruffの正規表現定数・未使用変数、mypyのOptionalと集合型を修正。取消理由の保存、期限切れの時刻のみ変化する検証、旧DB移行、過長本文・未知参照の試験を追加し再検証。
## GitHub Actions 最終確認
対象実装コミット `f44bc8bec89feec5063dd21ddced26efa1f8b1f4`。
[CI run 50539770595](https://github.com/ShijimiWORKs-sudo/shijimiworks-ShijimiWORKS-Affiliate-Hub/actions/runs/50539770595)

| 項目 | Windows | Ubuntu |
|---|---|---|
| pytest全体 | 47 passed, 1 warning (40.87s) | 46 passed, 1 skipped, 1 warning (14.91s) |
| Phase 3 030〜044 + 026残項目 | 16 passed | 16 passed |
| Ruff / mypy | PASS / PASS | PASS / PASS |
| TypeScript/Vite build | PASS | PASS |
| Vitest | 6 passed | 6 passed |
| 日本語・空白パス setup/backup/restore | PASS | 対象外 |

両ジョブ success。テストの計画上、042の配布rendererはPhase 4、044の実ブラウザ操作確認は環境制約により保留。その他Phase 3のAPI・自動試験範囲は合格。
