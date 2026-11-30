import clsx from "clsx";
import { Crosshair, FlaskConical, Gauge, Quote, ShieldX, Trophy } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, ApiError } from "../api";
import { ChartTooltip, chartColors, Legend, useDarkMode } from "../components/charts";
import { Bar, Empty, PageHeader, Section, Segmented, Skeleton, Stat } from "../components/ui";
import { pct, shortModel } from "../lib/format";
import type { Evaluation, GridRow } from "../types";

const configKey = (r: GridRow | Record<string, string | number>) =>
  [r.embedding_model, r.strategy, r.chunk_size, r.overlap, r.mode, r.reranker ?? "none"].join("|");


function Table({ head, rows }: { head: string[]; rows: { label: string; note?: string; values: (string | number)[]; highlight?: boolean }[] }) {
  return (
    <div className="-mx-2 overflow-x-auto">
      <table className="w-full min-w-[520px] text-sm">
        <thead>
          <tr className="text-xs text-slate-400 dark:text-slate-500">
            {head.map((h, i) => (
              <th key={h} className={clsx("px-2 pb-2 font-medium", i === 0 ? "text-left" : "text-right")}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-white/[.05]">
          {rows.map((r) => (
            <tr key={r.label} className={clsx(r.highlight && "bg-brand-50/60 dark:bg-brand-500/[.07]")}>
              <td className="px-2 py-2.5">
                <div className="font-medium text-slate-800 dark:text-slate-100">{r.label}</div>
                {r.note && <div className="text-xs text-slate-500">{r.note}</div>}
              </td>
              {r.values.map((v, i) => (
                <td key={i} className="px-2 py-2.5 text-right tabular-nums">
                  {v}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function EvaluationView() {
  const [data, setData] = useState<Evaluation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<"all" | "hybrid" | "dense">("all");
  const [gate, setGate] = useState<"sentence" | "chunk">("sentence");
  const dark = useDarkMode();
  const c = chartColors(dark);

  useEffect(() => {
    api
      .evaluation()
      .then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load the evaluation."));
  }, []);

  const grid = useMemo(() => {
    if (!data) return [];
    return [...data.retrieval_grid]
      .filter((r) => mode === "all" || r.mode === mode)
      .sort((a, b) => b["mrr@10"] - a["mrr@10"] || b["recall@1"] - a["recall@1"])
      .slice(0, 12);
  }, [data, mode]);

  if (error)
    return (
      <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
        <Empty icon={<FlaskConical className="size-5" />} title="No evaluation yet">
          {error}
        </Empty>
      </div>
    );

  if (!data)
    return (
      <div className="mx-auto grid max-w-6xl gap-4 px-4 py-10 sm:grid-cols-2 sm:px-6 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-32" />
        ))}
        <Skeleton className="h-80 sm:col-span-2 lg:col-span-4" />
      </div>
    );

  const bestKey = configKey(data.best_config);
  const best = data.retrieval_grid.find((r) => configKey(r) === bestKey);
  const e2e = data.end_to_end[0]?.summary ?? {};
  const cal = data.threshold_calibration[gate];
  const sweep = cal.sweep.filter((s) => s.threshold >= 0.2 && s.threshold <= 0.8);
  const configs = new Set(data.retrieval_grid.map(configKey)).size;

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
      <PageHeader
        title="Evaluation"
        subtitle={`${data.dataset.questions} hand-labelled questions over ${data.dataset.documents} documents (${data.dataset.unanswerable} deliberately unanswerable). Run ${new Date(data.generated_at).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}.`}
      />

      <div className="space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Stat label="Right passage ranked first" value={pct(best?.["recall@1"])} hint={`MRR ${best?.["mrr@10"].toFixed(3)} · Recall@5 ${pct(best?.["recall@5"], 1)}`} icon={<Crosshair className="size-4" />} />
          <Stat
            label="Correct refusals"
            value={pct(e2e.correct_refusal_rate)}
            hint="unanswerable questions declined"
            icon={<ShieldX className="size-4" />}
            accent="bg-amber-50 text-amber-600 dark:bg-amber-400/10 dark:text-amber-300"
          />
          <Stat
            label="Citation accuracy"
            value={pct(e2e.citation_accuracy)}
            hint={`fact recall ${pct(e2e.fact_recall, 1)}`}
            icon={<Quote className="size-4" />}
            accent="bg-emerald-50 text-emerald-600 dark:bg-emerald-400/10 dark:text-emerald-300"
          />
          <Stat
            label="Median latency"
            value={`${Math.round(e2e.latency_ms_p50 ?? 0)} ms`}
            hint={`p95 ${Math.round(e2e.latency_ms_p95 ?? 0)} ms, CPU only`}
            icon={<Gauge className="size-4" />}
            accent="bg-sky-50 text-sky-600 dark:bg-sky-400/10 dark:text-sky-300"
          />
        </div>

        <div className="card relative overflow-hidden p-6">
          <div className="absolute -top-24 -right-24 size-64 rounded-full bg-gradient-to-br from-brand-400/25 to-fuchsia-400/20 blur-3xl" />
          <div className="relative flex flex-wrap items-center gap-6">
            <div className="grid size-12 place-items-center rounded-2xl bg-gradient-to-br from-brand-500 to-violet-500 text-white shadow-lg shadow-brand-500/30">
              <Trophy className="size-5" />
            </div>
            <div className="min-w-0 flex-1">
              <div className="label">Chosen configuration, best of {configs}</div>
              <div className="mt-1 text-lg font-semibold text-slate-900 dark:text-white">
                {shortModel(String(data.best_config.embedding_model))} · {data.best_config.strategy} {data.best_config.chunk_size}/{data.best_config.overlap} · {data.best_config.mode}
                {data.best_config.reranker && data.best_config.reranker !== "none" ? ` · ${shortModel(String(data.best_config.reranker))}` : " · no re-ranker"}
              </div>
            </div>
          </div>
        </div>

        <Section
          title="Retrieval comparison"
          description="Top configurations by mean reciprocal rank. Each row is a full re-index and search over every question."
          actions={
            <Segmented
              value={mode}
              onChange={setMode}
              options={[
                { value: "all", label: "All" },
                { value: "hybrid", label: "Hybrid" },
                { value: "dense", label: "Semantic" },
              ]}
            />
          }
        >
          <div className="-mx-2 overflow-x-auto">
            <table className="w-full min-w-[680px] text-sm">
              <thead>
                <tr className="text-xs text-slate-400 dark:text-slate-500">
                  <th className="px-2 pb-2 text-left font-medium">Embedding</th>
                  <th className="px-2 pb-2 text-left font-medium">Chunking</th>
                  <th className="px-2 pb-2 text-left font-medium">Search</th>
                  <th className="px-2 pb-2 text-left font-medium">Re-ranker</th>
                  <th className="px-2 pb-2 text-right font-medium">R@1</th>
                  <th className="px-2 pb-2 text-right font-medium">R@5</th>
                  <th className="w-40 px-2 pb-2 text-right font-medium">MRR</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/[.05]">
                {grid.map((r) => {
                  const chosen = configKey(r) === bestKey;
                  return (
                    <tr key={configKey(r)} className={clsx(chosen && "bg-brand-50/60 dark:bg-brand-500/[.07]")}>
                      <td className="px-2 py-2.5 font-medium text-slate-800 dark:text-slate-100">
                        {shortModel(r.embedding_model)}
                        {chosen && <span className="chip ml-2 border-brand-200 bg-white text-brand-700 dark:border-brand-400/30 dark:bg-transparent dark:text-brand-300">chosen</span>}
                      </td>
                      <td className="px-2 py-2.5 text-slate-600 dark:text-slate-300">
                        {r.strategy} {r.chunk_size}/{r.overlap}
                      </td>
                      <td className="px-2 py-2.5 text-slate-600 dark:text-slate-300">{r.mode === "dense" ? "semantic" : r.mode}</td>
                      <td className="px-2 py-2.5 text-slate-600 dark:text-slate-300">{r.reranker && r.reranker !== "none" ? shortModel(r.reranker) : "–"}</td>
                      <td className="px-2 py-2.5 text-right tabular-nums">{pct(r["recall@1"])}</td>
                      <td className="px-2 py-2.5 text-right tabular-nums">{pct(r["recall@5"])}</td>
                      <td className="px-2 py-2.5">
                        <div className="flex items-center justify-end gap-2">
                          <div className="w-20">
                            <Bar value={(r["mrr@10"] - 0.6) / 0.4} />
                          </div>
                          <span className="w-12 text-right font-semibold tabular-nums">{r["mrr@10"].toFixed(3)}</span>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Section>

        <Section
          title="Evidence threshold"
          description={`How the refusal gate trades answers for safety. Chosen threshold ${cal.best.threshold.toFixed(2)} (balanced accuracy ${pct(cal.best.balanced_accuracy, 1)}, AUC ${cal.auc.toFixed(3)}).`}
          actions={
            <Segmented
              value={gate}
              onChange={setGate}
              options={[
                { value: "sentence", label: "Sentence gate" },
                { value: "chunk", label: "Chunk gate" },
              ]}
            />
          }
        >
          <Legend
            items={[
              { label: "Answerable questions answered", color: c.primary },
              { label: "Unanswerable questions refused", color: c.secondary },
            ]}
          />
          <div className="mt-3 h-64">
            <ResponsiveContainer>
              <LineChart data={sweep} margin={{ left: -16, right: 8, top: 8 }}>
                <CartesianGrid vertical={false} stroke={c.grid} />
                <XAxis dataKey="threshold" type="number" domain={[0.2, 0.8]} tickCount={7} tick={{ fill: c.axis, fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis domain={[0, 1]} tickFormatter={(v) => pct(v)} tick={{ fill: c.axis, fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip content={(p) => <ChartTooltip {...p} format={(v) => pct(v, 1)} labelFormat={(l) => `Threshold ${Number(l).toFixed(2)}`} />} />
                <ReferenceLine x={cal.best.threshold} stroke={c.axis} strokeDasharray="4 4" label={{ value: "chosen", position: "insideTopRight", fill: c.axis, fontSize: 11 }} />
                <Line dataKey="answer_rate" name="Answered" stroke={c.primary} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} />
                <Line dataKey="refusal_rate" name="Refused" stroke={c.secondary} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Section>

        <div className="grid gap-6 lg:grid-cols-2">
          {data.followups && (
            <Section title="Follow-up questions" description="Two-turn conversations where the second question only makes sense with the first, like “and after 10,000 miles?”.">
              <Table
                head={["", "R@5", "Answered", "Facts"]}
                rows={[
                  { label: "Question alone", values: [pct(data.followups.without_history["recall@5"]), pct(data.followups.without_history.answer_rate), pct(data.followups.without_history.fact_recall)] },
                  { label: "With conversation history", highlight: true, values: [pct(data.followups.with_history["recall@5"]), pct(data.followups.with_history.answer_rate), pct(data.followups.with_history.fact_recall)] },
                ]}
              />
            </Section>
          )}
          {data.arabic && (
            <Section title="Arabic questions" description="Arabic questions about the English policies, compared with the same questions asked in English.">
              <Table
                head={["", "R@5", "Answered", "Refused", "p50"]}
                rows={[
                  { label: "English original", run: data.arabic.english },
                  { label: "Arabic, untranslated", run: data.arabic.arabic_untranslated },
                  { label: "Arabic, translated", run: data.arabic.arabic_single_translation, highlight: true, note: `${pct(data.arabic.arabic_single_translation.figures_preserved, 1)} of figures kept` },
                  { label: `Arabic, best of ${data.arabic.candidates}`, run: data.arabic.arabic_translation_candidates },
                ].map(({ run, ...r }) => ({
                  ...r,
                  values: [pct(run["recall@5"]), pct(run.answer_rate), pct(run.correct_refusal_rate), `${Math.round(run.latency_ms_p50)} ms`],
                }))}
              />
            </Section>
          )}
        </div>
      </div>
    </div>
  );
}
