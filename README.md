# ShijimiWORKS Affiliate Hub

日本国内向けの個人運営アフィリエイト支援システム。商品候補、根拠のあるコンテンツ作成、承認、公開用出力、成果分析、週次改善を一元管理します。

## 開発状況

**Phase 1 基盤実装・ローカル試験済み（2026-12-20）**。作業ブランチで開発中。Windows専用試験は未実施、外部API・SNS投稿・公開サイト・課金処理は未実装です。

## ドキュメント

- [要件定義書 v1.1](docs/REQUIREMENTS.md)：目的、対象範囲、機能、非機能、画面、データ、規約、受入基準
- [開発指示書 v1.1](docs/DEVELOPMENT_INSTRUCTIONS.md)：Codex用実装方針、工程、テスト、公開・運用ゲート
- [技術構成書 v1.0](docs/ARCHITECTURE.md)：採用技術、モジュール、インフラ、セキュリティ、費用
- [詳細設計書 v1.0](docs/DETAILED_DESIGN.md)：画面、DB、API、状態遷移、業務処理
- [テスト計画書 v1.0](docs/TEST_PLAN.md)：MVP必須79件・後続6件、要件対応表、合格基準

- [ローカル運用手順](docs/OPERATIONS.md)
- [Phase 1 テスト結果](docs/PHASE_01_TEST_RESULTS.md)
- [変更履歴](docs/CHANGELOG.md)

## 初期開発方針

- Codexで段階的に開発し、ローカル・モックを優先。
- Amazon・楽天等のASP、独自Webメディア・Xは初期候補。利用権限・条件の確認と承認後に接続します。
- AIによる下書きは人間の承認を必須とし、根拠のない体験談や広告表示のない出力を禁止します。
- 公式に許可されたデータ・リンクを使用し、外部費用や公開操作は承認を得てから実施します。
- 本リポジトリは公開のため、APIキー、個人情報、実注文記録、非公開運用データを保存しません。

## 次のステップ

1. ✅ 要件定義・開発指示書の初版承認
2. ✅ Phase 0：技術構成・詳細設計・テスト計画を文書化
3. Phase 1：ローカル基盤実装、Linux 13合格・Windows専用1未実施（Windows固有条件は別途確認）
4. Windows受入とPhase 1レビュー後、Phase 2へ

Windowsの起動手順は [OPERATIONS.md](docs/OPERATIONS.md) を参照。外部サービスの実接続を行わないでください。
