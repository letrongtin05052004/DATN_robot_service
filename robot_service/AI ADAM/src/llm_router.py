"""Điều phối Qwen local và DeepSeek API cho Robot ADAM.

Module này không lưu API key. DeepSeek chỉ đọc khóa từ biến môi trường thông qua
``src.config`` và không đưa khóa vào thông báo lỗi hoặc log.
"""

from __future__ import annotations

import json
import re
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional


class DeepSeekError(RuntimeError):
    """Lỗi kết nối hoặc phản hồi không hợp lệ từ DeepSeek API."""


class DeepSeekClient:
    """Client tối giản cho DeepSeek Chat Completions API, có hỗ trợ SSE stream."""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: float = 20.0,
        max_tokens: int = 160,
        enabled: bool = False,
        on_usage: Optional[Callable[[Dict[str, Any], str], None]] = None,
    ):
        self._api_key = (api_key or "").strip()
        self.base_url = (base_url or "https://api.deepseek.com").rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_tokens = max_tokens
        self.enabled = bool(enabled)
        self.on_usage = on_usage

    @property
    def available(self) -> bool:
        return self.enabled and bool(self._api_key)

    def _build_request(self, messages: List[Dict[str, str]], stream: bool) -> urllib.request.Request:
        if not self.available:
            raise DeepSeekError("DeepSeek API chưa được bật hoặc chưa có DEEPSEEK_API_KEY.")

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            "max_tokens": self.max_tokens,
            # Robot ưu tiên phản hồi nhanh, chỉ phát nội dung cuối cùng, không dùng CoT.
            "thinking": {"type": "disabled"},
        }
        if stream:
            payload["stream_options"] = {"include_usage": True}
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        return urllib.request.Request(
            url=f"{self.base_url}/chat/completions",
            data=body,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream" if stream else "application/json",
                "User-Agent": "ADAM-Robot/2.0",
            },
            method="POST",
        )

    def _open(self, request: urllib.request.Request):
        try:
            return urllib.request.urlopen(request, timeout=self.timeout_seconds)
        except urllib.error.HTTPError as exc:
            # Không đưa response body hoặc request headers vào lỗi để tránh rò rỉ dữ liệu.
            raise DeepSeekError(f"DeepSeek API trả về HTTP {exc.code}.") from exc
        except urllib.error.URLError as exc:
            raise DeepSeekError("Không thể kết nối tới DeepSeek API.") from exc
        except TimeoutError as exc:
            raise DeepSeekError("DeepSeek API phản hồi quá thời gian cho phép.") from exc

    def _emit_usage(self, usage: Optional[Dict[str, Any]], messages: List[Dict[str, str]], out_text: str) -> None:
        if self.on_usage is None:
            return
        if isinstance(usage, dict) and (
            "prompt_tokens" in usage or "completion_tokens" in usage or "prompt_cache_miss_tokens" in usage
        ):
            rec = dict(usage)
            rec["usage_source"] = "api"
        else:
            in_chars = sum(len(str(m.get("content", ""))) for m in messages)
            rec = {
                "prompt_cache_hit_tokens": 0,
                "prompt_cache_miss_tokens": max(1, in_chars // 3),
                "completion_tokens": max(1, len(out_text) // 3),
                "usage_source": "estimated",
            }
        try:
            self.on_usage(rec, self.model)
        except Exception:
            pass

    def invoke(self, messages: List[Dict[str, str]]) -> str:
        request = self._build_request(messages, stream=False)
        with self._open(request) as response:
            try:
                raw_text = response.read().decode("utf-8").strip()
                if "data: [DONE]" in raw_text:
                    raw_text = raw_text.split("data: [DONE]")[0].strip()
                payload = json.loads(raw_text)
                choice = payload["choices"][0]
                finish_reason = choice.get("finish_reason")
                if finish_reason in ("length", "content_filter"):
                    raise DeepSeekError(
                        f"DeepSeek API kết thúc bất thường (finish_reason={finish_reason})."
                    )
                content = choice["message"]["content"] or ""
                self._emit_usage(payload.get("usage"), messages, content)
                return content
            except (KeyError, IndexError, TypeError, ValueError, UnicodeDecodeError) as exc:
                raise DeepSeekError("DeepSeek API trả về dữ liệu không hợp lệ.") from exc

    def stream(self, messages: List[Dict[str, str]]) -> Iterator[str]:
        request = self._build_request(messages, stream=True)
        stream_usage: Optional[Dict[str, Any]] = None
        chunks: List[str] = []
        with self._open(request) as response:
            try:
                for raw_line in response:
                    try:
                        line = raw_line.decode("utf-8").strip()
                    except UnicodeDecodeError:
                        continue
                    if not line or not line.startswith("data:"):
                        continue

                    data = line[5:].strip()
                    if data == "[DONE]":
                        break

                    try:
                        event = json.loads(data)
                    except ValueError:
                        continue
                    if isinstance(event, dict) and isinstance(event.get("usage"), dict):
                        stream_usage = event["usage"]
                    try:
                        choices = event.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta", {})
                        # Chỉ phát content; reasoning_content không bao giờ được gửi tới TTS/tablet.
                        content = delta.get("content")
                    except (KeyError, IndexError, TypeError, ValueError):
                        continue
                    if content:
                        chunks.append(content)
                        yield content
            finally:
                if chunks or stream_usage is not None:
                    self._emit_usage(stream_usage, messages, "".join(chunks))


@dataclass(frozen=True)
class RouteDecision:
    provider: str
    reason: str


class ModelRouter:
    """Router bảo thủ: local mặc định, DeepSeek chỉ cho câu hỏi phức tạp."""

    COMPLEX_PATTERNS = (
        "phan tich",
        "so sanh",
        "khac nhau",
        "phan biet",
        "giai thich chi tiet",
        "tai sao",
        "uu diem",
        "nhuoc diem",
        "de xuat",
        "lo trinh",
        "xu huong",
        "tong hop",
        "danh gia",
    )

    def __init__(self, deepseek_client: DeepSeekClient, mode: str = "local_first"):
        self.deepseek_client = deepseek_client
        self.mode = mode if mode in {"local_first", "cloud_first", "local_only"} else "local_first"

    def set_mode(self, mode: str) -> str:
        normalized = (mode or "").strip().lower()
        if normalized not in {"local_first", "cloud_first", "local_only"}:
            raise ValueError(f"Chế độ routing không hợp lệ: {mode!r}")
        self.mode = normalized
        return self.mode

    @staticmethod
    def _normalize(text: str) -> str:
        normalized = unicodedata.normalize("NFD", (text or "").lower())
        normalized = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
        normalized = normalized.replace("đ", "d")
        return re.sub(r"\s+", " ", normalized).strip()

    def decide(self, question: str, force_provider: Optional[str] = None) -> RouteDecision:
        if force_provider == "local":
            return RouteDecision("local", "Được yêu cầu dùng local.")
        if force_provider == "deepseek":
            if self.deepseek_client.available and self.mode != "local_only":
                return RouteDecision("deepseek", "Được yêu cầu dùng DeepSeek.")
            return RouteDecision("local", "DeepSeek chưa khả dụng; dùng local.")

        if self.mode == "local_only" or not self.deepseek_client.available:
            return RouteDecision("local", "Cloud bị tắt hoặc chưa có API key.")
        if self.mode == "cloud_first":
            return RouteDecision("deepseek", "Chế độ cloud_first.")

        normalized_question = self._normalize(question)
        if (
            any(pattern in normalized_question for pattern in self.COMPLEX_PATTERNS)
            or re.search(
                # ponytail: operand up to six tokens; widen with longer-query evidence.
                r"\bkhac\s+(?:[^\s,.!?;:]+\s+){1,6}(?:"
                r"the nao|ra sao"
                r"|(?:o\s+)?(?:vai tro|diem|dac diem|khia canh|duong truyen)"
                r"\s+(?:nao|gi|the nao|ra sao)"
                r"|(?<!o )cho\s+(?:nao|gi|the nao|ra sao)"
                r")\b",
                normalized_question,
            )
        ):
            return RouteDecision("deepseek", "Câu hỏi cần phân tích hoặc tổng hợp.")
        return RouteDecision("local", "Câu hỏi thông thường; ưu tiên Qwen local.")
