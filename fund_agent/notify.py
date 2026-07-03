from __future__ import annotations

import json
import urllib.error
import urllib.request


class NotificationError(RuntimeError):
    pass


def send_wecom_text(webhook_url: str, content: str, timeout: float = 10.0) -> None:
    if not webhook_url:
        raise ValueError("企业微信机器人 Webhook 不能为空")

    payload = {
        "msgtype": "text",
        "text": {
            "content": content,
        },
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        webhook_url,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response_text = response.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as exc:
        raise NotificationError(f"企业微信机器人发送失败：{exc}") from exc

    try:
        result = json.loads(response_text)
    except json.JSONDecodeError as exc:
        raise NotificationError(f"企业微信机器人返回非 JSON 响应：{response_text}") from exc

    if result.get("errcode") != 0:
        message = result.get("errmsg") or response_text
        raise NotificationError(f"企业微信机器人发送失败：{message}")
