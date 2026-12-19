# CHANGELOG

## 0.1.0 — Phase 1 foundation (work branch)
- Python/FastAPI/SQLAlchemy/Alembic/SQLiteのローカル基盤とReact/TypeScript管理UI。
- 認証、Origin/Host/CSRF検証、予算0・外部連携無効化、設定と登録台帳、監査。
- データベース初回migration、手動バックアップ、別ディレクトリ復元、異常ジョブ回復。
- Windows用起動・停止・setup・backup・restoreスクリプト及びLinux/Windows CI。14計画ケースの実装、ローカル結果はPHASE_01_TEST_RESULTS.md。
- Phase 2の業務データ（商品・根拠・CSV等）は未実装。

- Windows初回CIの起動・停止再起動失敗を修正し、Windows CI全14ケース合格、Linux CI適用13ケース合格。両OSのフロント3テスト・型検査・ビルド合格。run 50534305510。

## 0.2.0 — Phase 2 product research (work branch)
- 商品管理・検索・カテゴリ・版競合・論理無効化、手動候補評価、根拠/使用記録とリンク台帳。
- CSVのUTF-8/BOM/CP932、プレビュー、24h期限、5MiB/5000行、全件確定/rollback、重複排除。
- 0002_products migration、0001バックアップ互換、Phase 2管理UI、15ケース・回帰・追加旧DB復元テスト。
- 外部API/生成/課金/公開なし。生成・承認本体はPhase 3。
- CI run 50538289846: Windows 30 passed、Ubuntu 29 passed / Windows専用1 skipped、Vitest両OS4 passed、lint・型検査・build合格。026の承認失効はPhase 3で追加検証。

## 0.3.0 — Phase 3 content (work branch)
- オフラインmock/templateによる企画・下書き、プロンプトの不変版、商品・根拠・リンク紐付け。
- コンテンツの不変revisionと競合制御、機械検査（出典、体験、誇大、広告表示、権利期限、近似重複）。
- 10項目人間レビュー、差戻し、承認・取消、依存更新の原子的失効、最新policy/hash検査、非公開出力適格性。
- 0003_content migration、旧DBのバックアップ互換、編集・差分・レビューUI、030〜044と026追加テスト。
- 実AI/API、配布用renderer、SNSコピー、実掲載、課金は後続承認。
- CI run 50539770595: Windows 47 passed、Ubuntu 46 passed / Windows専用1 skipped、Vitest両OS6 passed、lint・型検査・build合格。042配布renderer・044実ブラウザ操作は後続検証。

## 0.4.0 — Phase 4 publications (work branch)
- 静的HTML/CSS、カテゴリ/記事/案内ページ、非公開プレビュー、manifestとSHA-256、世代別staging/出力台帳。
- 依存条件の最新再検査、失効/回収通知、排他・冪等性・失敗保持、安全パス・エスケープ。
- SNSコピーの保守的な長さ/重複/広告/承認検査、掲載確認・訂正・撤回の台帳と監査。通常HTTPはG2/G3まで配布・コピー・掲載登録を閉じる。
- 0004_publications migration、Phase 1〜3旧DBバックアップ互換、公開支援画面。
- 045〜058、042 renderer、044実ブラウザ用CIを追加。物理iPhone Safariは別途実機確認。
- 初回ブラウザCIの商品selectラベル問題を修正。CI run 50541163805: Windows 61 passed、Ubuntu 60 passed / Windows専用1 skipped、Vitest両OS6 passed、Chromium 044/052/054合格・WebKit iPhone 13 emulation合格、053実機保留。

## 0.5.0 — Phase 5 analytics (work branch)
- 成果手動入力とCSVプレビュー・確定、同値no-op、明示訂正・旧値保持、重複期間拒否。
- JST非重複期間集計、合計優先、通貨別、NULL/ゼロ・coverage・出典、CTR/成約率/参考差引。
- 実費/見積/予約/取消、作業時間、週次スナップショット・再計算新版・改善判断の記録。
- 隔離mock予約・予算境界、モック生成の有限retry・曖昧結果拒否・冪等性・失敗台帳。
- 0005_analytics migration、旧DB復元、成果/改善画面・ダッシュボード、059〜070、065実ブラウザ試験追加。
- 外部API・実課金・実公開・実投稿なし、設定自動変更なし。
- CI run 50542302936: Windows 74 passed、Ubuntu 73 passed / Windows専用1 skipped、Vitest両OS8 passed、065 Chromium・既存ブラウザ回帰合格。

## Phase 6 RC — 2026-12-20
- 071–079の横断・復旧・セキュリティ・ブラウザ性能・監査試験を追加。
- バックアップのパス転送拒否・時間上限、オフラインAPI契約型生成、CI証跡・Edge試験を追加。
- 導入・操作手順、実機確認手順とリリース判定を整備。実配布・外部連携は引き続き無効。
