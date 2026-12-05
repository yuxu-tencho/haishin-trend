# 配信トレンド速報

Twitchで配信者に人気が急上昇しているゲームを、毎日自動でランキングするサイトです。
GitHubだけで動くので、サーバー代はかかりません。

## 中身

| ファイル | 役割 |
|---|---|
| `index.html` | サイト本体。`data/latest.json` を読んで表示します |
| `scripts/fetch_twitch.py` | Twitchから配信データを取ってきて集計するスクリプト |
| `.github/workflows/update.yml` | 上のスクリプトを3時間ごとに自動で動かす設定 |
| `data/game_info.json` | 価格・ジャンル・発売日・アフィリエイトリンクを手で登録するファイル |
| `data/history.json` / `data/latest.json` | 自動で作られます（触らなくてOK） |

## はじめ方

### 1. Twitchの開発者登録（無料）
1. https://dev.twitch.tv/console にTwitchアカウントでログイン（二段階認証の設定が必要です）
2. 「アプリケーションを登録」を押して、次のように入力
   - 名前：好きな名前（例：stream-trend-hiro）
   - OAuthのリダイレクトURL：`http://localhost`
   - カテゴリー：Website Integration
   - クライアントのタイプ：機密保持（Confidential）
3. 作成後「管理」から **クライアントID** と **クライアントの秘密**（新しい秘密を押して発行）を控える

### 2. GitHubにアップロード
1. GitHubで新しいリポジトリを作成（サイトを無料公開するなら **Public**）
2. このフォルダの中身を全部アップロード（`.github` フォルダも忘れずに）

### 3. キーを登録
リポジトリの Settings → Secrets and variables → Actions → New repository secret で2つ登録します。
- `TWITCH_CLIENT_ID` … クライアントID
- `TWITCH_CLIENT_SECRET` … クライアントの秘密

キーはここにだけ置きます。ページやファイルには書かないでください。

### 4. 1回目を手動で動かす
Actions タブ → 「Twitchデータ更新」→ Run workflow。
緑のチェックがつけば `data/latest.json` ができています。以降は3時間ごとに自動で動きます。

### 5. サイトを公開
Settings → Pages → Branch を `main` / `/(root)` にして Save。
数分後に `https://（ユーザー名）.github.io/（リポジトリ名）/` で見られます。

## 知っておくこと

- 伸び率は **前日比**（きのうの平均視聴者数との比較）。データが1日分しかない間は視聴者数の順で表示します。
- 集計は **日本語の配信のみ**。全言語にしたいときは `update.yml` の `STREAM_LANGUAGE: ja` を `STREAM_LANGUAGE: ""` に。
- 雑談・音楽などゲーム以外のカテゴリは除外しています（`fetch_twitch.py` の `EXCLUDE`）。
- 価格・ジャンル・発売日・購入リンクはTwitchから取れないので、`data/game_info.json` に手で登録します。
  キーはTwitch上のゲーム名（英語表記のことが多い）。登録したゲームだけ「インディー」「発売30日以内」の絞り込みや「ストアで見る」ボタンが出ます。
- 平均視聴者50人未満のゲームはランキングに出しません。前日のランキングにいなかったゲームは「NEW」と表示します。
- Twitchの開発者規約（データの表示方法など）は公開前に一度目を通してください。

## 動作確認だけしたいとき

APIキーなしで、架空データの8日分を作れます。

```
python scripts/fetch_twitch.py --demo
python -m http.server 8000
```

ブラウザで http://localhost:8000 を開くと表示を確認できます（確認後、`data/history.json` と `data/latest.json` は消してからアップロードしてください）。
