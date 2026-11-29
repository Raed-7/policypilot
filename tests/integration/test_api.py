import json

import pytest
from fastapi.testclient import TestClient

from policypilot.analytics import InteractionLog
from policypilot.api.main import create_app
from tests.conftest import SAMPLE_DOCS


@pytest.fixture
def client(indexed_pipeline):
    with TestClient(create_app(indexed_pipeline, InteractionLog())) as c:
        yield c


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["provider"] == "extractive"
    assert body["documents"] == 7
    assert body["chunks"] > 0


def test_list_documents(client):
    docs = client.get("/documents").json()
    assert {d["source"] for d in docs} >= {"employee-handbook.pdf", "remote-work-policy.md"}


def test_ask_returns_answer_with_citations(client):
    r = client.post("/ask", json={"question": "How many days of annual leave do full-time employees get?"})
    assert r.status_code == 200
    body = r.json()
    assert body["answerable"]
    assert "25 days" in body["answer"]
    assert body["citations"] and all(c["cited"] for c in body["citations"])
    assert body["citations"][0]["source"] == "employee-handbook.pdf"
    assert body["citations"][0]["page"] == 3
    assert len(body["sources"]) >= len(body["citations"])
    assert all(s["confidence"] in {"high", "medium", "low"} and 0 <= s["support"] <= 1 for s in body["sources"])


def test_ask_uses_history_for_follow_ups(client):
    first = "How many days of annual leave do full-time employees get?"
    r = client.post("/ask", json={"question": "What about part-time staff?", "history": [first]})
    assert r.status_code == 200
    body = r.json()
    assert first in body["search_query"]
    assert client.post("/ask", json={"question": "What about part-time staff?"}).json()["search_query"] == (
        "What about part-time staff?"
    )


def test_ask_stream_sends_sources_text_and_final_answer(client):
    question = "How many days of annual leave do full-time employees get?"
    with client.stream("POST", "/ask/stream", json={"question": question}) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("application/x-ndjson")
        events = [json.loads(line) for line in r.iter_lines() if line]
    assert events[0]["type"] == "sources" and events[0]["passes_gate"]
    assert all(s["support"] is not None for s in events[0]["sources"])
    deltas = [e for e in events if e["type"] == "delta"]
    assert deltas
    final = events[-1]
    assert final["type"] == "answer"
    assert "".join(d["text"] for d in deltas).strip() == final["answer"]
    assert final == {"type": "answer", **client.post("/ask", json={"question": question}).json()} | {
        "latency_ms": final["latency_ms"],
        "interaction_id": final["interaction_id"],
    }


def test_ask_validates_input(client):
    assert client.post("/ask", json={"question": ""}).status_code == 422
    assert client.post("/ask", json={"question": "x", "top_k": 100}).status_code == 422


def test_search(client):
    r = client.post("/search", json={"query": "passwords at least 14 characters", "top_k": 3})
    results = r.json()["results"]
    assert 0 < len(results) <= 3
    assert results[0]["source"] == "information-security-policy.md"


def test_upload_and_delete_document(client):
    files = [("files", ("gym-policy.md", b"# Gym Policy\n\nEmployees get a gym subsidy of \xc2\xa320 per month.", "text/markdown"))]
    r = client.post("/documents", files=files)
    assert r.status_code == 201
    doc = r.json()["documents"][0]
    assert doc["status"] == "indexed" and doc["chunks"] >= 1

    answer = client.post("/ask", json={"question": "How much is the gym subsidy per month?"}).json()
    assert "£20" in answer["answer"]
    assert answer["citations"][0]["source"] == "gym-policy.md"

    assert client.delete(f"/documents/{doc['doc_id']}").status_code == 200
    assert client.delete(f"/documents/{doc['doc_id']}").status_code == 404


def test_upload_rejects_unsupported_and_empty_files(client):
    r = client.post("/documents", files=[("files", ("data.xlsx", b"binary", "application/octet-stream"))])
    assert r.status_code == 422
    r = client.post(
        "/documents",
        files=[("files", ("empty.txt", b"   ", "text/plain")), ("files", ("ok.txt", b"Valid policy text here.", "text/plain"))],
    )
    assert r.status_code == 201
    assert r.json()["errors"][0]["source"] == "empty.txt"


def test_evaluation_endpoint_without_results(client):
    assert client.get("/evaluation").status_code == 404


def test_formats(client):
    assert ".pdf" in client.get("/formats").json()["extensions"]


def test_ask_reports_question_language(client):
    body = client.post("/ask", json={"question": "كم يوم إجازة سنوية أحصل عليها؟"}).json()
    assert body["language"] == "ar"
    assert any("Translation is turned off" in w for w in body["warnings"])
    assert client.post("/ask", json={"question": "How much is the home office allowance?"}).json()["language"] == "en"


def test_feedback_and_insights(client):
    answered = client.post("/ask", json={"question": "How many days of annual leave do full-time employees get?"}).json()
    assert answered["interaction_id"]
    r = client.post("/feedback", json={"interaction_id": answered["interaction_id"], "helpful": False, "comment": "Too long"})
    assert r.status_code == 201
    for _ in range(2):
        client.post("/ask", json={"question": "zebra quantum spaceship telescope", "threshold": 0.9})

    insights = client.get("/insights").json()
    assert insights["totals"]["questions"] == 3
    assert insights["totals"]["unanswered"] == 2
    assert insights["totals"]["helpful_rate"] == 0.0
    assert insights["unanswered"][0]["count"] == 2
    assert insights["not_helpful"][0]["comment"] == "Too long"
    assert insights["topics"][0]["topic"] == "Halden Analytics Employee Handbook"


def test_feedback_for_unknown_answer_is_rejected(client):
    assert client.post("/feedback", json={"interaction_id": "missing", "helpful": True}).status_code == 404


def test_streamed_answers_are_logged(client):
    with client.stream("POST", "/ask/stream", json={"question": "How much can I claim for a home desk and chair?"}) as r:
        final = [json.loads(line) for line in r.iter_lines() if line][-1]
    assert final["interaction_id"]
    assert client.get("/insights").json()["totals"]["questions"] == 1


def test_insights_unavailable_when_logging_is_off(indexed_pipeline):
    with TestClient(create_app(indexed_pipeline)) as c:
        assert c.get("/insights").status_code == 404
        assert c.post("/ask", json={"question": "How much is the home office allowance?"}).json()["interaction_id"] is None
