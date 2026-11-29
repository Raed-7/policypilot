from collections.abc import Iterator
from typing import Protocol, runtime_checkable


class LLMError(RuntimeError):
    pass


class LLMProvider(Protocol):
    name: str
    model: str

    def complete(self, system: str, prompt: str) -> str: ...


@runtime_checkable
class StreamingLLMProvider(LLMProvider, Protocol):
    def stream(self, system: str, prompt: str) -> Iterator[str]: ...


def stream_text(provider: LLMProvider, system: str, prompt: str) -> Iterator[str]:
    """Yield the response in pieces, using the provider's streaming API when it has one."""
    if isinstance(provider, StreamingLLMProvider):
        yield from provider.stream(system, prompt)
    else:
        yield provider.complete(system, prompt)
