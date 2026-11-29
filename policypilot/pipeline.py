import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from policypilot.chunking import chunk_document
from policypilot.config import Settings, get_settings
from policypilot.conversation import contextualise
from policypilot.embeddings import Embedder, SentenceTransformerEmbedder
from policypilot.generation import ExtractiveGenerator, LLMGenerator, answer_segments, extract_citations, is_refusal
from policypilot.ingestion import load_directory
from policypilot.language import (
    LANGUAGE_NAMES,
    REFUSALS,
    MarianTranslator,
    Translator,
    detect_language,
    translate_answer,
    translation_candidates,
)
from policypilot.ingestion.loaders import load_bytes
from policypilot.llm import LLMError, LLMProvider, build_provider
from policypilot.models import Document, RetrievedChunk
from policypilot.prompts import REFUSAL
from policypilot.retrieval import CrossEncoderReranker, Mode, Reranker, Retriever
from policypilot.vectorstore import VectorStore

logger = logging.getLogger(__name__)


@dataclass
class Citation:
    index: int
    chunk_id: str
    doc_id: str
    source: str
    title: str
    page: int | None
    heading: str
    score: float
    text: str
    support: float
    confidence: str


def confidence_label(support: float, threshold: float) -> str:
    if support >= threshold + 0.1:
        return "high"
    if support >= threshold:
        return "medium"
    return "low"


@dataclass
class Answer:
    question: str
    search_query: str
    answer: str
    answerable: bool
    citations: list[Citation]
    contexts: list[RetrievedChunk]
    provider: str
    model: str
    confidence: float
    latency_ms: dict[str, float] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    support: list[float] = field(default_factory=list)
    language: str = "en"
    answer_original: str | None = None


@dataclass
class IngestResult:
    doc_id: str
    source: str
    title: str
    chunks: int
    status: str


