"""可插拔 LLMProvider（默认氦模型 Gemini/OpenAI 双协议 + Ollama 本地备用 + Mock 测试端）。"""

from __future__ import annotations

import json
import re
import time
from abc import ABC, abstractmethod
from collections.abc import Callable

import httpx

from duskport.config import AppConfig

_CODE_FENCE_RE = re.compile(r"```(?:jsonl|json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


class ProviderError(RuntimeError):
    """LLM 推理调用失败。"""


def parse_jsonl_response(raw_text: str) -> dict[str, str]:
    """容错解析模型返回的 JSONLines（自动剥离 Markdown 代码围栏）。"""
    text = raw_text.strip()
    fence = _CODE_FENCE_RE.search(text)
    if fence:
        text = fence.group(1).strip()

    result: dict[str, str] = {}
    # 若整体为 JSON 数组则直接展开
    if text.startswith("[") and text.endswith("]"):
        try:
            arr = json.loads(text)
            if isinstance(arr, list):
                for obj in arr:
                    if isinstance(obj, dict) and "id" in obj and "dst" in obj:
                        result[str(obj["id"])] = str(obj["dst"])
                return result
        except json.JSONDecodeError:
            pass

    for line in text.splitlines():
        line = line.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and "id" in obj and "dst" in obj:
            result[str(obj["id"])] = str(obj["dst"])
    return result


class LLMProvider(ABC):
    name: str

    @abstractmethod
    def translate_batch(
        self,
        system_prompt: str,
        user_prompt: str,
        expected_ids: list[str],
    ) -> dict[str, str]:
        """执行单批次翻译，返回 {id: dst}。"""


class HeliumProvider(LLMProvider):
    """氦模型通用适配器，兼容标准 Gemini REST API 与 OpenAI-Compatible 双协议。"""

    name = "helium"

    def __init__(
        self,
        protocol: str,
        base_url: str,
        api_key: str,
        model: str,
        timeout_sec: float = 90.0,
        max_retries: int = 3,
    ) -> None:
        self.protocol = protocol.lower()
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries

    def translate_batch(
        self,
        system_prompt: str,
        user_prompt: str,
        expected_ids: list[str],
    ) -> dict[str, str]:
        if not self.api_key:
            raise ProviderError("未配置 DUSKPORT_LLM_API_KEY。请在 .env 中填入氦模型 API Key。")

        last_err: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                if self.protocol == "gemini":
                    raw = self._call_gemini(system_prompt, user_prompt)
                elif self.protocol == "openai":
                    raw = self._call_openai(system_prompt, user_prompt)
                else:
                    raise ProviderError(f"不支持的氦模型协议：{self.protocol}（可选 gemini / openai）")
                parsed = parse_jsonl_response(raw)
                if not parsed:
                    raise ProviderError(f"模型未返回合法 JSONLines：{raw[:200]}")
                return parsed
            except (httpx.HTTPError, ProviderError) as exc:
                last_err = exc
                if attempt + 1 < self.max_retries:
                    time.sleep(1.5 * (2**attempt))
        raise ProviderError(f"氦模型调用连续失败：{last_err}")

    def _call_gemini(self, system_prompt: str, user_prompt: str) -> str:
        url = f"{self.base_url}/v1beta/models/{self.model}:generateContent"
        headers = {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.3},
        }
        with httpx.Client(timeout=self.timeout_sec) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderError(f"Gemini 接口返回空 candidates：{data}")
        parts = candidates[0].get("content", {}).get("parts", [])
        return "".join(str(p.get("text", "")) for p in parts)

    def _call_openai(self, system_prompt: str, user_prompt: str) -> str:
        url = f"{self.base_url}/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "temperature": 0.3,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=self.timeout_sec) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise ProviderError(f"OpenAI 兼容接口返回空 choices：{data}")
        return str(choices[0].get("message", {}).get("content", ""))


class OllamaProvider(LLMProvider):
    """本地 Ollama 备用推理端。"""

    name = "ollama"

    def __init__(self, base_url: str = "http://127.0.0.1:11434", model: str = "qwen2.5:7b", timeout_sec: float = 120.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_sec = timeout_sec

    def translate_batch(
        self,
        system_prompt: str,
        user_prompt: str,
        expected_ids: list[str],
    ) -> dict[str, str]:
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": self.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=self.timeout_sec) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        content = str(data.get("message", {}).get("content", ""))
        return parse_jsonl_response(content)


class MockProvider(LLMProvider):
    """离线确定性测试翻译器：保留所有 ⟦Tn⟧ 占位符并记录调用次数。"""

    name = "mock"

    def __init__(self, transform: Callable[[str, str], str] | None = None) -> None:
        self.transform = transform
        self.call_count = 0
        self.translated_ids: list[str] = []

    def translate_batch(
        self,
        system_prompt: str,
        user_prompt: str,
        expected_ids: list[str],
    ) -> dict[str, str]:
        self.call_count += 1
        out: dict[str, str] = {}
        # 从 user_prompt 末尾提取待翻译 JSONLines
        for raw_line in user_prompt.splitlines():
            raw_line = raw_line.strip()
            if not raw_line.startswith("{"):
                continue
            try:
                obj = json.loads(raw_line)
            except json.JSONDecodeError:
                continue
            lid = str(obj.get("id", ""))
            src = str(obj.get("src", ""))
            if lid in expected_ids:
                self.translated_ids.append(lid)
                if self.transform is not None:
                    out[lid] = self.transform(lid, src)
                else:
                    # 保留所有 ⟦Tn⟧ 占位符的简单确定性模拟中文译文
                    out[lid] = f"译：{src.replace('「', '“').replace('」', '”')}"
        return out


def build_provider(cfg: AppConfig, override: str | None = None) -> LLMProvider:
    choice = (override or cfg.llm_protocol or "helium").lower()
    if choice == "mock":
        return MockProvider()
    if choice == "ollama":
        return OllamaProvider(
            base_url=cfg.llm_base_url if "11434" in cfg.llm_base_url else "http://127.0.0.1:11434",
            model=cfg.llm_model,
            timeout_sec=cfg.translate.request_timeout_sec,
        )
    protocol = choice if choice in {"gemini", "openai"} else cfg.llm_protocol
    if protocol not in {"gemini", "openai"}:
        protocol = "gemini"
    return HeliumProvider(
        protocol=protocol,
        base_url=cfg.llm_base_url,
        api_key=cfg.llm_api_key,
        model=cfg.llm_model,
        timeout_sec=cfg.translate.request_timeout_sec,
    )
