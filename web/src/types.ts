export type Confidence = "high" | "medium" | "low";

export interface Source {
  index: number;
  chunk_id: string;
  doc_id: string;
  source: string;
  title: string;
  page: number | null;
  heading: string;
  location: string;
  score: number;
  text: string;
  cited: boolean;
  support: number | null;
  confidence: Confidence | null;
}

export interface AskResponse {
  question: string;
  language: "en" | "ar";
  search_query: string;
  answer: string;
  answer_original: string | null;
  answerable: boolean;
  confidence: number;
  citations: Source[];
  sources: Source[];
  provider: string;
  model: string;
  latency_ms: Record<string, number>;
  warnings: string[];
  interaction_id: string | null;
}

export type StreamEvent =
  | { type: "sources"; language: "en" | "ar"; search_query: string; confidence: number; passes_gate: boolean; sources: Source[] }
  | { type: "delta"; text: string }
  | ({ type: "answer" } & AskResponse);

export interface Health {
  status: string;
  version: string;
  provider: string;
  model: string;
  embedding_model: string;
  retrieval_mode: string;
  documents: number;
  chunks: number;
}

export interface DocumentInfo {
  doc_id: string;
  source: string;
  title: string;
  chunks: number;
  pages: number | null;
}

export interface Insights {
  period_days: number;
  totals: {
    questions: number;
    answered: number;
    unanswered: number;
    answer_rate: number | null;
    rated: number;
    helpful_rate: number | null;
    arabic_questions: number;
  };
  topics: { topic: string; questions: number; helpful: number; not_helpful: number }[];
  top_sections: { topic: string; section: string; questions: number }[];
  unanswered: { question: string; search_query: string; count: number; languages: string[]; last_asked: string }[];
  not_helpful: { question: string; answer: string; comment: string; topic: string | null; asked_at: string }[];
  daily: { date: string; questions: number; unanswered: number }[];
}

export interface GridRow {
  embedding_model: string;
  strategy: string;
  chunk_size: number;
  overlap: number;
  mode: string;
  reranker?: string;
  chunks: number;
  "recall@1": number;
  "recall@3": number;
  "recall@5": number;
  "mrr@10": number;
}

export interface CrossLingualRun {
  "recall@1": number;
  "recall@5": number;
  answer_rate: number;
  correct_refusal_rate: number;
  fact_recall: number;
  citation_accuracy: number;
  figures_preserved: number | null;
  latency_ms_p50: number;
}

export interface Evaluation {
  generated_at: string;
  dataset: { questions: number; answerable: number; unanswerable: number; documents: number };
  retrieval_grid: GridRow[];
  best_config: Record<string, string | number>;
  threshold_calibration: Record<
    "chunk" | "sentence",
    { auc: number; best: { threshold: number; balanced_accuracy: number }; sweep: { threshold: number; answer_rate: number; refusal_rate: number }[] }
  >;
  end_to_end: { provider: string; model: string; summary: Record<string, number> }[];
  followups?: Record<"without_history" | "with_history", { "recall@1": number; "recall@5": number; answer_rate: number; fact_recall: number; rows: unknown[] }>;
  arabic?: {
    english: CrossLingualRun & { rows: unknown[] };
    arabic_untranslated: CrossLingualRun;
    arabic_single_translation: CrossLingualRun;
    arabic_translation_candidates: CrossLingualRun;
    candidates: number;
  };
}
