# インストール・更新手順（Phase 6 RC）

## Windows 11（64bit）
1. Git、PowerShell、uv、Node.js 24.24.0 を準備し、各バージョンを確認する。Python 3.14.11 は setup が uv で導入する。
2. PowerShellで次を実行（既存フォルダの場合はcloneし直さず、先に停止・バックアップ）。
```powershell
git clone -b work/mvp-phase-06-release https://github.com/ShijimiWORKs-sudo/shijimiworks-ShijimiWORKS-Affiliate-Hub.git
cd shijimiworks-ShijimiWORKS-Affiliate-Hub
.\scripts\setup.ps1
.\scripts\start.ps1
```
3. ブラウザで http://127.0.0.1:8000 を開き、起動ターミナルの5分有効の一回限りコードを入力。共有や保存はしない。ログアウト・期限切れ時には再起動して取得。
4. 停止は別ターミナルで `.\scripts\stop.ps1`。既存データを更新する場合、停止後に `.\scripts\backup.ps1` を実行し、バックアップを保全してから作業ブランチを取得・切替、setupを再実行。

## 障害時
- 起動不可：8000番の競合、Node/uv/Python、ビルド、DATA_DIR の書込権限、空き容量を確認。既存DBを削除しない。
- DB破損：停止して原本を保全し、正常なmanifest付きバックアップから新規ディレクトリへ復元。
```powershell
.\scripts\restore.ps1 -Source '.\local-data\backups\backup-実際のID' -Destination '.\restored-data'
$env:DATA_DIR=(Resolve-Path '.\restored-data').Path
.\scripts\start.ps1
```
- 監査・商品・版・成果を確認し、復元先を使用するか判断する。DBバックアップは出力物を含まない。非公開プレビューは再生成し、配布済み物は人が別途照合する。
- 日次・更新前にバックアップを作成し、アクセス制限された別媒体へ保全。RPO 24時間目標には日次手動実行が必要。監査ログ・秘密・実データはGitへ登録しない。
- 管理UIはローカル限定。ポート公開、外部AI/ASP、課金、自動投稿・実配布は禁止。詳細は [運用手順](OPERATIONS.md)。

## iPhone Safari 実機試験（053）
GitHub ActionsのPhase 6 browser Ubuntuジョブの `synthetic-browser-evidence-ubuntu-latest` をダウンロード・展開。**架空の静的ファイルだけ**を含む `iphone-static-fixture` フォルダを使用。管理UI・DBや実データを共有しない。
自宅の信頼できるLANのみで、PCのLAN IPv4アドレスを確認（ipconfig）、バックエンドのフォルダから以下を実行（パスとIPを実際の値に置換）。
```powershell
uv run --locked python -m http.server 8765 --bind 192.168.x.x --directory 'C:\展開場所\iphone-static-fixture'
```
iPhoneを同じWi-Fiへ接続し、Safariで http://192.168.x.x:8765/index.html を開く。記事一覧→カテゴリ→架空カテゴリ→架空の広告記事と移動する。横スクロールなし、縦横表示、文字拡大、広告表示、日付・出典・商品リンクの視認性を確認。架空の外部商品リンクは開かない。端末モデル・iOS版・日時・結果・問題を記録。終了時Ctrl+C。ファイアウォールの恒久開放やインターネットへの公開は行わない。
