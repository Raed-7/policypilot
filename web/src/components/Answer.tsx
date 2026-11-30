import clsx from "clsx";
import { AnimatePresence, motion } from "motion/react";
import { AlertTriangle, Check, ChevronDown, Clock, Copy, Cpu, Languages, Loader2, MessageSquareReply, ShieldCheck, ThumbsDown, ThumbsUp } from "lucide-react";
import { Fragment, useState } from "react";
import { api } from "../api";
import type { AskResponse, Source } from "../types";
import { SourceCard } from "./SourceCard";
import { CONFIDENCE } from "./ui";

export interface Turn {
  id: string;
  question: string;
  status: "searching" | "writing" | "done" | "error";
  language?: "en" | "ar";
  searchQuery?: string;
  passesGate?: boolean;
  sources: Source[];
  text: string;
  answer?: AskResponse;
  error?: string;
  followUp?: boolean;
}

const CITATION = /(\[\d+(?:\s*,\s*\d+)*\])/;
const IS_CITATION = /^\[\d+(?:\s*,\s*\d+)*\]$/;

function AnswerText({ text, sources, onCite, streaming }: { text: string; sources: Source[]; onCite: (s: Source) => void; streaming: boolean }) {
  const parts = text.split(CITATION);
  return (
    <>
      {parts.map((part, i) => {
        if (!IS_CITATION.test(part)) return <Fragment key={i}>{part}</Fragment>;
        const numbers = part.match(/\d+/g)!.map(Number);
        return (
          <span key={i} className="whitespace-nowrap">
            {numbers.map((n) => {
              const source = sources.find((s) => s.index === n);
              const conf = source?.confidence ? CONFIDENCE[source.confidence] : CONFIDENCE.low;
              return (
                <button
                  key={n}
                  dir="ltr"
                  onClick={() => source && onCite(source)}
                  className={clsx("group relative mx-0.5 inline-flex translate-y-[-1px] items-center gap-1 rounded-md border px-1.5 py-px align-middle text-[11px] font-semibold transition hover:shadow-sm", conf.chip)}
                >
                  <span className={clsx("size-1.5 rounded-full", conf.dot)} />
                  {n}
                  {source?.support != null && <span className="font-normal tabular-nums opacity-70">{source.support.toFixed(2)}</span>}
                  {source && (
                    <span className="pointer-events-none absolute bottom-full left-1/2 z-20 mb-2 w-64 -translate-x-1/2 rounded-lg bg-slate-900 px-3 py-2 text-left text-xs font-normal whitespace-normal text-slate-100 opacity-0 shadow-xl transition group-hover:opacity-100 dark:bg-slate-800" dir="ltr">
                      <span className="block font-semibold text-white">{source.title}</span>
                      <span className="block text-slate-400">{source.location}</span>
                      <span className="mt-1 block">{conf.label} · support {source.support?.toFixed(2)}</span>
                    </span>
                  )}
                </button>
              );
            })}
          </span>
        );
      })}
      {streaming && <span className="ml-0.5 inline-block h-[1.1em] w-[2px] translate-y-[3px] animate-blink bg-brand-500" />}
    </>
  );
}

