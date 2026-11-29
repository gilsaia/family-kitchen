from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx
from openai import AsyncOpenAI

from app.core.config import get_settings

logger = logging.getLogger(__name__)

JSON_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", re.IGNORECASE)


def extract_json_object(raw_text: str) -> dict[str, Any]:
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("模型返回为空")
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    fence_match = JSON_FENCE_RE.search(text)
    if fence_match:
        parsed = json.loads(fence_match.group(1))
        if isinstance(parsed, dict):
            return parsed

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        parsed = json.loads(text[start : end + 1])
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("无法从模型回复中解析合法 JSON 对象")


class DeepSeekClient:
    """Thin client wrapping DeepSeek Chat, Reasoner, and native Web Search / URL Fetch tools."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        chat_model: str | None = None,
        web_model: str | None = None,
        reasoner_model: str | None = None,
    ) -> None:
        settings = get_settings()
        self.api_key = (api_key if api_key is not None else settings.deepseek_api_key).strip()
        self.base_url = (base_url or settings.deepseek_base_url).rstrip("/")
        self.chat_model = chat_model or settings.deepseek_chat_model
        self.web_model = web_model or settings.deepseek_web_model
        self.reasoner_model = reasoner_model or settings.deepseek_reasoner_model

    def _ensure_key(self) -> None:
        if not self.api_key:
            raise RuntimeError("当前家庭尚未配置 DeepSeek API Key，请由家庭管理员在「家庭与权限」页面中设置")

    async def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        use_reasoner: bool = False,
        temperature: float = 0.2,
    ) -> tuple[dict[str, Any], int]:
        self._ensure_key()
        client = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url, timeout=90.0)
        model = self.reasoner_model if use_reasoner else self.chat_model

        kwargs: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if not use_reasoner:
            kwargs["temperature"] = temperature
            kwargs["response_format"] = {"type": "json_object"}

        resp = await client.chat.completions.create(**kwargs)
        content = resp.choices[0].message.content or ""
        tokens = int(getattr(resp.usage, "total_tokens", 0) or 0)
        return extract_json_object(content), tokens

    async def fetch_url_markdown(self, url: str) -> str:
        """Use DeepSeek's native Fetch API (/v1/tools/fetch) to read a recipe webpage as Markdown."""
        self._ensure_key()
        endpoint = f"{self.base_url}/v1/tools/fetch"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=30.0) as http:
            resp = await http.post(endpoint, headers=headers, json={"url": url})
            resp.raise_for_status()
            data = resp.json()
            for key in ("content", "markdown", "text", "data"):
                val = data.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
                if isinstance(val, dict):
                    inner = val.get("content") or val.get("markdown") or val.get("text")
                    if isinstance(inner, str) and inner.strip():
                        return inner.strip()
            return json.dumps(data, ensure_ascii=False)

    async def web_tools_json(
        self,
        system_prompt: str,
        user_prompt: str,
        enable_search: bool = True,
        enable_read_url: bool = True,
        enable_thinking: bool = False,
    ) -> tuple[dict[str, Any], int]:
        """Call DeepSeek Anthropic-compatible Messages API with native server-side web tools."""
        self._ensure_key()
        tools: list[dict[str, str]] = []
        if enable_search:
            tools.append({"type": "deepseek_web_search", "name": "deepseek_web_search"})
        if enable_read_url:
            tools.append({"type": "deepseek_read_url", "name": "deepseek_read_url"})

        endpoint = f"{self.base_url}/anthropic/v1/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self.web_model,
            "max_tokens": 4096,
            "system": system_prompt,
            "tools": tools,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        if enable_thinking:
            payload["thinking"] = {"type": "enabled"}

        try:
            async with httpx.AsyncClient(timeout=90.0) as http:
                resp = await http.post(endpoint, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()

            text_blocks = [
                blk.get("text", "")
                for blk in data.get("content", [])
                if isinstance(blk, dict) and blk.get("type") == "text"
            ]
            combined = "\n".join(text_blocks).strip()
            usage = data.get("usage") or {}
            tokens = int(usage.get("input_tokens", 0) or 0) + int(usage.get("output_tokens", 0) or 0)
            return extract_json_object(combined), tokens
        except Exception as exc:
            logger.warning("DeepSeek native web_tools call failed, falling back to chat_json: %s", exc)
            return await self.chat_json(system_prompt=system_prompt, user_prompt=user_prompt)
