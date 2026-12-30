import os
import httpx
from typing import Optional


class PushNotifier:
    """
    Sends instant mobile push notifications via:
    1. ntfy.sh (Free, zero-account Android & iOS app)
    2. Telegram Bot API (Optional)
    """

    def __init__(self) -> None:
        self.ntfy_server = os.getenv("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
        self.ntfy_topic = os.getenv("NTFY_TOPIC", "").strip()
        self.tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        self.tg_chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    async def send(
        self,
        title: str,
        message: str,
        priority: str = "default",
        click_url: Optional[str] = None,
    ) -> dict:
        results = {"ntfy": "skipped", "telegram": "skipped"}

        async with httpx.AsyncClient(timeout=10.0) as client:
            if self.ntfy_topic:
                headers = {
                    "Title": title,
                    "Priority": priority,
                    "Tags": "briefcase,bell",
                }
                if click_url:
                    headers["Click"] = click_url
                try:
                    resp = await client.post(
                        f"{self.ntfy_server}/{self.ntfy_topic}",
                        content=message.encode("utf-8"),
                        headers=headers,
                    )
                    results["ntfy"] = "sent" if resp.is_success else f"error:{resp.status_code}"
                except Exception as exc:
                    results["ntfy"] = f"error:{exc}"

            if self.tg_token and self.tg_chat_id:
                text = f"*{title}*\n{message}"
                if click_url:
                    text += f"\n{click_url}"
                try:
                    resp = await client.post(
                        f"https://api.telegram.org/bot{self.tg_token}/sendMessage",
                        json={
                            "chat_id": self.tg_chat_id,
                            "text": text,
                            "parse_mode": "Markdown",
                        },
                    )
                    results["telegram"] = "sent" if resp.is_success else f"error:{resp.status_code}"
                except Exception as exc:
                    results["telegram"] = f"error:{exc}"

        return results
