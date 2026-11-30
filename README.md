# PolicyPilot

[![CI](https://github.com/Raed-7/policypilot/actions/workflows/ci.yml/badge.svg)](https://github.com/Raed-7/policypilot/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**Grounded answers to employee policy questions, with page-level citations and honest refusals.**

Staff lose time hunting through handbooks, expense rules and IT policies, and HR teams answer the same questions every week. PolicyPilot indexes a company's policy documents (PDF, Word, web pages, Markdown or plain text) and answers questions in English or Arabic, including follow-up questions such as "and for part-time staff?". Every answer quotes the source document and page with a confidence score, and when the documents don't cover a question it says so instead of guessing. HR teams see what staff are asking and which questions the policies don't answer yet.

![Answer with citation](docs/images/answer.png)

## Highlights

- **Retrieval pipeline written from scratch**: loading, cleaning, sentence-aware chunking, embeddings, ChromaDB storage, BM25 keyword search, reciprocal rank fusion and optional cross-encoder re-ranking. No orchestration framework.
- **Citations you can check**: answers cite numbered excerpts, citations are validated against what was retrieved, each citation carries a confidence score, and the UI shows the quoted sentence highlighted in its source passage with document title and page.
- **Streams answers**: `/ask/stream` sends the sources as soon as retrieval finishes, then the answer as it is written, token by token from Groq, Gemini or Ollama.
- **Refuses when the evidence isn't there**: a sentence-level evidence gate runs before generation. On the evaluation set it refused 10 out of 10 unanswerable questions.
- **Understands follow-ups**: short questions that lean on the previous turn are rewritten into standalone queries, which took answer rate on a two-turn test set from 20% to 100%.
- **Arabic and English**: ask in Arabic about English policies and get a cited answer in Arabic, with the English original one click away. Translation runs offline with OPUS-MT models; Arabic questions found the right passage in the top five 100% of the time, against 36% when searched untranslated.
- **Insights for HR**: staff rate answers as helpful or not, and an insights view shows question volume, answer rate, the most-asked policies, unhelpful answers with comments, and the questions the documents could not answer, grouped across both languages. Stored in SQLite.
- **Measured, not guessed**: a labelled set of 70 questions plus 36 in Arabic, a 96-configuration grid over embedding model, chunking strategy, chunk size, overlap, retrieval mode and re-ranker, and threshold calibration. The defaults come from these results.
- **Works without an API key**: pluggable Groq, Gemini and Ollama backends, with a deterministic extractive answerer that is used when no key is configured or when the LLM call fails.
- **A web app people would actually use**: a React and TypeScript front end with streaming chat, citation chips coloured by confidence that jump to the highlighted source passage, right-to-left Arabic, light and dark themes, a mobile layout, document upload, a retrieval explorer and dashboards for HR insights and evaluation.
- **Ready to run**: FastAPI service, nginx-served front end, Docker Compose with persistent volumes, 155 tests and a CI workflow that type-checks and builds the web app.

## Results

Measured on 70 hand-labelled questions (60 answerable, 10 deliberately unanswerable) over the seven sample policy documents. The full report is in [`evaluation/results/report.md`](evaluation/results/report.md).

**Retrieval** (selected configuration: `all-MiniLM-L6-v2`, 256-word chunks with 64-word overlap, hybrid search)

| Recall@1 | Recall@3 | Recall@5 | MRR@10 |
|---:|---:|---:|---:|
| 95.0% | 98.3% | 98.3% | 0.969 |

**End to end** (extractive answerer, no API key)

| Answer rate | Correct refusals | Fact recall | Citation accuracy | p50 latency |
|---:|---:|---:|---:|---:|
| 81.7% | 100% | 88.8% | 100% | 120 ms |

What the experiments showed:

- **Hybrid search beats dense-only search.** Adding BM25 through rank fusion improved MRR@10 in every chunking configuration tested with MiniLM. It helps most on questions that hinge on exact terms such as `£150`, `TOIL` or `DeskFlow`.
- **The smaller model won.** `all-MiniLM-L6-v2` scored the best MRR (0.969), and is faster to run than `bge-small-en-v1.5`.
- **Re-ranking makes retrieval robust, but the tuned setup doesn't need it.** The `ms-marco-MiniLM-L-6-v2` cross-encoder improved MRR@10 in 40 of 48 configurations (mean 0.902 to 0.933, worst case 0.837 to 0.897), with most of the gain on dense-only search. On the best configuration it lowered MRR from 0.969 to 0.897 and added about 100 ms per query, so it is off by default and can be enabled with `RERANKER_MODEL`. The larger `bge-reranker-base` did worse than the small one on this corpus.
- **Follow-ups need context.** Asked on their own, questions like "And elsewhere in the UK?" were answered 2 times out of 10. With the previous question carried into the search they were all answered, with Recall@5 rising from 80% to 100%.
- **Translate the question, keep the English pipeline.** Arabic questions searched as written against the English index found the right passage in the top five only 36% of the time and none were answered. Translated to English first, Recall@5 was 100% and 89% were answered, close to the 93% for the same questions in English, with 97% of figures (amounts, days, times) surviving translation of the answer back to Arabic. Trying the top three translations and keeping the best-supported one gave no gain and was slower, so it is off. One of eight unanswerable Arabic questions was answered wrongly after a mistranslation ("sabbatical" became "full-time leave").
- **Sentence-level evidence is a better refusal signal than chunk similarity.** It separated answerable from unanswerable questions with ROC AUC 0.937, against 0.883 for top-chunk similarity, because one relevant sentence gets diluted inside a long chunk.
- **The trade-off is deliberate.** The threshold refuses every unanswerable question at the cost of declining about one in five answerable ones that are phrased far from the policy wording. For policy guidance, "check with HR" is a better failure than a confident wrong answer.

Caveats: the question sets are small and the threshold was tuned on it, so expect lower figures on unseen documents. Groundedness of the extractive answerer is 100% by construction, since it only quotes source sentences; the same metrics apply unchanged to an LLM backend once a key is configured.

## Quick start

**Docker (recommended)**

```bash
git clone https://github.com/Raed-7/policypilot.git
cd policypilot
cp .env.example .env          # optional: add GROQ_API_KEY or GEMINI_API_KEY
docker compose up --build
```

- Web app: http://localhost:8080
- API docs: http://localhost:8000/docs

On first start the API indexes the sample policies in `data/sample_policies`. Uploaded documents and the index are stored in the `chroma-data` volume and survive restarts. To use a local model instead of a hosted one, set `LLM_PROVIDER=ollama` and run `docker compose --profile ollama up`, then `docker compose exec ollama ollama pull llama3.2`.

**Local development**

```bash
python -m venv .venv && source .venv/bin/activate
make install                  # CPU PyTorch, Python and web dependencies (needs Node 20+)
make api                      # FastAPI on :8000
make web                      # web app with hot reload on :5173 (second terminal)
make test                     # full test suite
make eval                     # rerun the evaluation and rewrite the report
```

## Using the API

```bash
curl -s localhost:8000/ask -H "Content-Type: application/json" \
  -d '{"question": "What is the mileage rate for using my own car?"}'
```

```json
{
  "answer": "... If you use your own car for business travel, you can claim 45p per mile for the first 10,000 business miles in a tax year and 25p per mile after that. [1]",
  "answerable": true,
  "language": "en",
  "confidence": 0.5956,
  "citations": [
    {"index": 1, "source": "expenses-and-travel-policy.pdf", "title": "Expenses and Business Travel Policy",
     "page": 2, "location": "p. 2", "score": 0.345, "support": 0.5956, "confidence": "medium", "cited": true, "text": "..."}
  ],
  "provider": "extractive",
  "latency_ms": {"retrieval": 95.5, "generation": 0.1, "total": 95.6},
  "interaction_id": "04cd077f3e5e4b6dbcb24dd770d17770"
}
```

Ask in Arabic the same way: `{"question": "ما هو الحد الأقصى لسعر الفندق في لندن؟"}` returns `"language": "ar"`, the Arabic answer in `answer` and the English one in `answer_original`. To stream, call `/ask/stream`, which returns newline-delimited JSON:

```
{"type": "sources", "language": "en", "search_query": "...", "passes_gate": true, "sources": [...]}
{"type": "delta", "text": "If you use your own car for business travel, "}
...
{"type": "answer", "answer": "...", "citations": [...], "interaction_id": "..."}
```

| Endpoint | Description |
|---|---|
| `POST /ask` | Answer a question in English or Arabic. Optional `history` (earlier questions), `top_k`, `mode` (`dense` or `hybrid`) and `threshold`. |
| `POST /ask/stream` | The same, streamed as newline-delimited JSON events. |
| `POST /feedback` | Rate an answer: `interaction_id`, `helpful` and an optional `comment`. |
| `GET /insights?days=30` | Question volume, answer rate, topics, unhelpful answers and unanswered questions. |
| `POST /search` | Return ranked passages without generating an answer. |
| `POST /documents` | Upload PDF, Word, HTML, Markdown or text files (multipart field `files`). |
| `GET /documents` | List indexed documents with page and chunk counts. |
| `DELETE /documents/{doc_id}` | Remove a document and its chunks. |
| `GET /health` | Status, active LLM provider, embedding model and index size. |
| `GET /evaluation` | Latest evaluation results, used by the dashboard. |

## Screenshots

| Asking in Arabic | Refusing an uncovered question |
|---|---|
| ![Arabic answer](docs/images/arabic.png) | ![Refusal](docs/images/refusal.png) |

| HR insights | Evaluation dashboard |
|---|---|
| ![HR insights](docs/images/insights.png) | ![Evaluation](docs/images/evaluation.png) |

| Dark mode | Retrieval explorer | Mobile |
|---|---|---|
| ![Dark mode](docs/images/dark.png) | ![Retrieval explorer](docs/images/retrieval.png) | ![Mobile](docs/images/mobile.png) |

## How it works

```mermaid
flowchart LR
    D[Documents] --> L[Load + clean] --> C[Chunk] --> E[Embed] --> V[(ChromaDB)]
    C --> B[(BM25)]
    Q[Question + history,<br/>translated if Arabic] --> S[Dense + BM25 search] --> F[Rank fusion] --> G{Evidence gate}
    V --> S
    B --> S
    G -- weak --> R[Refuse]
    G -- strong --> P[Prompt with numbered excerpts] --> A[LLM or extractive answer] --> CT[Validated citations<br/>+ confidence] --> O[Streamed answer,<br/>translated back if Arabic]
```

1. **Ingestion.** PDFs are read page by page; section headings are recovered from the layout and running headers and footers are removed. Word documents and web pages keep their heading structure, page navigation and scripts are dropped, and tables become sentences that can be quoted. Markdown keeps its heading hierarchy (for example `Equipment and allowances > Home office allowance`). Files are identified by content hash, so re-uploading the same file is skipped and an edited file replaces the old version.
2. **Chunking.** Whole sentences are packed into windows of a configurable word count, with trailing sentences repeated as overlap. Each chunk records its page and heading.
3. **Retrieval.** An Arabic question is translated to English, and a follow-up question is rewritten into a standalone query using the conversation. The query is matched against ChromaDB (cosine similarity) and a BM25 index, the two rankings are fused with reciprocal rank fusion, and a cross-encoder can optionally re-rank the top 20.
4. **Evidence gate.** Each sentence in the retrieved chunks is scored against the question. If the best score is below the calibrated threshold, the system refuses.
5. **Generation.** The excerpts are numbered and sent to the LLM with instructions to use only those excerpts, cite every claim and use a fixed refusal sentence otherwise. Without a key, the extractive answerer selects the most relevant sentences instead.
6. **Citations.** `[n]` markers are parsed, checked against the excerpts actually supplied and returned with document, page, heading and a confidence score: how closely the best sentence in that passage matches the question.
7. **Language and streaming.** Answers stream to the client as they are produced. For Arabic questions the answer is translated back one cited sentence at a time, so each citation stays on its sentence.
8. **Insights.** Each question, its outcome and any feedback go to a SQLite log, which drives the HR insights view.

More detail, including design decisions, is in [`docs/architecture.md`](docs/architecture.md).

## Evaluation

The evaluation set is in [`evaluation/dataset.jsonl`](evaluation/dataset.jsonl). Each answerable question records its source document, page (for PDFs), a verbatim evidence span and the key facts a correct answer must contain:

```json
{"id": "q026", "question": "What is the mileage rate for using my own car?", "answerable": true,
 "source": "expenses-and-travel-policy.pdf", "page": 2,
 "evidence": "45p per mile for the first 10,000 business miles", "expected_facts": ["45p", "25p"]}
```

Because relevance is defined by the evidence span rather than by chunk ids, the same labels work for every chunking configuration.

| Metric | Definition |
|---|---|
| Recall@k | Share of answerable questions whose evidence span is in the top *k* retrieved chunks |
| MRR@10 | Mean reciprocal rank of the first chunk containing the evidence |
| Answer rate / correct refusals | Share of answerable questions answered, and of unanswerable questions refused |
| Fact recall | Share of labelled key facts present in the answer |
| Citation accuracy | Answers citing the labelled document and page |
| Sentence support | Answer sentences whose closest source sentence has cosine similarity of at least 0.75 |
| Token precision | Answer content words that appear in the retrieved excerpts |

A separate set of 10 two-turn conversations ([`evaluation/followups.jsonl`](evaluation/followups.jsonl)) measures follow-up handling by asking each second question with and without the first. [`evaluation/arabic.jsonl`](evaluation/arabic.jsonl) holds 36 Arabic questions (28 answerable, 8 not), each linked to the English question it translates so the same evidence labels apply.

`python -m evaluation.run` runs the full grid (the cross-encoder runs make it take about an hour on a laptop CPU; `--quick` skips the second embedding model and the large re-ranker), writes `evaluation/results/latest.json` and regenerates the report. If an LLM key is configured, the end-to-end evaluation runs for both the extractive answerer and the LLM.

## Configuration

All settings are environment variables (see [`.env.example`](.env.example)).

| Variable | Default | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `auto` | `auto`, `groq`, `gemini`, `ollama` or `extractive`. `auto` uses Groq or Gemini when a key is set. |
| `GROQ_API_KEY` / `GEMINI_API_KEY` | empty | Free-tier keys work. |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Any sentence-transformers model. |
| `CHUNK_STRATEGY` | `fixed` | `fixed` (per page) or `section` (never crosses a heading). |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `256` / `64` | In words. |
| `RETRIEVAL_MODE` | `hybrid` | `hybrid` or `dense`. |
| `RERANKER_MODEL` | empty | A cross-encoder such as `cross-encoder/ms-marco-MiniLM-L-6-v2` to re-rank results. Off by default. |
| `RERANK_DEPTH` | `20` | Candidates passed to the re-ranker. |
| `TOP_K` | `5` | Passages passed to the answerer. |
| `SCORE_THRESHOLD` | `0.2` | Minimum chunk similarity to keep a passage. |
| `EVIDENCE_THRESHOLD` | `0.54` | Minimum sentence similarity required to answer. |
| `TRANSLATION` | `true` | Translate Arabic questions and answers. The models load on the first Arabic question. |
| `TRANSLATION_CANDIDATES` | `1` | Translations of an Arabic question to try, keeping the best-supported one. |
| `LOG_QUESTIONS` | `true` | Log questions and feedback for the insights view. |
| `ANALYTICS_DB` | `data/analytics/policypilot.sqlite3` | SQLite file for the question log. |
| `SEED_SAMPLE_DOCS` | `true` | Index the sample policies when the store is empty. |

## Tests

```
$ make test
155 passed in 14.32s
```

- **Unit tests** cover text cleaning, PDF, Word, HTML, Markdown and text loading, chunking edge cases, BM25, rank fusion, re-ranking, retrieval, follow-up detection and rewriting, language detection, citation-preserving translation, the question log and insights, citation parsing, refusal detection, the extractive answerer, each LLM provider's request, response and streaming handling (with HTTP mocked) and the evaluation metrics.
- **Integration tests** cover the pipeline (re-ingestion, document replacement, LLM failure fallback, streaming and mid-stream failures, Arabic questions, uncited answers) and every API endpoint, using a deterministic hashing embedder so they run in seconds.
- **Model tests** (`-m slow`) run the real embedding and translation models against the sample documents to check answers, citations and refusals in both languages. Skip them with `make test-fast`.

CI runs the test suite, type-checks and builds the web app, then builds and starts the Docker Compose stack and checks the API both directly and through the web server.

## Project structure

```
policypilot/
├── policypilot/
│   ├── ingestion/        # loaders (PDF, Word, HTML, Markdown, text) and cleaning
│   ├── llm/              # Groq, Gemini and Ollama providers
│   ├── api/              # FastAPI app and schemas
│   ├── chunking.py
│   ├── embeddings.py
│   ├── vectorstore.py
│   ├── lexical.py        # BM25
│   ├── retrieval.py      # hybrid search, rank fusion, re-ranking
│   ├── conversation.py   # follow-up questions
│   ├── language.py       # Arabic detection and translation
│   ├── analytics.py      # SQLite question log, feedback and insights
│   ├── generation.py     # LLM and extractive answering, citations
│   ├── prompts.py
│   └── pipeline.py
├── web/                  # React + TypeScript front end (Vite, Tailwind CSS, Recharts)
├── evaluation/           # dataset, metrics, runner, results
├── data/sample_policies/ # fictional company policies
├── scripts/              # sample PDF and Word builders
├── tests/
├── docker/
└── docs/
```

## Sample data

The sample documents describe Halden Analytics Ltd, a fictional UK company. They cover an employee handbook, expenses and travel, remote working, information security, a code of conduct, parental and family leave, and health and safety, across PDF, Word, Markdown and text. The PDFs are generated from `scripts/pdf_sources` with `make pdfs` and the Word document with `scripts/build_sample_docx.py`.

## Limitations

- Scanned PDFs need OCR first; files without extractable text are rejected with a clear error.
- The BM25 index is rebuilt in memory after each change, which suits collections of up to tens of thousands of chunks.
- There is no authentication or per-user document access control; deploy behind your own gateway. The question log stores what staff ask, so tell them, or set `LOG_QUESTIONS=false`.
- Arabic support goes through machine translation, which adds about 0.8 s per answer on a CPU and can mistranslate policy terms. The English original is always shown alongside.
- The evaluation set is small and written by the author; it is a regression benchmark, not a general accuracy claim.

## Licence

MIT
