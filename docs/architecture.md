# Architecture

PolicyPilot is a retrieval-augmented question answering service. Every stage of the pipeline is implemented directly in the `policypilot` package, so each step can be inspected, tested and measured on its own.

```mermaid
flowchart LR
    subgraph Ingestion
        A[PDF / Word / HTML /<br/>Markdown / text] --> B[Loaders<br/>page + heading detection]
        B --> C[Cleaning<br/>unicode, hyphenation,<br/>running headers]
        C --> D[Chunking<br/>sentence-aware windows,<br/>size + overlap]
        D --> E[Embedding<br/>sentence-transformers]
        E --> F[(ChromaDB<br/>cosine index)]
        D --> G[(BM25 index)]
    end

    subgraph Query
        Q00[Question in English or Arabic] --> T1[Translate to English<br/>if Arabic]
        T1 --> Q0[Question + earlier turns] --> Q[Follow-up rewrite]
        Q --> R1[Dense search]
        Q --> R2[BM25 search]
        F --> R1
        G --> R2
        R1 --> RRF[Reciprocal rank fusion<br/>+ similarity filter]
        R2 --> RRF
        RRF -.-> RR[Optional cross-encoder<br/>re-ranking]
        RRF --> V{Evidence gate<br/>best sentence similarity<br/>>= threshold?}
        V -- no --> X[Refusal]
        V -- yes --> P[Prompt with numbered excerpts]
        P --> L[LLM: Groq / Gemini / Ollama]
        P -. no key or error .-> EX[Extractive answerer]
        L --> CI[Citation parsing<br/>and validation]
        EX --> CI
        CI --> T2[Translate answer back<br/>sentence by sentence]
        T2 --> OUT[Streamed answer +<br/>page-level sources with confidence]
        OUT --> LOG[(SQLite question log<br/>+ feedback)]
    end
```

## Components

| Module | Responsibility |
|---|---|
| `ingestion/loaders.py` | Reads PDF (per page, via `pypdf`), Markdown (heading hierarchy) and plain text (heading-like lines). PDF headings are detected from line layout; lines that repeat on most pages, such as running footers, are removed. Documents are identified by a hash of their content, so re-uploading an unchanged file is a no-op and a changed file replaces its previous version. |
| `ingestion/structured.py` | Word (`python-docx`) and HTML loaders. Heading styles and `<h1>`–`<h6>` become the heading path; navigation, scripts and page chrome are skipped; tables are turned into sentences such as "Injury: Minor cut; Action: …" so their rows can be retrieved and quoted. |
| `ingestion/cleaning.py` | Unicode normalisation, ligature and quote repair, de-hyphenation, soft-wrap joining and page-number removal. |
| `chunking.py` | Packs whole sentences into windows of roughly *N* words, carrying trailing sentences forward as overlap. Two strategies: `section` (never crosses a heading) and `fixed` (one window per page or document). Each chunk keeps its page and heading for citations. |
| `embeddings.py` | `SentenceTransformerEmbedder` (normalised vectors, model-specific query prefixes) and a deterministic `HashingEmbedder` used by the test suite. |
| `vectorstore.py` | Thin wrapper over a persistent ChromaDB collection using cosine distance: upsert, query, per-document deletion and listing. |
| `lexical.py` | Okapi BM25 with light stemming, rebuilt from the vector store after each change. |
| `retrieval.py` | Dense search, optionally fused with BM25 using reciprocal rank fusion, then optionally re-ranked by a cross-encoder. The similarity filter is always applied to the dense cosine score, which is comparable across queries; RRF and cross-encoder scores are not. |
| `language.py` | Detects Arabic questions and translates with the OPUS-MT Marian models, offline. Answers are translated one cited sentence at a time so each `[n]` stays attached to the sentence it supports. |
| `analytics.py` | SQLite log of questions, answers and helpful / not helpful feedback, summarised into the HR insights view: answer rate, most-asked policies and sections, unhelpful answers and the questions the documents could not answer. |
| `conversation.py` | Detects follow-up questions ("what about part-time staff?") and turns them into standalone search queries, using the LLM when one is configured and the previous question otherwise. |
| `generation.py` | Prompted LLM generation and an extractive answerer that quotes the best-matching retrieved sentences. Also parses and validates `[n]` citations and detects refusals. |
| `pipeline.py` | Orchestrates ingestion and question answering as a stream of events (sources, text deltas, final answer), applies the evidence gate, scores each cited passage, falls back to the extractive answerer when an LLM call fails, and records per-stage latency. |
| `api/` | FastAPI service: `/ask` and `/ask/stream` (with optional conversation history), `/feedback`, `/insights`, `/search`, `/documents` (upload, list, delete), `/health`, `/evaluation`. |
| `web/` | React and TypeScript client of the API, built with Vite and Tailwind CSS. It reads `/ask/stream` as newline-delimited JSON and renders the answer as it arrives, with citation chips coloured by confidence that scroll to the highlighted passage. It also has feedback buttons, document upload, a retrieval explorer, an HR insights view and an evaluation dashboard. In Docker it is served by nginx, which proxies `/api` to the FastAPI service with response buffering off so streaming reaches the browser. |
| `evaluation/` | Labelled question set, metrics, configuration grid search and threshold calibration. |

