"""
Telegram Bot API service.

Handles:
- Sending text and inline keyboard messages
- Parsing inbound webhook updates
- Setting webhook URL on bot creation
"""

import httpx
from typing import Optional


class TelegramService:
    def __init__(self, bot_token: str):
        self.token    = bot_token
        self.base_url = f"https://api.telegram.org/bot{bot_token}"

    async def send_text(self, chat_id: str, text: str, parse_mode: str = "HTML") -> dict:
        return await self._post("sendMessage", {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": parse_mode,
        })

    async def send_inline_keyboard(self, chat_id: str, text: str, buttons: list[list[dict]]) -> dict:
        """
        buttons: [[{"text": "Ver produtos", "callback_data": "btn_products"}]]
        Nested list = rows of buttons.
        """
        return await self._post("sendMessage", {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "reply_markup": {"inline_keyboard": buttons},
        })

    async def answer_callback_query(self, callback_query_id: str, text: str = "") -> dict:
        return await self._post("answerCallbackQuery", {
            "callback_query_id": callback_query_id,
            "text": text,
        })

    async def set_webhook(self, webhook_url: str) -> dict:
        return await self._post("setWebhook", {"url": webhook_url})

    async def delete_webhook(self) -> dict:
        return await self._post("deleteWebhook", {})

    async def get_me(self) -> dict:
        return await self._post("getMe", {})

    async def _post(self, method: str, payload: dict) -> dict:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(f"{self.base_url}/{method}", json=payload)
            response.raise_for_status()
            return response.json()

    # ── Inbound parser ────────────────────────────────────────────────────────

    @staticmethod
    def parse_inbound(update: dict) -> Optional[dict]:
        """
        Returns normalized message dict or None.
        {from, name, type, text, callback_data, callback_query_id}
        """
        try:
            # Regular message
            if "message" in update:
                msg  = update["message"]
                user = msg["from"]
                return {
                    "from": str(user["id"]),
                    "name": user.get("first_name", "") + " " + user.get("last_name", ""),
                    "type": "text",
                    "text": msg.get("text", ""),
                    "callback_data": None,
                    "callback_query_id": None,
                    "chat_id": str(msg["chat"]["id"]),
                }

            # Inline button callback
            if "callback_query" in update:
                cq   = update["callback_query"]
                user = cq["from"]
                return {
                    "from": str(user["id"]),
                    "name": user.get("first_name", "") + " " + user.get("last_name", ""),
                    "type": "callback",
                    "text": cq.get("data", ""),
                    "callback_data": cq.get("data"),
                    "callback_query_id": cq["id"],
                    "chat_id": str(cq["message"]["chat"]["id"]),
                }

            return None
        except (KeyError, TypeError):
            return None
