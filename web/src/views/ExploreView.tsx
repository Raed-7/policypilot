import { Loader2, Search } from "lucide-react";
import { useState } from "react";
import { api, ApiError } from "../api";
import type { Settings } from "../App";
import { SourceCard } from "../components/SourceCard";
import { Empty, PageHeader } from "../components/ui";
import type { Source } from "../types";

export function ExploreView({ settings }: { settings: Settings }) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Source[] | null>(null);
  const [searched, setSearched] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(e: React.FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const r = await api.search(query.trim(), settings.mode);
      setResults(r.results);
      setSearched(r.query);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Search failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6 sm:py-10">
      <PageHeader
        title="Explore retrieval"
        subtitle={`See exactly which passages the ${settings.mode === "hybrid" ? "hybrid (semantic + keyword)" : "semantic"} search returns, before any answer is written.`}
      />
      <form onSubmit={run} className="card mb-6 flex items-center gap-3 p-2 pl-4 focus-within:border-brand-300 focus-within:ring-4 focus-within:ring-brand-500/10">
        <Search className="size-5 text-slate-400" />
        <input
          dir="auto"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="e.g. sick pay during probation"
          className="flex-1 bg-transparent py-2 text-[15px] outline-none placeholder:text-slate-400"
        />
        <button className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-slate-700 dark:bg-white dark:text-slate-900 dark:hover:bg-slate-200">
          {loading && <Loader2 className="size-4 animate-spin" />} Search
        </button>
      </form>
      {error && <p className="mb-4 text-sm text-rose-600">{error}</p>}
      {results === null ? (
        <Empty icon={<Search className="size-5" />} title="Search the policy library">
          Results are ranked passages with their similarity scores. Query terms are highlighted, so you can see why each passage matched.
        </Empty>
      ) : results.length === 0 ? (
        <Empty icon={<Search className="size-5" />} title="No passages found" />
      ) : (
        <div className="space-y-3">
          <div className="text-sm text-slate-500 dark:text-slate-400">
            Top {results.length} passages for “{searched}”
          </div>
          {results.map((s) => (
            <SourceCard key={s.chunk_id} source={{ ...s, confidence: null }} answer="" query={searched} />
          ))}
        </div>
      )}
    </div>
  );
}
