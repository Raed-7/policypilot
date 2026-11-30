import clsx from "clsx";
import { FileText } from "lucide-react";
import { excerpt } from "../lib/format";
import type { Source } from "../types";
import { Bar, CONFIDENCE } from "./ui";

export function SourceCard({ source, answer, query, highlighted }: { source: Source; answer: string; query: string; highlighted?: boolean }) {
  const { spans, before, after } = excerpt(source.text, answer, query);
  const conf = source.confidence ? CONFIDENCE[source.confidence] : null;
  return (
    <div
      id={`src-${source.chunk_id}`}
      className={clsx(
        "rounded-xl border bg-white p-4 transition dark:bg-white/[.02]",
        highlighted ? "border-brand-300 ring-4 ring-brand-500/10 dark:border-brand-400/40" : "border-slate-200 dark:border-white/[.07]",
      )}
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="grid size-6 shrink-0 place-items-center rounded-md bg-brand-50 text-xs font-semibold text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
          {source.index}
        </span>
        <div className="min-w-0 flex-1 basis-[calc(100%-2.5rem)] sm:basis-0">
          <div className="truncate text-sm font-semibold text-slate-900 dark:text-white">
            {source.title}
            {source.location && <span className="font-normal text-slate-500 dark:text-slate-400"> · {source.location}</span>}
          </div>
          <div className="flex items-center gap-1.5 truncate text-xs text-slate-500 dark:text-slate-400">
            <FileText className="size-3.5 shrink-0" />
            {source.source}
            {source.heading && <span className="truncate"> · {source.heading}</span>}
          </div>
        </div>
        {conf && source.support != null && (
          <span className={clsx("chip", conf.chip)} title="Similarity between the question and the best-matching sentence in this passage">
            <span className={clsx("size-1.5 rounded-full", conf.dot)} />
            {conf.label} · {source.support.toFixed(2)}
          </span>
        )}
      </div>
      <p className="mt-3 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
        {before && "… "}
        {spans.map((s, i) =>
          s.quoted ? (
            <mark key={i} className={clsx("ev", s.term && "font-semibold")}>
              {s.text}
            </mark>
          ) : s.term ? (
            <strong key={i} className="font-semibold text-slate-900 dark:text-white">
              {s.text}
            </strong>
          ) : (
            <span key={i}>{s.text}</span>
          ),
        )}
        {after && " …"}
      </p>
      <div className="mt-3 flex items-center gap-3">
        <Bar value={source.score} />
        <span className="shrink-0 text-xs tabular-nums text-slate-400">similarity {source.score.toFixed(2)}</span>
      </div>
    </div>
  );
}
