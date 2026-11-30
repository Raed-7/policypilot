import re
from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np

from policypilot.embeddings import Embedder
from policypilot.lexical import tokenize
from policypilot.llm.base import LLMProvider, stream_text
from policypilot.models import RetrievedChunk
from policypilot.prompts import REFUSAL, SYSTEM_PROMPT, build_user_prompt

_CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


@dataclass
class Generation:
    text: str
    provider: str
    model: str


def extract_citations(text: str, n_contexts: int) -> list[int]:
    """Return the distinct, valid 1-based context numbers cited in `text`, in order of first use."""
    seen: list[int] = []
    for group in _CITATION.findall(text):
        for raw in group.split(","):
            number = int(raw)
            if 1 <= number <= n_contexts and number not in seen:
                seen.append(number)
    return seen


def answer_segments(text: str) -> list[str]:
    """Split an answer into its cited sentences, keeping each citation with the sentence it supports."""
    return [part for part in re.split(r"(?<=[\].!?])\s+(?!\[)", text.strip()) if part]


def strip_citations(text: str) -> str:
    return re.sub(r"\s+([.,;:])", r"\1", _CITATION.sub("", text)).strip()


def is_refusal(text: str) -> bool:
    normalised = text.strip().strip('"').lower()
    return normalised.startswith(REFUSAL.lower()[:30]) or normalised.startswith("i don't have enough information")


class LLMGenerator:
    def __init__(self, provider: LLMProvider):
        self.provider = provider

    def generate(self, question: str, contexts: list[RetrievedChunk]) -> Generation:
        if not contexts:
            return Generation(REFUSAL, self.provider.name, self.provider.model)
        text = self.provider.complete(SYSTEM_PROMPT, build_user_prompt(question, contexts))
        return Generation(text, self.provider.name, self.provider.model)

    def stream(self, question: str, contexts: list[RetrievedChunk], language: str = "English") -> Iterator[str]:
        yield from stream_text(self.provider, SYSTEM_PROMPT, build_user_prompt(question, contexts, language))


@dataclass
class EvidenceAnalysis:
    candidates: list[tuple[int, int, str]]
    semantic: np.ndarray
    scores: np.ndarray
    vectors: np.ndarray

    @property
    def best_similarity(self) -> float:
        return float(self.semantic.max()) if len(self.semantic) else 0.0

    def support(self, context_number: int) -> float:
        """Best similarity between the question and any sentence of the given (1-based) context."""
        values = [float(self.semantic[i]) for i, (ctx, _, _) in enumerate(self.candidates) if ctx == context_number]
        return max(values, default=0.0)


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")


class ExtractiveGenerator:
    """Answers by selecting the retrieved sentences most similar to the question.

    Deterministic and key-free: every sentence it returns is verbatim from a source,
    so the output is grounded by construction. The same sentence scores drive the
    pipeline's answerability check.
    """

    name = "extractive"
    model = "sentence-selection"

    def __init__(self, embedder: Embedder, max_sentences: int = 3, margin: float = 0.15, lexical_weight: float = 0.25):
        self.embedder = embedder
        self.max_sentences = max_sentences
        self.margin = margin
        self.lexical_weight = lexical_weight

    @staticmethod
    def _candidates(contexts: list[RetrievedChunk]) -> list[tuple[int, int, str]]:
        candidates = []
        for ctx_index, item in enumerate(contexts, start=1):
            text = item.chunk.text
            if item.chunk.heading and text.startswith(item.chunk.heading + ": "):
                text = text[len(item.chunk.heading) + 2 :]
            # Headings stay attached to the sentence after them for scoring, which helps
            # matching, and are dropped when the sentence is quoted.
            for pos, sentence in enumerate(part.strip() for part in _SENTENCE_END.split(text)):
                if len(sentence.split()) >= 4 and sentence.rstrip()[-1] in ".!?:;)\"'":
                    candidates.append((ctx_index, pos, sentence))
        return candidates

    @staticmethod
    def _quote(sentence: str) -> str:
        lines = [line.strip() for line in sentence.split("\n") if line.strip()]
        while len(lines) > 1 and len(lines[0].split()) <= 8 and lines[0][-1] not in ".!?:;":
            lines.pop(0)
        return " ".join(lines)

    def analyse(self, question: str, contexts: list[RetrievedChunk]) -> EvidenceAnalysis:
        candidates = self._candidates(contexts)
        if not candidates:
            empty = np.zeros(0, dtype=np.float32)
            return EvidenceAnalysis([], empty, empty, np.zeros((0, self.embedder.dimension), dtype=np.float32))
        query_vec = self.embedder.embed_query(question)
        vectors = self.embedder.embed_documents([s for _, _, s in candidates])
        semantic = vectors @ query_vec
        query_terms = set(tokenize(question))
        lexical = np.array(
            [len(query_terms & set(tokenize(s))) / len(query_terms) if query_terms else 0.0 for _, _, s in candidates]
        )
        rank_prior = np.array([0.02 * (len(contexts) - ctx) / len(contexts) for ctx, _, _ in candidates])
        return EvidenceAnalysis(candidates, semantic, semantic + self.lexical_weight * lexical + rank_prior, vectors)

    def generate(
        self, question: str, contexts: list[RetrievedChunk], analysis: EvidenceAnalysis | None = None
    ) -> Generation:
        analysis = analysis or self.analyse(question, contexts)
        if not analysis.candidates:
            return Generation(REFUSAL, self.name, self.model)

        scores, vectors, candidates = analysis.scores, analysis.vectors, analysis.candidates
        order = np.argsort(-scores)
        best = scores[order[0]]
        chosen: list[int] = []
        for idx in order:
            if len(chosen) >= self.max_sentences or scores[idx] < best - self.margin:
                break
            if any(float(vectors[idx] @ vectors[j]) > 0.92 for j in chosen):
                continue
            chosen.append(int(idx))

        chosen.sort(key=lambda i: (candidates[i][0], candidates[i][1]))
        parts = []
        for i in chosen:
            ctx_index, _, sentence = candidates[i]
            sentence = self._quote(sentence).rstrip()
            if sentence[-1] not in ".!?":
                sentence += "."
            parts.append(f"{sentence} [{ctx_index}]")
        return Generation(" ".join(parts), self.name, self.model)
