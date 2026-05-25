"""
AI service — supports Groq (Llama 3.3-70b) and Anthropic (Claude).
Groq is used for Starter/Pro plans (fast + cheap).
Claude is used for Business plan or when explicitly configured.
"""

import httpx
from typing import Optional
from app.core.config import settings


class AIService:
    """
    Wraps Groq and Anthropic APIs with a unified interface.
    Returns plain text response.
    """

    async def complete(
        self,
        messages: list[dict],          # [{"role": "user/assistant", "content": "..."}]
        system_prompt: Optional[str],
        provider: str = "groq",
        model: Optional[str] = None,
        max_tokens: int = 500,
    ) -> str:
        if provider == "anthropic":
            return await self._anthropic(messages, system_prompt, model or "claude-haiku-4-5-20251001", max_tokens)
        return await self._groq(messages, system_prompt, model or "llama-3.3-70b-versatile", max_tokens)

    # ── Groq ─────────────────────────────────────────────────────────────────

    async def _groq(self, messages: list[dict], system_prompt: Optional[str], model: str, max_tokens: int) -> str:
        all_messages = []
        if system_prompt:
            all_messages.append({"role": "system", "content": system_prompt})
        all_messages.extend(messages)

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": all_messages,
                    "max_tokens": max_tokens,
                    "temperature": 0.7,
                },
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"].strip()

    # ── Anthropic ─────────────────────────────────────────────────────────────

    async def _anthropic(self, messages: list[dict], system_prompt: Optional[str], model: str, max_tokens: int) -> str:
        payload: dict = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": messages,
        }
        if system_prompt:
            payload["system"] = system_prompt

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": settings.ANTHROPIC_API_KEY,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            return response.json()["content"][0]["text"].strip()


ai_service = AIService()
