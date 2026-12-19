# Phase 2 — 商品リサーチ・商品管理 試験結果

2026-12-20 JST / work/mvp-phase-02-products

Phase 1の最終コミット 531383046f25ee7426405cef0c1c92020a52a20e から分岐。mainおよびPhase 1ブランチは変更しない。

## 確認結果（Linuxローカル）

| ケース | 判定 | 確認対象 |
|---|---|---|
| 015 | PASS | 商品作成・詳細・版更新・検索 |
| 016 | PASS | ASP商品ID重複409、非ASPの別ID |
| 017 | PASS | 旧version409、無効化・履歴維持 |
| 018 | PASS | 日本語正規化検索、カテゴリ、空一覧、20件ページング |
| 019 | PASS | UTF-8/BOM/CP932、preview未登録 |
| 020 | PASS | ヘッダ、文字コード、引用符、空タイトル、重複、確定拒否 |
| 021 | PASS | 5MiB/5000行上限内、超過413、未登録 |
| 022 | PASS | 同一/正規化後同一CSV再実行、期限切れ409 |
| 023 | PASS | preview後重複、全件rollback |
| 024 | PASS | ID式入力拒否、危険ファイル名未使用、本文は文字列、CSV出力用安全化関数 |
| 025 | PASS | 所有・購入・使用・未使用を別管理 |
| 026 | PASS（Phase 2範囲） | 権利未確認・期限切れ・撤回、生成ゲート422。実承認・版の失効連携はPhase 3 |
| 027 | PASS | 5軸8点、評価理由、禁止カテゴリblock |
| 028 | PASS | HTTPS完全ホスト照合、偽ホスト、認証情報、IP、scheme/port拒否、通信なし |
| 029 | PASS | inactive生成ゲート422・監査、実生成なし |

- Phase 2計画15件: 15 passed（Phase 2実装範囲）
- Phase 1回帰13件合格、Windows専用001 skip。
- 追加テスト: Phase 1旧DBバックアップ復元・マイグレーション合格。
- 全pytest: 29 passed, 1 skipped, 1 warning (14.25s)。
- Ruff合格、mypy 10 source files 合格。TypeScript/Vite build合格。
- Vitest: 4 passed（既存3＋multipart/CSRF追加1）。
- Windows/Linux GitHub Actionsで別途再確認。

## 修正と再試験
初回Ruff: multipart Fileのデフォルト引数、import整形、テストの未使用変数等を修正。mypy: 検索バインドパラメータの型を明示して修正。初回15件合格後の見直しで、IP/ローカルホスト、CSV行位置、プレビュー失効、未来確認日時、HTTPサイズ制限、バックアップ旧schema対応、multipartフロント送信を追加・調整。最終回帰すべて適用ケース合格。
TestClientのhttpx非推奨警告はPhase 1から継続。実データ、APIキー、外部API、SNS投稿、課金、公開なし。

## 未実施・後続
Phase 3の実コンテンツ生成・既存承認の失効は未実装。Phase 2は生成可否ゲートのみ、適格商品でも生成処理を501で止める。026の承認失効はPhase 3の回帰試験で追加。ブラウザ実機目視、Reactコンポーネント独立テスト、性能測定と本番運用審査は後続。自動取得・公式API権限は未契約。管理者の手動登録・CSVのみ。