## Design decisions

**Answer only from evidence.** The prompt numbers each excerpt and requires a citation on every factual sentence, with an exact refusal sentence when the excerpts do not contain the answer. Citations returned by the model are validated against the excerpts actually supplied, so an out-of-range `[7]` is dropped rather than shown.

**A separate evidence gate.** Relying on the model to refuse is not enough: a weak retrieval still produces plausible-sounding text. Before generation, the pipeline embeds the sentences of the retrieved chunks and refuses if none is similar enough to the question. In the evaluation this sentence-level signal separated answerable from unanswerable questions better than whole-chunk similarity (ROC AUC 0.937 vs 0.883), because a single relevant sentence is diluted inside a long chunk. It also avoids paying for an LLM call that would only produce a refusal.

**Hybrid retrieval.** Policy questions mix paraphrase ("can I get a parking fine back?") with exact terms (`£150`, `TOIL`, `DeskFlow`). Dense embeddings handle the first and BM25 the second; rank fusion combines them without needing to calibrate their scores against each other. Hybrid mode improved MRR@10 over dense-only search in every chunking configuration tested with MiniLM.

**Re-ranking as an option, not a default.** A cross-encoder reads the query and passage together, so it judges relevance more precisely than comparing two separate embeddings, at the cost of about 100 ms per query on a CPU. In the grid it lifted weaker configurations substantially (mean MRR@10 0.902 to 0.933) but lowered the best configuration, whose hybrid ranking was already near the ceiling, so it ships disabled and can be switched on with `RERANKER_MODEL` for larger or messier collections.

**Follow-ups without a chat model.** Follow-up detection is a cheap heuristic (short questions that open with "and", "what about" and similar, or lean on words like "it" and "that"). When an LLM is configured it rewrites the question into a standalone one; otherwise the previous question is prepended to the search query, which is enough for retrieval and the evidence gate to find the right passage.

**Streaming over plain JSON lines.** `/ask/stream` returns newline-delimited JSON: a `sources` event as soon as retrieval and the evidence gate finish, `delta` events with the answer text, then an `answer` event with exactly the body `/ask` returns. The client can show the passages and start rendering before generation ends, and needs no SSE library. LLM providers stream tokens; the extractive answerer and the Arabic translator stream one sentence at a time.

**A confidence score per citation.** Each cited passage carries its support score: the similarity between the question and the best-matching sentence in that passage, the same signal the evidence gate uses. It is labelled high (at least 0.10 above the gate threshold), medium (above the threshold) or low, so a reader can see at a glance which parts of an answer rest on strong evidence.

**Arabic by translation, not a multilingual index.** Arabic questions are translated to English, answered by the unchanged English pipeline, and the answer is translated back one cited sentence at a time. This keeps the English index, evidence gate and citations exactly as evaluated, and the English original stays available to check the translation. Searching the English index with the Arabic text directly found the right passage in the top five only about a third of the time. Translating the top three beam-search candidates and keeping the one with the strongest evidence was also tested; it was slower and no more accurate, so a single translation is the default.

**Questions as product feedback.** Every question is logged with its outcome, so the people who own the policies can see what staff actually ask. Refused questions are grouped by their English search query, so the same gap asked in English and Arabic is counted once. Logging can be turned off with `LOG_QUESTIONS=false`.

**Works without an API key.** The provider interface has three hosted or local LLM backends and an extractive fallback, selected by configuration. The fallback keeps the demo, the tests and the evaluation fully reproducible offline, and is also used automatically if the configured LLM errors or times out.

**Configuration chosen by measurement.** Embedding model, chunking strategy, chunk size, overlap, retrieval mode and re-ranker were picked from a 96-configuration grid evaluated on the labelled question set (see `evaluation/results/report.md`), not by convention.

## Data flow for a question

1. If the question is in Arabic, it (and any earlier questions in the conversation) is translated to English. If it is a follow-up, it is rewritten into a standalone query using the earlier questions in the conversation.
2. The query is embedded and the top 20 candidates are fetched from ChromaDB; BM25 returns its own top 20.
3. Candidates are fused with RRF, dense scores are computed for BM25-only hits and chunks below the similarity floor are dropped. If a re-ranker is configured, the top 20 are re-scored by the cross-encoder. The top *k* are kept.
4. The evidence gate scores every sentence of the kept chunks against the question.
5. If the gate passes, the excerpts are formatted with their document, page and heading and sent to the LLM (or the extractive answerer). For Arabic questions the LLM is asked to answer in Arabic; the extractive answer is translated sentence by sentence.
6. Citations are parsed and mapped back to chunks; the response includes the answer, cited sources with support scores, all retrieved passages, the evidence score and stage latencies.
7. The question and outcome are written to the SQLite log, and the response carries an `interaction_id` for feedback.

## Storage

ChromaDB persists to `CHROMA_DIR` and the question log to `ANALYTICS_DB`, each on its own named Docker volume in Compose. Chunk metadata stores the document id, file name, title, page, heading and position, which is enough to rebuild the BM25 index and document list on start-up without a separate database.
