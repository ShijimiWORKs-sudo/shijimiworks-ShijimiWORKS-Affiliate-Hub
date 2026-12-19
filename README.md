# ShijimiWORKS Affiliate Hub

日本国内向けの個人運営アフィリエイト支援システム。商品候補、根拠のあるコンテンツ作成、承認、公開用出力、成果分析、週次改善を一元管理します。

## 開発状況

**Phase 4 公開支援・掲載管理（2026-12-20）**。非公開プレビュー、静的サイトrenderer、出力・掲載台帳、訂正・取り下げ、SNSコピー検査を実装。Windows/UbuntuおよびChromium/WebKit CI成功。042/044残項目合格、053はiPhoneエミュレーション合格・物理端末保留。配布・実掲載・SNSコピーの通常HTTP操作はG2/G3承認まで無効。

## ドキュメント

- [要件定義書 v1.1](docs/REQUIREMENTS.md)：目的、対象範囲、機能、非機能、画面、データ、規約、受入基準
- [開発指示書 v1.1](docs/DEVELOPMENT_INSTRUCTIONS.md)：Codex用実装方針、工程、テスト、公開・運用ゲート
- [技術構成書 v1.0](docs/ARCHITECTURE.md)：採用技術、モジュール、インフラ、セキュリティ、費用
- [詳細設計書 v1.0](docs/DETAILED_DESIGN.md)：画面、DB、API、状態遷移、業務処理
- [テスト計画書 v1.0](docs/TEST_PLAN.md)：MVP必須79件・後続6件、要件対応表、合格基準

- [ローカル運用手順](docs/OPERATIONS.md)
- [Phase 4 テスト結果](docs/PHASE_04_TEST_RESULTS.md)
- [Phase 3 テスト結果](docs/PHASE_03_TEST_RESULTS.md)
- [Phase 2 テスト結果](docs/PHASE_02_TEST_RESULTS.md)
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
3. ✅ Phase 1：基盤構築、Windows CI 14/14合格、Linux CI 13/13適用ケース合格
4. Phase 2：商品管理・CSV・根拠・評価実装、Phase 2範囲15ケース合格、Windows/Linux CI成功（026の残項目はPhase 3で検証）
5. Phase 3：コンテンツ生成・版管理・人間レビュー・承認失効、030〜044と026残項目の検証
6. Phase 4：公開支援・掲載管理、045〜058・042/044追加検証
7. オーナーのPCでの確認・レビュー後、Phase 5へ

Windowsの起動手順は [OPERATIONS.md](docs/OPERATIONS.md) を参照。外部サービスの実接続を行わないでください。
