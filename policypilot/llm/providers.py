import json
from collections.abc import Iterator

import httpx

from policypilot.llm.base import LLMError


def _post(url: str, payload: dict, headers: dict, timeout: float) -> dict:
    try:
        response = httpx.post(url, json=payload, headers=headers, timeout=timeout)
    except httpx.HTTPError as exc:
        raise LLMError(f"request failed: {exc}") from exc
    if response.status_code >= 400:
        raise LLMError(f"HTTP {response.status_code}: {response.text[:300]}")
    return response.json()


def _stream_lines(url: str, payload: dict, headers: dict, timeout: float) -> Iterator[str]:
    try:
        with httpx.stream("POST", url, json=payload, headers=headers, timeout=timeout) as response:
            if response.status_code >= 400:
                response.read()
                raise LLMError(f"HTTP {response.status_code}: {response.text[:300]}")
            for line in response.iter_lines():
                if line.strip():
                    yield line
    except httpx.HTTPError as exc:
        raise LLMError(f"request failed: {exc}") from exc


def _sse_events(lines: Iterator[str]) -> Iterator[dict]:
    for line in lines:
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        try:
            yield json.loads(data)
        except json.JSONDecodeError as exc:
            raise LLMError(f"malformed stream event: {data[:200]}") from exc


class GroqProvider:
    name = "groq"
    url = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(self, api_key: str, model: str, temperature: float = 0.0, timeout: float = 60.0):
        if not api_key:
            raise LLMError("GROQ_API_KEY is not set")
        self.model, self._key, self._temperature, self._timeout = model, api_key, temperature, timeout

    def _payload(self, system: str, prompt: str, stream: bool) -> dict:
        return {
            "model": self.model,
            "temperature": self._temperature,
            "stream": stream,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        }

    def complete(self, system: str, prompt: str) -> str:
        data = _post(self.url, self._payload(system, prompt, False), {"Authorization": f"Bearer {self._key}"}, self._timeout)
        try:
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError) as exc:
            raise LLMError(f"unexpected response: {data}") from exc

    def stream(self, system: str, prompt: str) -> Iterator[str]:
        lines = _stream_lines(self.url, self._payload(system, prompt, True), {"Authorization": f"Bearer {self._key}"}, self._timeout)
        for event in _sse_events(lines):
            choices = event.get("choices") or [{}]
            text = (choices[0].get("delta") or {}).get("content")
            if text:
                yield text


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str, temperature: float = 0.0, timeout: float = 60.0):
        if not api_key:
            raise LLMError("GEMINI_API_KEY is not set")
        self.model, self._key, self._temperature, self._timeout = model, api_key, temperature, timeout

    base_url = "https://generativelanguage.googleapis.com/v1beta/models"

    def _payload(self, system: str, prompt: str) -> dict:
        return {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": self._temperature},
        }

    @staticmethod
    def _text(data: dict) -> str:
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)

    def complete(self, system: str, prompt: str) -> str:
        url = f"{self.base_url}/{self.model}:generateContent"
        data = _post(url, self._payload(system, prompt), {"x-goog-api-key": self._key}, self._timeout)
        try:
            return self._text(data).strip()
        except (KeyError, IndexError) as exc:
            raise LLMError(f"unexpected response: {data}") from exc

    def stream(self, system: str, prompt: str) -> Iterator[str]:
        url = f"{self.base_url}/{self.model}:streamGenerateContent?alt=sse"
        for event in _sse_events(_stream_lines(url, self._payload(system, prompt), {"x-goog-api-key": self._key}, self._timeout)):
            try:
                text = self._text(event)
            except (KeyError, IndexError):
                continue
            if text:
                yield text


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str, model: str, temperature: float = 0.0, timeout: float = 120.0):
        self.model, self._url, self._temperature, self._timeout = model, base_url.rstrip("/"), temperature, timeout

    def _payload(self, system: str, prompt: str, stream: bool) -> dict:
        return {
            "model": self.model,
            "stream": stream,
            "options": {"temperature": self._temperature},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        }

    def complete(self, system: str, prompt: str) -> str:
        data = _post(f"{self._url}/api/chat", self._payload(system, prompt, False), {}, self._timeout)
        try:
            return data["message"]["content"].strip()
        except KeyError as exc:
            raise LLMError(f"unexpected response: {data}") from exc

    def stream(self, system: str, prompt: str) -> Iterator[str]:
        for line in _stream_lines(f"{self._url}/api/chat", self._payload(system, prompt, True), {}, self._timeout):
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise LLMError(f"malformed stream event: {line[:200]}") from exc
            if event.get("error"):
                raise LLMError(str(event["error"]))
            text = (event.get("message") or {}).get("content")
            if text:
                yield text