function Feedback({ id }: { id: string }) {
  const [vote, setVote] = useState<boolean | null>(null);
  const [comment, setComment] = useState("");
  const [sent, setSent] = useState(false);
  const send = async (helpful: boolean, text = "") => {
    setVote(helpful);
    try {
      await api.feedback(id, helpful, text);
      if (helpful || text) setSent(true);
    } catch {
      /* feedback is best-effort */
    }
  };
  return (
    <div className="flex flex-wrap items-center gap-1">
      {sent ? (
        <span className="inline-flex items-center gap-1.5 text-xs text-emerald-600 dark:text-emerald-400">
          <Check className="size-3.5" /> Thanks for the feedback
        </span>
      ) : (
        <>
          <span className="mr-1 text-xs text-slate-400">Helpful?</span>
          <button aria-label="Helpful" onClick={() => send(true)} className={clsx("btn-ghost !p-1.5", vote === true && "!text-emerald-600")}>
            <ThumbsUp className="size-4" />
          </button>
          <button aria-label="Not helpful" onClick={() => send(false)} className={clsx("btn-ghost !p-1.5", vote === false && "!text-rose-600")}>
            <ThumbsDown className="size-4" />
          </button>
        </>
      )}
      {vote === false && !sent && (
        <form
          className="flex w-full items-center gap-2 pt-2 sm:w-auto sm:pt-0 sm:pl-2"
          onSubmit={(e) => {
            e.preventDefault();
            send(false, comment);
            setSent(true);
          }}
        >
          <input
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder="What was wrong or missing?"
            className="min-w-0 flex-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm outline-none focus:border-brand-400 focus:ring-4 focus:ring-brand-500/10 sm:w-64 dark:border-white/10 dark:bg-white/5"
          />
          <button className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white dark:bg-white dark:text-slate-900">Send</button>
        </form>
      )}
    </div>
  );
}

