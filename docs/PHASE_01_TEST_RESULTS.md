# Phase 1 基盤テスト結果（最終CI合格）

日付: 2026-12-20 JST（ユーザー基準） / ブランチ: work/mvp-phase-01-foundation

環境: Linux x86_64、CPython 3.14.11、uv 0.13.15、Node v24.24.0、npm 11.21.3、FastAPI 0.141.1、SQLAlchemy 2.0.59、Alembic 1.20.1、React 19.3.1、Vite 8.4.4。依存はuv.lock、package-lock.jsonに固定。Windows実機はこの実行環境に存在しない。Windows CIにて別途検証済み（後段参照）。

| ケース | 結果 | 確認内容・残作業 |
|---|---|---|
| 001 | 未実施 | Windows PowerShell・日本語空白パスsetup、Windows CI/実機用テスト作成済 |
| 002 | 合格 | migration再実行、FK、WAL、設定1件 |
| 003 | Linux合格 / Windows未確認 | 実プロセス2回の起動停止、health、DB保持、管理HTML |
| 004 | 部分合格 | 外部bind、ポート不正/競合で終了。Windowsのツール欠落シナリオ未実施 |
| 005 | 合格 | health以外のAPIは未認証拒否 |
| 006 | 合格 | コード誤り、期限、再使用、429、Cookie属性 |
| 007 | 合格 | CSRF/Origin/Hostの拒否、設定不変 |
| 008 | 合格 | セッション失効、ログアウト、再起動 |
| 009 | 合格 | 予算0固定、危険フラグ、未審査ASP、競合 |
| 010 | 合格 | 停止冪等、内部操作、監査 |
| 011 | 合格（Linux） | 実DBバックアップ、同キー二重防止、別ディレクトリ復元、整合 |
| 012 | 合格（Linux） | 破損manifest、schema違い、容量不足模擬で保全 |
| 013 | 合格 | 秘密値の反映防止、監査・Git除外 |
| 014 | 合格 | DBロック503、異常ジョブ再起動、再実行1件 |

バックエンド pytest: 13 passed, 1 skipped (001)、9.96秒。Windows固有部分が残る003・004は計画上の全受入条件を満たしたとはしない。その他の試験はこのLinux環境での判定。
フロントエンド Vitest: 3 passed。tsc + Vite build 成功。Ruff: 合格。mypy app: 9 source files、合格。

## 不具合/修正と再試験
- 最初のRuffでimport順・UTC表記・明示的check等を指摘。整形とエラー境界の注記・subprocess引数を修正。再検査合格。
- 最初のmypyで例外detail型、DB行Noneの型2件。型明記及び存在検査を修正。再検査合格。
- 初回pytest成功後、Alembic prependパス区切りの警告を確認。path_separator=osを追加し再試験成功。
- TestClientのhttpx利用にStarlette非推奨警告1件が残る。現在は正常動作。将来の更新時に互換性再検証（警告を握りつぶしていない）。

## 未実施・制約
ユーザーPCでの実機操作、ブラウザ目視、依存脆弱性監査、正式カバレッジ評価は後続確認。Windows CIでPowerShell・ツール欠落・起動停止を検証済み。P0のPhase 1は基盤のみ。外部API/SNS/課金/公開試験は未実装・未実施。定時バックアップ/世代管理も後続。実際のASP・媒体審査有効化は未実施。

## CI初回 (run 50534083611)
- Ubuntu: 全ジョブ合格。
- Windows: 13 passed / 1 failed（003 起動停止再起動）。001 Windows setupは合格。
- 003でプロセス終了コード1を確認。Windows標準出力の文字コードを候補原因として起動コード表示をASCII化、PowerShell子プロセスをUTF-8化。失敗時に秘密を含まない診断語と反復番号を表示するよう変更。原因は再CIで検証する。
- 004にWindowsのツールが見つからない場合の検証を追加。Linux再テスト13合格・1 skip、Ruff/mypy合格。Windows再CIで合格（以下）。

## 最終CI (run 50534305510)
対象コードコミット: 6a920df0907a82964bf2658c2f01466f0f06c35c
- [CI実行ログ](https://github.com/ShijimiWORKs-sudo/shijimiworks-ShijimiWORKS-Affiliate-Hub/actions/runs/50534305510)
- Windows job 155927586902: 14 passed, 1 warning in 29.74s。Ruff/mypy合格、Vite build、Vitest 3 passed、setup・backup・restore Windows追加ステップ成功。
- Ubuntu job 155927587237: 13 passed, 1 skipped, 1 warning in 8.54s。Ruff/mypy合格、Vite build、Vitest 3 passed。skipはWindows専用001。
- 両ジョブ conclusion=success。003の修正後再試験は合格。文字コード処理修正との因果はログから断定しないが再現していた失敗は解消。004のツール欠落ケースも含め全14ケースCI合格。
- ユーザー所有Windows PCでの動作確認は未実施。後続の実運用・外部API・セキュリティ全体の受入は未実施。残る警告はTestClientのhttpx非推奨1件。

| 最終判定 | 件数 |
|---|---:|
| Phase 1 計画 | 14 |
| Windows CI合格 | 14 |
| Windows CI失敗・skip | 0 |
| Linux CI合格 | 13 |
| Linux CI Windows専用skip | 1 |
| フロント追加テスト | 3/3（両OS） |

初回ローカル判定表は履歴として保持。最終判定は上記CI結果を正とする。
