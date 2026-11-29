import pytest

from policypilot.llm import LLMError
from policypilot.language import REFUSALS
from policypilot.pipeline import PolicyPilot
from policypilot.prompts import REFUSAL
from tests.conftest import SAMPLE_DOCS


def test_ingest_directory_indexes_all_documents(indexed_pipeline):
    docs = indexed_pipeline.documents()
    assert len(docs) == 7
    assert all(d["chunks"] > 0 for d in docs)
    handbook = next(d for d in docs if d["source"] == "employee-handbook.pdf")
    assert handbook["pages"] == 5


def test_reingesting_unchanged_document_is_a_no_op(indexed_pipeline):
    before = indexed_pipeline.store.count()
    result = indexed_pipeline.ingest_bytes((SAMPLE_DOCS / "code-of-conduct.md").read_bytes(), "code-of-conduct.md")
    assert result.status == "unchanged"
    assert indexed_pipeline.store.count() == before


def test_updated_document_replaces_previous_version(indexed_pipeline):
    original = indexed_pipeline.store.count()
    result = indexed_pipeline.ingest_bytes(b"# Code of Conduct\n\nGifts up to \xc2\xa3100 are fine.", "code-of-conduct.md")
    assert result.status == "indexed"
    sources = [d["source"] for d in indexed_pipeline.documents()]
    assert sources.count("code-of-conduct.md") == 1
    assert indexed_pipeline.store.count() < original


def test_answer_cites_correct_page(indexed_pipeline):
    answer = indexed_pipeline.ask("What is the mileage rate per mile for business miles?")
    assert answer.answerable
    assert "45p" in answer.answer
    assert any(c.source == "expenses-and-travel-policy.pdf" and c.page == 2 for c in answer.citations)
    assert set(answer.latency_ms) == {"retrieval", "generation", "total"}


def test_citations_carry_support_and_confidence(indexed_pipeline):
    answer = indexed_pipeline.ask("What is the mileage rate per mile for business miles?")
    assert len(answer.support) == len(answer.contexts)
    for citation in answer.citations:
        assert citation.support == answer.support[citation.index - 1]
        assert citation.confidence in {"high", "medium", "low"}
    assert max(c.support for c in answer.citations) == pytest.approx(answer.confidence, abs=1e-4)


def test_unrelated_question_is_refused(indexed_pipeline):
    answer = indexed_pipeline.ask("zebra quantum spaceship telescope", evidence_threshold=0.5)
    assert not answer.answerable
    assert answer.answer == REFUSAL
    assert answer.citations == []


def test_empty_index_refuses(pipeline):
    answer = pipeline.ask("How much annual leave do I get?")
    assert not answer.answerable
    assert answer.contexts == []


def test_delete_document(indexed_pipeline):
    doc = indexed_pipeline.documents()[0]
    assert indexed_pipeline.delete_document(doc["doc_id"]) == doc["chunks"]
    assert doc["doc_id"] not in {d["doc_id"] for d in indexed_pipeline.documents()}


class FailingProvider:
    name, model = "groq", "llama"

    def complete(self, system, prompt):
        raise LLMError("HTTP 503")


class EchoProvider:
    name, model = "fake", "fake-1"

    def __init__(self, reply):
        self.reply = reply

    def complete(self, system, prompt):
        return self.reply


@pytest.fixture
def llm_pipeline(settings, embedder, store):
    def make(provider):
        pp = PolicyPilot(settings, embedder=embedder, store=store, llm=provider)
        pp.ingest_directory(SAMPLE_DOCS)
        return pp

    return make


def test_llm_failure_falls_back_to_extractive(llm_pipeline):
    answer = llm_pipeline(FailingProvider()).ask("What is the mileage rate per mile?")
    assert answer.provider == "extractive"
    assert answer.answerable
    assert any("groq unavailable" in w for w in answer.warnings)


def test_llm_refusal_is_respected(llm_pipeline):
    answer = llm_pipeline(EchoProvider(REFUSAL)).ask("What is the mileage rate per mile?")
    assert not answer.answerable
    assert answer.citations == []


def test_llm_answer_without_citations_is_flagged(llm_pipeline):
    answer = llm_pipeline(EchoProvider("It is 45p per mile.")).ask("What is the mileage rate per mile?")
    assert answer.answerable
    assert answer.provider == "fake"
    assert answer.warnings


class StreamingProvider:
    name, model = "fake", "stream-1"

    def __init__(self, pieces, fail_after=None):
        self.pieces, self.fail_after = pieces, fail_after

    def complete(self, system, prompt):
        return "".join(self.pieces)

    def stream(self, system, prompt):
        for i, piece in enumerate(self.pieces):
            if self.fail_after is not None and i == self.fail_after:
                raise LLMError("connection reset")
            yield piece