export function AnswerCard({ turn }: { turn: Turn }) {
  const [showSources, setShowSources] = useState(true);
  const [showOriginal, setShowOriginal] = useState(false);
  const [highlight, setHighlight] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const a = turn.answer;
  const sources = a?.sources ?? turn.sources;
  const cited = a ? a.sources.filter((s) => s.cited) : [];
  const shown = a ? (cited.length ? cited : []) : [];
  const arabic = (a?.language ?? turn.language) === "ar";
  const refused = a ? !a.answerable : turn.passesGate === false;
  const text = a?.answer ?? turn.text;

  const cite = (s: Source) => {
    setShowSources(true);
    setHighlight(s.chunk_id);
    requestAnimationFrame(() => document.getElementById(`src-${s.chunk_id}`)?.scrollIntoView({ behavior: "smooth", block: "center" }));
    setTimeout(() => setHighlight(null), 2200);
  };

  return (
    <div className="space-y-3" data-state={turn.status}>
      <div className="flex justify-end">
        <div dir="auto" className="max-w-[85%] rounded-2xl rounded-br-md bg-gradient-to-br from-brand-600 to-violet-600 px-4 py-2.5 text-[15px] text-white shadow-lg shadow-brand-600/20">
          {turn.question}
        </div>
      </div>

      <div className="card overflow-visible p-5 sm:p-6">
        <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
          {turn.status === "searching" && (
            <span className="chip border-brand-200 bg-brand-50 text-brand-700 dark:border-brand-400/20 dark:bg-brand-500/10 dark:text-brand-300">
              <Loader2 className="size-3 animate-spin" /> Searching the policies…
            </span>
          )}
          {turn.status === "writing" && (
            <span className="chip border-brand-200 bg-brand-50 text-brand-700 dark:border-brand-400/20 dark:bg-brand-500/10 dark:text-brand-300">
              <Loader2 className="size-3 animate-spin" /> Writing answer
            </span>
          )}
          {turn.status === "done" && a && (
            <span
              className={clsx(
                "chip",
                refused
                  ? "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-400/20 dark:bg-amber-400/10 dark:text-amber-300"
                  : "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-400/20 dark:bg-emerald-400/10 dark:text-emerald-300",
              )}
            >
              {refused ? <AlertTriangle className="size-3" /> : <ShieldCheck className="size-3" />}
              {refused ? "Not covered by the policies" : `Grounded in ${cited.length} source${cited.length === 1 ? "" : "s"}`}
            </span>
          )}
          {arabic && turn.searchQuery && (
            <span className="chip border-violet-200 bg-violet-50 text-violet-700 dark:border-violet-400/20 dark:bg-violet-400/10 dark:text-violet-300">
              <Languages className="size-3" /> Asked in Arabic · searched as “{turn.searchQuery}”
            </span>
          )}
          {!arabic && turn.followUp && turn.searchQuery && turn.searchQuery !== turn.question && (
            <span className="chip border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-400/20 dark:bg-sky-400/10 dark:text-sky-300">
              <MessageSquareReply className="size-3" /> Follow-up understood as “{turn.searchQuery}”
            </span>
          )}
        </div>

        {turn.status === "error" ? (
          <p className="text-rose-600 dark:text-rose-400">{turn.error}</p>
        ) : turn.status === "searching" ? (
          <div className="space-y-2.5 py-1">
            <div className="h-3 w-11/12 animate-pulse rounded bg-slate-200/80 dark:bg-white/5" />
            <div className="h-3 w-9/12 animate-pulse rounded bg-slate-200/80 dark:bg-white/5" />
            <div className="h-3 w-10/12 animate-pulse rounded bg-slate-200/80 dark:bg-white/5" />
          </div>
        ) : refused && a ? (
          <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-4 dark:border-amber-400/20 dark:bg-amber-400/5">
            <p dir="auto" className="text-[15px] leading-relaxed text-amber-900 dark:text-amber-200">
              {text}
            </p>
            <p className="mt-2 text-sm text-amber-700/80 dark:text-amber-300/70">
              The closest passage scored {a.confidence.toFixed(2)}, below the evidence threshold, so no answer was written. It has been logged for HR as a policy gap.
            </p>
          </div>
        ) : (
          <div dir={arabic ? "rtl" : "ltr"} className={clsx("text-[15.5px] leading-[1.75] text-slate-800 dark:text-slate-100", arabic && "text-[17px] leading-[1.9]")}>
            <AnswerText text={text} sources={sources} onCite={cite} streaming={turn.status === "writing"} />
          </div>
        )}

        {a?.answer_original && !refused && (
          <div className="mt-3">
            <button onClick={() => setShowOriginal((v) => !v)} className="btn-ghost !px-0 text-xs">
              <Languages className="size-3.5" /> {showOriginal ? "Hide" : "Show"} English original
            </button>
            <AnimatePresence>
              {showOriginal && (
                <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
                  <div className="mt-2 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm leading-relaxed text-slate-600 dark:border-white/10 dark:bg-white/[.03] dark:text-slate-300">
                    <AnswerText text={a.answer_original} sources={sources} onCite={cite} streaming={false} />
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        )}

        {a && (
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4 dark:border-white/[.06]">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
              <span className="inline-flex items-center gap-1.5" title="Best sentence similarity among the retrieved passages">
                <ShieldCheck className="size-3.5" /> evidence {a.confidence.toFixed(2)}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Clock className="size-3.5" /> {Math.round(a.latency_ms.total ?? 0)} ms
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Cpu className="size-3.5" /> {a.provider === "extractive" ? "extractive (offline)" : `${a.provider} · ${a.model}`}
              </span>
            </div>
            <div className="flex items-center gap-1">
              {!refused && (
                <button
                  className="btn-ghost !p-1.5"
                  aria-label="Copy answer"
                  onClick={() => {
                    navigator.clipboard?.writeText(a.answer);
                    setCopied(true);
                    setTimeout(() => setCopied(false), 1500);
                  }}
                >
                  {copied ? <Check className="size-4 text-emerald-600" /> : <Copy className="size-4" />}
                </button>
              )}
              {a.interaction_id && <Feedback id={a.interaction_id} />}
            </div>
          </div>
        )}
      </div>

      {shown.length > 0 && (
        <div className="pl-1">
          <button onClick={() => setShowSources((v) => !v)} className="btn-ghost !px-1 text-sm font-medium">
            <ChevronDown className={clsx("size-4 transition", !showSources && "-rotate-90")} />
            {shown.length} cited passage{shown.length === 1 ? "" : "s"}
          </button>
          <AnimatePresence initial={false}>
            {showSources && (
              <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
                <div className="grid gap-3 pt-2">
                  {shown.map((s) => (
                    <SourceCard key={s.chunk_id} source={s} answer={a!.answer_original ?? a!.answer} query={a!.search_query} highlighted={highlight === s.chunk_id} />
                  ))}
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      )}
    </div>
  );
}
