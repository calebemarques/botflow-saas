"""
Bot Engine — the brain of BotFlow.

Handles the full message processing pipeline:
1. Load or create conversation
2. Check if human-handoff mode (skip bot)
3. Run flow node matching
4. Fall back to AI if no flow match
5. Send reply via the correct channel service
6. Persist messages + update conversation state
"""

from datetime import datetime
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.all_models import (
    Bot, BotChannel, Conversation, ConversationStatus,
    Message, MessageRole, Flow, Tenant
)
from app.services.channels.whatsapp_service import WhatsAppService
from app.services.channels.telegram_service import TelegramService
from app.services.ai.ai_service import ai_service


class BotEngine:

    def __init__(self, db: AsyncSession):
        self.db = db

    # ── Public entrypoints ────────────────────────────────────────────────────

    async def handle_whatsapp(self, bot: Bot, inbound: dict):
        """Called by the WhatsApp webhook handler."""
        sender_id   = inbound["from"]
        sender_name = inbound.get("name", "")
        text        = inbound.get("text") or inbound.get("button_id") or ""

        conversation = await self._get_or_create_conversation(bot, sender_id, sender_name)
        reply = await self._process(bot, conversation, text)

        wa = WhatsAppService(bot.wa_phone_number_id, bot.wa_access_token)
        if isinstance(reply, dict) and reply.get("type") == "buttons":
            await wa.send_buttons(sender_id, reply["body"], reply["buttons"])
        else:
            await wa.send_text(sender_id, str(reply))

    async def handle_telegram(self, bot: Bot, inbound: dict):
        """Called by the Telegram webhook handler."""
        sender_id   = inbound["from"]
        sender_name = inbound.get("name", "").strip()
        chat_id     = inbound["chat_id"]
        text        = inbound.get("text") or inbound.get("callback_data") or ""

        conversation = await self._get_or_create_conversation(bot, sender_id, sender_name)
        reply = await self._process(bot, conversation, text)

        tg = TelegramService(bot.tg_bot_token)
        if isinstance(reply, dict) and reply.get("type") == "buttons":
            keyboard = [[{"text": b["title"], "callback_data": b["id"]}] for b in reply["buttons"]]
            await tg.send_inline_keyboard(chat_id, reply["body"], keyboard)
        else:
            await tg.send_text(chat_id, str(reply))

    # ── Core processing ───────────────────────────────────────────────────────

    async def _process(self, bot: Bot, conversation: Conversation, text: str) -> str | dict:
        # Save user message
        await self._save_message(conversation.id, MessageRole.USER, text)

        # If human is handling this conversation, skip bot
        if conversation.status == ConversationStatus.HUMAN:
            return ""  # Human agent panel handles this

        # Check human handoff keyword
        if bot.fallback_to_human and text.lower().strip() == bot.human_handoff_keyword.lower():
            conversation.status = ConversationStatus.HUMAN
            await self.db.commit()
            reply = "👤 Transferindo para um atendente humano. Aguarde um momento!"
            await self._save_message(conversation.id, MessageRole.ASSISTANT, reply)
            return reply

        # Try flow first
        if bot.active_flow_id:
            flow_result = await self._run_flow(bot, conversation, text)
            if flow_result:
                await self._save_message(conversation.id, MessageRole.ASSISTANT,
                                         flow_result if isinstance(flow_result, str) else flow_result.get("body", ""))
                return flow_result

        # Fall back to AI
        if bot.ai_enabled:
            ai_reply = await self._run_ai(bot, conversation, text)
            await self._save_message(conversation.id, MessageRole.ASSISTANT, ai_reply)
            return ai_reply

        # Final fallback
        fallback = "Desculpe, não entendi. Digite *menu* para ver as opções."
        await self._save_message(conversation.id, MessageRole.ASSISTANT, fallback)
        return fallback

    # ── Flow runner ───────────────────────────────────────────────────────────

    async def _run_flow(self, bot: Bot, conversation: Conversation, text: str) -> Optional[str | dict]:
        result = await self.db.execute(select(Flow).where(Flow.id == bot.active_flow_id))
        flow: Optional[Flow] = result.scalar_one_or_none()
        if not flow or not flow.nodes:
            return None

        nodes = {n["id"]: n for n in flow.nodes.get("nodes", [])}
        start = flow.nodes.get("start_node_id")

        current_node_id = conversation.current_node_id or start
        if not current_node_id or current_node_id not in nodes:
            current_node_id = start

        node = nodes.get(current_node_id)
        if not node:
            return None

        # Find next node based on user input
        next_node_id = None
        options = node.get("options", [])
        for opt in options:
            if (opt.get("trigger", "").lower() in text.lower() or
                    opt.get("id", "") == text.strip()):
                next_node_id = opt.get("next_id")
                break

        # If no match and there's a default next, advance anyway
        if not next_node_id and len(options) == 1:
            next_node_id = options[0].get("next_id")

        # Update conversation state
        if next_node_id and next_node_id in nodes:
            conversation.current_node_id = next_node_id
            next_node = nodes[next_node_id]
        else:
            next_node = node  # stay on same node

        conversation.last_msg_at = datetime.utcnow()
        await self.db.commit()

        content = next_node.get("content", "")
        node_options = next_node.get("options", [])

        if node_options and next_node.get("type") == "buttons":
            return {
                "type": "buttons",
                "body": content,
                "buttons": [{"id": o["id"], "title": o["label"]} for o in node_options[:3]],
            }

        return content if content else None

    # ── AI runner ─────────────────────────────────────────────────────────────

    async def _run_ai(self, bot: Bot, conversation: Conversation, text: str) -> str:
        # Build message history (last 10 messages for context)
        result = await self.db.execute(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.desc())
            .limit(10)
        )
        history = list(reversed(result.scalars().all()))

        messages = [
            {"role": msg.role.value if msg.role != MessageRole.ASSISTANT else "assistant",
             "content": msg.content}
            for msg in history
            if msg.role in (MessageRole.USER, MessageRole.ASSISTANT)
        ]
        # Make sure last message is user
        if not messages or messages[-1]["role"] != "user":
            messages.append({"role": "user", "content": text})

        system = bot.system_prompt or (
            "Você é um assistente virtual prestativo. "
            "Responda de forma concisa, amigável e em português brasileiro. "
            "Se não souber algo, ofereça transferir para um humano."
        )

        return await ai_service.complete(
            messages=messages,
            system_prompt=system,
            provider=bot.ai_provider,
            model=bot.ai_model,
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    async def _get_or_create_conversation(
        self, bot: Bot, external_id: str, name: str
    ) -> Conversation:
        result = await self.db.execute(
            select(Conversation).where(
                Conversation.bot_id == bot.id,
                Conversation.external_id == external_id,
                Conversation.status != ConversationStatus.CLOSED,
            )
        )
        conv = result.scalar_one_or_none()
        if conv:
            return conv

        conv = Conversation(
            bot_id=bot.id,
            external_id=external_id,
            contact_name=name,
            status=ConversationStatus.BOT,
        )
        self.db.add(conv)
        await self.db.commit()
        await self.db.refresh(conv)
        return conv

    async def _save_message(self, conversation_id: str, role: MessageRole, content: str):
        msg = Message(conversation_id=conversation_id, role=role, content=content)
        self.db.add(msg)
        await self.db.commit()
