"""LINE 單一收件人的配額檢查及冪等推播。"""
import os
import re

import requests

BASE = "https://api.line.me/v2/bot/message"


def headers():
    return {"Authorization": "Bearer " + os.environ["LINE_CHANNEL_ACCESS_TOKEN"]}


def remaining():
    def read(path):
        response = requests.get(BASE + path, headers=headers(), timeout=(5, 10))
        response.raise_for_status()
        return response.json()

    quota = read("/quota")
    limit = min(200, quota["value"]) if quota["type"] == "limited" else 200
    return max(0, limit - read("/quota/consumption")["totalUsage"])


def push(message, retry_key):
    user = os.environ["LINE_USER_ID"]
    if not re.fullmatch(r"U[0-9a-f]{32}", user):
        raise ValueError("invalid LINE_USER_ID")
    response = requests.post(
        BASE + "/push", headers={**headers(), "X-Line-Retry-Key": retry_key},
        json={"to": user, "messages": [{"type": "text", "text": message}]},
        timeout=(5, 15))
    if response.status_code == 409 and response.headers.get("x-line-accepted-request-id"):
        return
    response.raise_for_status()
    if response.status_code != 200:
        raise RuntimeError("unexpected LINE status")
