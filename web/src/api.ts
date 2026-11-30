import type { AskResponse, DocumentInfo, Evaluation, Health, Insights, Source, StreamEvent } from "./types";

const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") ?? "/api";

export class ApiError extends Error {}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, init);
  } catch {
    throw new ApiError("Can't reach the PolicyPilot API. Is it running?");
  }
  if (!response.ok) {
    let detail: unknown = response.statusText;
    try {
      detail = (await response.json()).detail;
    } catch {
      /* keep status text */
    }
    if (Array.isArray(detail)) detail = detail.map((d) => (d.source ? `${d.source}: ${d.error}` : d.msg ?? String(d))).join("; ");
    throw new ApiError(String(detail));
  }
  return response.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  health: () => request<Health>("/health"),
  documents: () => request<DocumentInfo[]>("/documents"),
  deleteDocument: (id: string) => request<{ chunks_removed: number }>(`/documents/${id}`, { method: "DELETE" }),
  upload: (files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return request<{ documents: { source: string; status: string; chunks: number }[]; errors: { source: string; error: string }[] }>(
      "/documents",
      { method: "POST", body: form },
    );
  },
  search: (query: string, mode: string) =>
    request<{ query: string; results: Source[] }>("/search", json({ query, top_k: 10, mode, threshold: -1 })),
  feedback: (interaction_id: string, helpful: boolean, comment = "") =>
    request<unknown>("/feedback", json({ interaction_id, helpful, comment })),
  insights: (days: number) => request<Insights>(`/insights?days=${days}`),
  evaluation: () => request<Evaluation>("/evaluation"),

  async *askStream(question: string, history: string[], mode: string, topK: number, signal?: AbortSignal): AsyncGenerator<StreamEvent> {
    let response: Response;
    try {
      response = await fetch(`${BASE}/ask/stream`, { ...json({ question, history, mode, top_k: topK }), signal });
    } catch (e) {
      if ((e as Error).name === "AbortError") return;
      throw new ApiError("Can't reach the PolicyPilot API. Is it running?");
    }
    if (!response.ok || !response.body) throw new ApiError(`Request failed (${response.status})`);
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let newline;
      while ((newline = buffer.indexOf("\n")) >= 0) {
        const line = buffer.slice(0, newline).trim();
        buffer = buffer.slice(newline + 1);
        if (line) yield JSON.parse(line) as StreamEvent;
      }
    }
    if (buffer.trim()) yield JSON.parse(buffer) as StreamEvent;
  },
};

export type { AskResponse };
