# CHANGELOG

## 0.1.0 — Phase 1 foundation (work branch)
- Python/FastAPI/SQLAlchemy/Alembic/SQLiteのローカル基盤とReact/TypeScript管理UI。
- 認証、Origin/Host/CSRF検証、予算0・外部連携無効化、設定と登録台帳、監査。
- データベース初回migration、手動バックアップ、別ディレクトリ復元、異常ジョブ回復。
- Windows用起動・停止・setup・backup・restoreスクリプト及びLinux/Windows CI。14計画ケースの実装、ローカル結果はPHASE_01_TEST_RESULTS.md。
- Phase 2の業務データ（商品・根拠・CSV等）は未実装。

- Windows初回CIの起動・停止再起動失敗を修正し、Windows CI全14ケース合格、Linux CI適用13ケース合格。両OSのフロント3テスト・型検査・ビルド合格。run 50534305510。
