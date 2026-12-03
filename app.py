"""LINE × Dify メルカリ規約相談Bot（非公式）

LINE から届いた質問を Dify のチャットフローに渡し、返ってきた回答を LINE に返す。

手元で動かす：  python app.py
Render で動かす：gunicorn app:app --workers 1 --threads 4 --timeout 120
"""

from __future__ import annotations

import hashlib
import logging
import os
import threading

import requests
from dotenv import load_dotenv
from flask import Flask, abort, request
from linebot.v3 import WebhookParser
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    ApiClient,
    Configuration,
    MessagingApi,
    ReplyMessageRequest,
    TextMessage,
)
from linebot.v3.webhooks import FollowEvent, MessageEvent, TextMessageContent

# ---- 設定（値は .env か Render の Environment から読む。コードには書かない）----
load_dotenv()
LINE_CHANNEL_SECRET = os.getenv("LINE_CHANNEL_SECRET", "")
LINE_CHANNEL_ACCESS_TOKEN = os.getenv("LINE_CHANNEL_ACCESS_TOKEN", "")
DIFY_API_KEY = os.getenv("DIFY_API_KEY", "")
DIFY_API_URL = os.getenv("DIFY_API_URL", "https://api.dify.ai/v1").rstrip("/")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
logger = logging.getLogger("mercari-bot")

missing = [k for k, v in {
    "LINE_CHANNEL_SECRET": LINE_CHANNEL_SECRET,
    "LINE_CHANNEL_ACCESS_TOKEN": LINE_CHANNEL_ACCESS_TOKEN,
    "DIFY_API_KEY": DIFY_API_KEY,
}.items() if not v]
if missing:
    logger.warning("未設定の値があります: %s", ", ".join(missing))

# ---- 決まった文言 ----
WELCOME = (
    "友だち追加ありがとうございます。\n"
    "このアカウントは、メルカリの利用規約について質問できる【非公式】の相談Botです。"
    "メルカリ（株式会社メルカリ）の公式サービスではありません。\n\n"
    "例）「出品してはいけない物は？」「取引をキャンセルしたい時は？」\n\n"
    "※回答は登録した規約のまとめをもとにAIが作るため、間違うことがあります。"
    "大事な判断は、必ずメルカリ公式のガイドで確かめてください。\n"
    "※「リセット」と送ると、会話の流れを最初からにします。"
)
RESET_WORDS = {"リセット", "reset"}
RESET_DONE = "会話をリセットしました。新しい質問をどうぞ。"
ERROR_MESSAGE = (
    "すみません、いま回答を作れませんでした。少し時間をおいて、もう一度送ってください。"
)
TEXT_ONLY = "文字で質問を送ってください。"
LINE_TEXT_LIMIT = 5000  # LINE のテキストメッセージの上限文字数

# ---- ユーザーごとの会話履歴（Dify の conversation_id を覚えておく）----
# サーバーが再起動すると消えるが、その時は新しい会話として続くだけなので困らない。
conversations: dict[str, str] = {}
conversations_lock = threading.Lock()


def dify_user_id(line_user_id: str) -> str:
    """LINE のユーザーIDをそのまま外に出さず、置き換えた値を Dify に渡す。"""
    return "line-" + hashlib.sha256(line_user_id.encode()).hexdigest()[:16]


def ask_dify(question: str, line_user_id: str) -> str:
    """Dify のチャットフローに質問を送り、回答の文章を返す。"""
    with conversations_lock:
        conversation_id = conversations.get(line_user_id, "")

    def post(conv_id: str) -> requests.Response:
        return requests.post(
            f"{DIFY_API_URL}/chat-messages",
            headers={"Authorization": f"Bearer {DIFY_API_KEY}"},
            json={
                "inputs": {},
                "query": question,
                "response_mode": "blocking",
                "conversation_id": conv_id,
                "user": dify_user_id(line_user_id),
            },
            timeout=90,
        )

    res = post(conversation_id)
    if res.status_code == 404 and conversation_id:
        # Dify 側で会話が消えていた時は、新しい会話でやり直す
        res = post("")
    res.raise_for_status()

    data = res.json()
    with conversations_lock:
        conversations[line_user_id] = data.get("conversation_id", "")
    answer = (data.get("answer") or "").strip()
    return answer or ERROR_MESSAGE


def reply(reply_token: str, text: str) -> None:
    if len(text) > LINE_TEXT_LIMIT:
        text = text[: LINE_TEXT_LIMIT - 1] + "…"
    config = Configuration(access_token=LINE_CHANNEL_ACCESS_TOKEN)
    with ApiClient(config) as client:
        MessagingApi(client).reply_message(
            ReplyMessageRequest(reply_token=reply_token, messages=[TextMessage(text=text)])
        )


def handle_event(event) -> None:
    """1つの出来事（友だち追加・メッセージ）を処理して返信する。"""
    try:
        if isinstance(event, FollowEvent):
            reply(event.reply_token, WELCOME)
            return
        if not isinstance(event, MessageEvent):
            return
        if not isinstance(event.message, TextMessageContent):
            reply(event.reply_token, TEXT_ONLY)
            return

        user_id = event.source.user_id
        text = event.message.text.strip()
        if text in RESET_WORDS:
            with conversations_lock:
                conversations.pop(user_id, None)
            reply(event.reply_token, RESET_DONE)
            return

        try:
            answer = ask_dify(text, user_id)
        except Exception:
            logger.exception("Dify API の呼び出しに失敗しました")
            answer = ERROR_MESSAGE
        reply(event.reply_token, answer)
    except Exception:
        logger.exception("イベントの処理に失敗しました")


# ---- Flask ----
app = Flask(__name__)
parser = WebhookParser(LINE_CHANNEL_SECRET)


@app.get("/")
@app.get("/health")
def health():
    return "ok"


@app.post("/callback")
def callback():
    signature = request.headers.get("X-Line-Signature", "")
    body = request.get_data(as_text=True)
    try:
        events = parser.parse(body, signature)  # 署名が合わなければここで弾く
    except InvalidSignatureError:
        logger.warning("署名が合わないリクエストを拒否しました")
        abort(400)

    # Dify の回答には数秒〜数十秒かかるので、LINE にはすぐ 200 を返し、返信は裏で行う
    for event in events:
        threading.Thread(target=handle_event, args=(event,), daemon=True).start()
    return "OK"


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
