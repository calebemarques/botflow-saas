"""
WhatsApp Business Cloud API service.

Handles:
- Sending text, template, interactive (buttons/list) messages
- Parsing inbound webhook payloads
- Marking messages as read
"""

import httpx
from typing import Optional
from app.core.config import settings


class WhatsAppService:
    def __init__(self, phone_number_id: str, access_token: str):
        self.phone_number_id = phone_number_id
        self.access_token = access_token
        self.base_url = f"{settings.WA_BASE_URL}/{settings.WA_API_VERSION}/{phone_number_id}/messages"
        self.headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

    async def send_text(self, to: str, body: str) -> dict:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "text",
            "text": {"preview_url": False, "body": body},
        }
        return await self._post(payload)

    async def send_buttons(self, to: str, body: str, buttons: list[dict]) -> dict:
        """
        buttons: [{"id": "btn_1", "title": "Ver produtos"}]
        Max 3 buttons per message (WhatsApp limit).
        """
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": body},
                "action": {
                    "buttons": [
                        {"type": "reply", "reply": {"id": b["id"], "title": b["title"]}}
                        for b in buttons[:3]
                    ]
                },
            },
        }
        return await self._post(payload)

    async def send_list(self, to: str, body: str, button_text: str, sections: list[dict]) -> dict:
        """
        sections: [{"title": "Opções", "rows": [{"id": "r1", "title": "...", "description": "..."}]}]
        """
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "interactive",
            "interactive": {
                "type": "list",
                "body": {"text": body},
                "action": {"button": button_text, "sections": sections},
            },
        }
        return await self._post(payload)

    async def send_template(self, to: str, template_name: str, language: str = "pt_BR", components: list = None) -> dict:
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": language},
                **({"components": components} if components else {}),
            },
        }
        return await self._post(payload)

    async def mark_as_read(self, message_id: str) -> dict:
        payload = {
            "messaging_product": "whatsapp",
            "status": "read",
            "message_id": message_id,
        }
        return await self._post(payload)

    async def _post(self, payload: dict) -> dict:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(self.base_url, headers=self.headers, json=payload)
            response.raise_for_status()
            return response.json()

    # ── Inbound parser ────────────────────────────────────────────────────────

    @staticmethod
    def parse_inbound(body: dict) -> Optional[dict]:
        """
        Returns a normalized message dict or None if not a user message.
        {from, message_id, type, text, button_id, timestamp}
        """
        try:
            entry   = body["entry"][0]
            changes = entry["changes"][0]
            value   = changes["value"]

            if "messages" not in value:
                return None

            msg   = value["messages"][0]
            phone = msg["from"]
            msg_id = msg["id"]

            contact = value.get("contacts", [{}])[0]
            name    = contact.get("profile", {}).get("name", "")

            result = {
                "from": phone,
                "name": name,
                "message_id": msg_id,
                "type": msg["type"],
                "timestamp": msg.get("timestamp"),
                "text": None,
                "button_id": None,
            }

            if msg["type"] == "text":
                result["text"] = msg["text"]["body"]
            elif msg["type"] == "interactive":
                itype = msg["interactive"]["type"]
                if itype == "button_reply":
                    result["button_id"] = msg["interactive"]["button_reply"]["id"]
                    result["text"]      = msg["interactive"]["button_reply"]["title"]
                elif itype == "list_reply":
                    result["button_id"] = msg["interactive"]["list_reply"]["id"]
                    result["text"]      = msg["interactive"]["list_reply"]["title"]

            return result
        except (KeyError, IndexError):
            return None
