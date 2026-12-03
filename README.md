# LINE × Dify メルカリ規約相談Bot（非公式）

LINEで質問すると、Difyのチャットフロー「メルカリの規約bot」（ナレッジ：メルカリ利用規約まとめ.md）が回答します。

```
LINE公式アカウント（メルカリ規約bot / @972nnuyq）
  ⇅ Messaging API（Webhook）
Python（Flask）サーバー … Render 無料プラン
  ⇅ Dify API（POST /chat-messages）
Dify チャットフロー（変更しない）
```

## ファイル

| ファイル | 役割 |
|---|---|
| `app.py` | 本体。署名の確認 → Difyへ質問 → LINEへ返信 |
| `requirements.txt` | 使うライブラリ |
| `.env` | 認証情報（**GitHubに上げない**。`.gitignore` 済み） |
| `.env.example` | `.env` のひな形（値は空） |
| `render.yaml` | Render の設定 |
| `.python-version` | Render で使う Python の版 |

## できること

- テキストの質問に Dify の回答を返す（ユーザーごとに会話の流れを覚える）
- 「リセット」で会話を最初からにする
- 友だち追加の時に「非公式」であることと注意書きを送る
- 署名が合わない呼び出しは 400 で断る
- Dify が失敗した時は「少し時間をおいて」と返す

## 決めたこと

- 2026-12-03 LINEは **メルカリ規約bot（@972nnuyq）** のチャネルを使う。この課題用に作ったアカウントで、Webhookは未設定。
  - 最初は 8-2LINE（@714kuyrn）を再利用する案だったが、本人の判断でこちらに変更。
  - 他のBot（8-2LINE・test・englishLINE・買い物メモ）には触らない。

## 進み具合

- [x] Messaging API のチャネル決定（メルカリ規約bot）・チャネルシークレットを `.env` に入れ済み
- [x] チャネルアクセストークン（長期）を発行して `.env` に貼る（2026-12-03：メルカリ規約bot @972nnuyq のものと確認）
- [x] コード作成・手元での確認（署名の確認、返信の流れ、友だち追加の挨拶）
- [ ] LINE Official Account Manager の応答設定（チャット：オフ／応答メッセージ：オフ／Webhook：オン）
- [x] Dify の API キーを `.env` の `DIFY_API_KEY=` に貼る
- [x] 手元で Dify につながるか確認（2026-12-03：規約に沿った回答と、2問目で前の話を引き継ぐことを確認）
- [x] GitHub に上げる（公開：https://github.com/ry0tahori16/mercari-kiyaku-line-bot 、.env が無いことを確認）
- [x] Render にデプロイ（https://mercari-kiyaku-line-bot.onrender.com 、/health は 200）
- [x] Render の Environment に認証情報を入れる（正しい署名の呼び出しが 200 になることを確認）
- [x] LINE Developers で Webhook URL を `https://mercari-kiyaku-line-bot.onrender.com/callback` に設定（検証：成功）
  - 2026-12-03 チャネルシークレットが途中で再発行されていて 400 になった。Render を新しい値に直して解決。手元の .env も新しい値に揃える
- [x] 「Webhookの利用」をオン
- [x] LINE で動作確認（2026-12-03：友だち追加して質問し、規約に沿った回答が返ってきた）
  - 最初は「回答を作れませんでした」になった。手元からは Dify が答えたので、Render の Dify の設定値を見直して解決
- [ ] 課題提出用の記事

## 手元で動かす

```powershell
.venv\Scripts\python app.py
```

`http://localhost:5000/health` を開いて `ok` と出れば起動できています。