class PolicyPilot:
    def __init__(
        self,
        settings: Settings | None = None,
        embedder: Embedder | None = None,
        store: VectorStore | None = None,
        llm: LLMProvider | None | str = "from_settings",
        reranker: Reranker | None | str = "from_settings",
        translator: Translator | None | str = "from_settings",
    ):
        self.settings = settings or get_settings()
        self.embedder = embedder or SentenceTransformerEmbedder(
            self.settings.embedding_model, batch_size=self.settings.embedding_batch_size
        )
        self.store = store or VectorStore(self.settings.chroma_dir, self.settings.collection_name)
        if reranker == "from_settings":
            reranker = CrossEncoderReranker(self.settings.reranker_model) if self.settings.reranker_model else None
        self.retriever = Retriever(self.store, self.embedder, reranker=reranker, rerank_depth=self.settings.rerank_depth)
        provider = build_provider(self.settings) if llm == "from_settings" else llm
        self.llm_generator = LLMGenerator(provider) if provider else None
        self.extractive = ExtractiveGenerator(self.embedder)
        if translator == "from_settings":
            translator = MarianTranslator() if self.settings.translation else None
        self.translator = translator
        self._translated: dict[str, str] = {}

    def _to_english(self, text: str) -> str:
        language = detect_language(text)
        if language == "en" or not self.translator:
            return text
        if text not in self._translated:
            self._translated[text] = self.translator.translate([text], language, "en")[0]
        return self._translated[text]

    def _output_segments(self, english: str, language: str) -> Iterator[str]:
        if language == "en" or not self.translator:
            yield from answer_segments(english)
        else:
            yield from translate_answer(english, self.translator, language)

    @property
    def provider_name(self) -> str:
        return self.llm_generator.provider.name if self.llm_generator else self.extractive.name

    @property
    def model_name(self) -> str:
        return self.llm_generator.provider.model if self.llm_generator else self.extractive.model

    def ingest(self, document: Document, refresh: bool = True) -> IngestResult:
        if self.store.has_document(document.doc_id):
            existing = next(d for d in self.store.documents() if d["doc_id"] == document.doc_id)
            return IngestResult(document.doc_id, document.source, document.title, existing["chunks"], "unchanged")
        for existing in self.store.documents():
            if existing["source"] == document.source:
                self.store.delete_document(existing["doc_id"])
        chunks = chunk_document(
            document, self.settings.chunk_size, self.settings.chunk_overlap, self.settings.chunk_strategy
        )
        embeddings = self.embedder.embed_documents([c.text for c in chunks])
        self.store.add(chunks, embeddings)
        if refresh:
            self.retriever.refresh()
        return IngestResult(document.doc_id, document.source, document.title, len(chunks), "indexed")

    def ingest_bytes(self, data: bytes, filename: str) -> IngestResult:
        return self.ingest(load_bytes(data, filename))

    def ingest_directory(self, directory: str | Path) -> list[IngestResult]:
        results = [self.ingest(doc, refresh=False) for doc in load_directory(directory)]
        self.retriever.refresh()
        return results

    def delete_document(self, doc_id: str) -> int:
        removed = self.store.delete_document(doc_id)
        self.retriever.refresh()
        return removed

    def documents(self) -> list[dict]:
        return self.store.documents()

    def search(self, query: str, top_k: int | None = None, threshold: float | None = None, mode: Mode | None = None):
        return self.retriever.retrieve(
            query,
            k=top_k or self.settings.top_k,
            threshold=self.settings.score_threshold if threshold is None else threshold,
            mode=mode or self.settings.retrieval_mode,
        )

    def ask(
        self,
        question: str,
        top_k: int | None = None,
        threshold: float | None = None,
        mode: Mode | None = None,
        evidence_threshold: float | None = None,
        history: list[str] | None = None,
    ) -> Answer:
        *_, final = self.ask_stream(question, top_k, threshold, mode, evidence_threshold, history)
        return final["answer"]

    def ask_stream(
        self,
        question: str,
        top_k: int | None = None,
        threshold: float | None = None,
        mode: Mode | None = None,
        evidence_threshold: float | None = None,
        history: list[str] | None = None,
    ) -> Iterator[dict]:
        """Answer a question as a sequence of events.

        Yields a ``sources`` event once retrieval and the evidence gate are done, ``delta``
        events carrying pieces of the answer text, and a final ``answer`` event with the
        complete :class:`Answer`.
        """
        started = time.perf_counter()
        warnings: list[str] = []
        language = detect_language(question)
        min_evidence = self.settings.evidence_threshold if evidence_threshold is None else evidence_threshold
        rewriter = self.llm_generator.provider if self.llm_generator else None
        candidates, earlier = [question], list(history or [])
        if language != "en":
            if self.translator:
                n = self.settings.translation_candidates
                candidates = translation_candidates(self.translator, question, language, "en", n)
                earlier = [self._to_english(h) for h in earlier]
            else:
                warnings.append("Translation is turned off, so the question was searched as written.")

        best = None
        for candidate in candidates:
            query = contextualise(candidate, earlier, rewriter)
            contexts = self.search(query, top_k, threshold, mode)
            analysis = self.extractive.analyse(query, contexts) if contexts else None
            evidence = analysis.best_similarity if analysis else 0.0
            if best is None or evidence > best[3]:
                best = (query, contexts, analysis, evidence)
        query, contexts, analysis, evidence = best
        support_scores = [round(analysis.support(i), 4) if analysis else 0.0 for i in range(1, len(contexts) + 1)]
        passes_gate = bool(contexts) and evidence >= min_evidence
        retrieved_at = time.perf_counter()
        yield {
            "type": "sources",
            "language": language,
            "search_query": query,
            "contexts": contexts,
            "support": support_scores,
            "confidence": round(evidence, 4),
            "passes_gate": passes_gate,
        }

        translate_output = language != "en" and self.translator is not None
        provider, model = self.provider_name, self.model_name
        original: str | None = None
        if not passes_gate:
            text = REFUSAL
            yield {"type": "delta", "text": REFUSALS.get(language, REFUSAL)}
        elif self.llm_generator:
            pieces: list[str] = []
            try:
                for piece in self.llm_generator.stream(query, contexts, LANGUAGE_NAMES.get(language, "English")):
                    pieces.append(piece)
                    yield {"type": "delta", "text": piece}
                text = "".join(pieces).strip()
            except LLMError as exc:
                logger.warning("LLM generation failed: %s", exc)
                if pieces:
                    text = "".join(pieces).strip()
                    warnings.append(f"{self.llm_generator.provider.name} stopped early ({exc}); the answer may be incomplete.")
                else:
                    warnings.append(f"{self.llm_generator.provider.name} unavailable ({exc}); showing extractive answer.")
                    result = self.extractive.generate(query, contexts, analysis)
                    provider, model = result.provider, result.model
                    original, text = result.text, ""
                    for segment in self._output_segments(result.text, language if translate_output else "en"):
                        text += segment + " "
                        yield {"type": "delta", "text": segment + " "}
                    text = text.strip()
        else:
            english = self.extractive.generate(query, contexts, analysis).text
            if translate_output and not is_refusal(english):
                original = english
            text = ""
            for segment in self._output_segments(english, language if original else "en"):
                text += segment + " "
                yield {"type": "delta", "text": segment + " "}
            text = text.strip()

        answerable = bool(contexts) and not is_refusal(text) and not is_refusal(original or "")
        citations = []
        if answerable:
            for number in extract_citations(text, len(contexts)):
                item = contexts[number - 1]
                c = item.chunk
                support = support_scores[number - 1]
                citations.append(
                    Citation(
                        index=number,
                        chunk_id=c.chunk_id,
                        doc_id=c.doc_id,
                        source=c.source,
                        title=c.title,
                        page=c.page,
                        heading=c.heading,
                        score=round(item.dense_score, 4),
                        text=c.text,
                        support=support,
                        confidence=confidence_label(support, min_evidence),
                    )
                )
            if not citations:
                warnings.append("The answer did not cite any source; verify it against the excerpts below.")
        else:
            text, original = REFUSALS.get(language, REFUSAL), None

        finished = time.perf_counter()
        yield {
            "type": "answer",
            "answer": Answer(
                question=question,
                search_query=query,
                answer=text,
                answerable=answerable,
                citations=citations,
                contexts=contexts,
                provider=provider,
                model=model,
                confidence=round(evidence, 4),
                latency_ms={
                    "retrieval": round((retrieved_at - started) * 1000, 1),
                    "generation": round((finished - retrieved_at) * 1000, 1),
                    "total": round((finished - started) * 1000, 1),
                },
                warnings=warnings,
                support=support_scores,
                language=language,
                answer_original=original,
            ),
        }