def test_ask_stream_event_order(indexed_pipeline):
    events = list(indexed_pipeline.ask_stream("What is the mileage rate per mile for business miles?"))
    assert events[0]["type"] == "sources"
    assert events[-1]["type"] == "answer"
    assert {e["type"] for e in events[1:-1]} == {"delta"}
    streamed = "".join(e["text"] for e in events[1:-1]).strip()
    assert streamed == events[-1]["answer"].answer


def test_llm_tokens_are_streamed(llm_pipeline):
    pp = llm_pipeline(StreamingProvider(["You can claim ", "45p per mile ", "[1]."]))
    events = list(pp.ask_stream("What is the mileage rate per mile?"))
    assert [e["text"] for e in events if e["type"] == "delta"] == ["You can claim ", "45p per mile ", "[1]."]
    answer = events[-1]["answer"]
    assert answer.answer == "You can claim 45p per mile [1]."
    assert [c.index for c in answer.citations] == [1]


def test_stream_failure_after_first_token_keeps_partial_answer(llm_pipeline):
    pp = llm_pipeline(StreamingProvider(["45p per mile [1].", " More"], fail_after=1))
    answer = pp.ask("What is the mileage rate per mile?")
    assert answer.answer == "45p per mile [1]."
    assert answer.provider == "fake"
    assert any("stopped early" in w for w in answer.warnings)


def test_stream_failure_before_first_token_falls_back(llm_pipeline):
    pp = llm_pipeline(StreamingProvider(["unused"], fail_after=0))
    answer = pp.ask("What is the mileage rate per mile?")
    assert answer.provider == "extractive"
    assert answer.answerable


class DictTranslator:
    def __init__(self, to_english):
        self.to_english = to_english

    def translate(self, texts, source, target):
        if target == "en":
            return [self.to_english[t] for t in texts]
        return [f"AR({t})" for t in texts]


def arabic_pipeline(settings, embedder, store, translator):
    pp = PolicyPilot(settings, embedder=embedder, store=store, llm=None, translator=translator)
    pp.ingest_directory(SAMPLE_DOCS)
    return pp


def test_arabic_question_gets_translated_cited_answer(settings, embedder, store):
    question = "كم يوم إجازة سنوية يحصل عليها الموظف بدوام كامل؟"
    translator = DictTranslator({question: "How many days of annual leave do full-time employees get?"})
    answer = arabic_pipeline(settings, embedder, store, translator).ask(question)
    assert answer.language == "ar"
    assert answer.search_query == "How many days of annual leave do full-time employees get?"
    assert answer.answerable
    assert "25 days" in answer.answer_original
    assert answer.answer.startswith("AR(")
    assert answer.citations and f"[{answer.citations[0].index}]" in answer.answer


def test_arabic_question_without_evidence_is_refused_in_arabic(settings, embedder, store):
    question = "هل يمكنني إحضار كلبي إلى المكتب؟"
    translator = DictTranslator({question: "zebra quantum spaceship telescope"})
    answer = arabic_pipeline(settings, embedder, store, translator).ask(question, evidence_threshold=0.5)
    assert not answer.answerable
    assert answer.answer == REFUSALS["ar"]
    assert answer.answer_original is None


def test_arabic_follow_up_uses_translated_history(settings, embedder, store):
    first, follow_up = "ما هو بدل الأميال لاستخدام سيارتي؟", "وماذا بعد 10000 ميل؟"
    translator = DictTranslator(
        {first: "What is the mileage rate for using my own car?", follow_up: "And after 10,000 miles?"}
    )
    answer = arabic_pipeline(settings, embedder, store, translator).ask(follow_up, history=[first])
    assert answer.search_query == "What is the mileage rate for using my own car? And after 10,000 miles?"


def test_arabic_without_translator_warns(settings, embedder, store):
    answer = arabic_pipeline(settings, embedder, store, None).ask("كم يوم إجازة سنوية أحصل عليها؟")
    assert answer.language == "ar"
    assert any("Translation is turned off" in w for w in answer.warnings)


def test_arabic_history_is_translated_for_english_follow_ups(settings, embedder, store):
    first = "ما هو بدل الأميال لاستخدام سيارتي؟"
    translator = DictTranslator({first: "What is the mileage rate for using my own car?"})
    answer = arabic_pipeline(settings, embedder, store, translator).ask("And after 10,000 miles?", history=[first])
    assert answer.search_query == "What is the mileage rate for using my own car? And after 10,000 miles?"
