import clsx from "clsx";
import { motion } from "motion/react";
import { ArrowUp, CalendarDays, Globe2, Hotel, Laptop, Languages, Plane, Receipt, RotateCcw, Sparkles, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import { AnswerCard, type Turn } from "../components/Answer";
import type { Settings } from "../App";

const SUGGESTIONS = [
  { icon: CalendarDays, topic: "Leave", q: "How many days of annual leave do I get?" },
  { icon: Hotel, topic: "Travel", q: "What's the maximum hotel rate in London?" },
  { icon: Plane, topic: "Remote work", q: "Can I work from abroad for a few weeks?" },
  { icon: Receipt, topic: "Expenses", q: "Who needs to approve a £1,200 expense claim?" },
  { icon: Laptop, topic: "Security", q: "My laptop was stolen, how quickly must I report it?" },
  { icon: Languages, topic: "بالعربية", q: "كم يوم إجازة سنوية يحصل عليها الموظف بدوام كامل؟" },
];

export function AskView({ settings }: { settings: Settings }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (turns.length) bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns.length, turns[turns.length - 1]?.status]);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [input]);

  const update = (id: string, patch: Partial<Turn> | ((t: Turn) => Partial<Turn>)) =>
    setTurns((all) => all.map((t) => (t.id === id ? { ...t, ...(typeof patch === "function" ? patch(t) : patch) } : t)));

  async function ask(question: string) {
    question = question.trim();
    if (!question || busy) return;
    const history = turns.filter((t) => t.status === "done").map((t) => t.question);
    const id = crypto.randomUUID();
    setTurns((all) => [...all, { id, question, status: "searching", sources: [], text: "", followUp: history.length > 0 }]);
    setInput("");
    setBusy(true);
    abort.current = new AbortController();
    try {
      for await (const event of api.askStream(question, history, settings.mode, settings.topK, abort.current.signal)) {
        if (event.type === "sources")
          update(id, { status: "writing", language: event.language, searchQuery: event.search_query, passesGate: event.passes_gate, sources: event.sources });
        else if (event.type === "delta") update(id, (t) => ({ text: t.text + event.text }));
        else update(id, { status: "done", answer: event, text: event.answer, sources: event.sources });
      }
      update(id, (t) => (t.status === "done" ? {} : { status: t.text ? "done" : "error", error: "Stopped." }));
    } catch (e) {
      update(id, { status: "error", error: e instanceof ApiError ? e.message : "Something went wrong." });
    } finally {
      setBusy(false);
      abort.current = null;
      box.current?.focus();
    }
  }

  const empty = turns.length === 0;

  return (
    <div className="relative flex min-h-full flex-col">
      <div className={clsx("mx-auto w-full max-w-3xl flex-1 px-4 sm:px-6", empty ? "flex flex-col justify-center pt-10 pb-6" : "pt-6 pb-40 sm:pt-10")}>
        {empty ? (
          <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }} className="text-center">
            <span className="chip mx-auto border-brand-200 bg-white/70 text-brand-700 backdrop-blur dark:border-brand-400/20 dark:bg-brand-500/10 dark:text-brand-300">
              <Sparkles className="size-3" /> Cited answers · English & العربية
            </span>
            <h1 className="mt-5 text-4xl font-semibold tracking-tight text-balance text-slate-900 sm:text-5xl dark:text-white">
              Ask anything about{" "}
              <span className="bg-gradient-to-r from-brand-600 via-violet-600 to-fuchsia-500 bg-clip-text text-transparent dark:from-brand-400 dark:via-violet-400 dark:to-fuchsia-400">
                company policy
              </span>
            </h1>
            <p className="mx-auto mt-4 max-w-xl text-base text-pretty text-slate-500 dark:text-slate-400">
              Every answer quotes the policy and names the document and page, with a confidence score on each citation. If the policies don't cover it, PolicyPilot says so.
            </p>
            <div className="mt-10 grid gap-3 text-left sm:grid-cols-2 lg:grid-cols-3">
              {SUGGESTIONS.map(({ icon: Icon, topic, q }, i) => (
                <motion.button
                  key={q}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.15 + i * 0.05 }}
                  onClick={() => ask(q)}
                  className="card group p-4 text-left transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-lg hover:shadow-brand-500/10 dark:hover:border-brand-400/30"
                >
                  <div className="flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400">
                    <span className="grid size-6 place-items-center rounded-md bg-brand-50 text-brand-600 transition group-hover:bg-brand-600 group-hover:text-white dark:bg-brand-500/15 dark:text-brand-300">
                      <Icon className="size-3.5" />
                    </span>
                    {topic}
                  </div>
                  <div dir="auto" className="mt-2.5 text-sm font-medium text-slate-800 dark:text-slate-100">
                    {q}
                  </div>
                </motion.button>
              ))}
            </div>
          </motion.div>
        ) : (
          <div className="space-y-8">
            {turns.map((t) => (
              <motion.div key={t.id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
                <AnswerCard turn={t} />
              </motion.div>
            ))}
            <div ref={bottom} />
          </div>
        )}
      </div>

      <div className={clsx("z-10 w-full", empty ? "pb-10" : "sticky bottom-0 bg-gradient-to-t from-slate-50 via-slate-50/95 to-transparent pt-10 pb-5 dark:from-[#0b0d14] dark:via-[#0b0d14]/95")}>
        <form
          className="mx-auto max-w-3xl px-4 sm:px-6"
          onSubmit={(e) => {
            e.preventDefault();
            ask(input);
          }}
        >
          <div className="card flex items-end gap-2 p-2 pl-4 transition focus-within:border-brand-300 focus-within:ring-4 focus-within:ring-brand-500/10 dark:focus-within:border-brand-400/40">
            <Globe2 className="mb-2.5 size-5 shrink-0 text-slate-300 dark:text-slate-600" />
            <textarea
              ref={box}
              rows={1}
              dir="auto"
              value={input}
              autoFocus
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  ask(input);
                }
              }}
              placeholder={empty ? "Ask in English or Arabic…" : "Ask a follow-up, e.g. “and for part-time staff?”"}
              className="max-h-44 min-h-10 flex-1 resize-none bg-transparent py-2 text-[15px] outline-none placeholder:text-slate-400 dark:placeholder:text-slate-500"
            />
            {!empty && !busy && (
              <button type="button" title="New conversation" onClick={() => setTurns([])} className="btn-ghost mb-0.5 !p-2">
                <RotateCcw className="size-4" />
              </button>
            )}
            {busy ? (
              <button type="button" aria-label="Stop" onClick={() => abort.current?.abort()} className="grid size-10 place-items-center rounded-xl bg-slate-900 text-white dark:bg-white dark:text-slate-900">
                <Square className="size-3.5 fill-current" />
              </button>
            ) : (
              <button
                aria-label="Ask"
                disabled={!input.trim()}
                className="grid size-10 place-items-center rounded-xl bg-gradient-to-br from-brand-600 to-violet-600 text-white shadow-md shadow-brand-600/30 transition hover:brightness-110 disabled:from-slate-200 disabled:to-slate-200 disabled:text-slate-400 disabled:shadow-none dark:disabled:from-white/10 dark:disabled:to-white/10 dark:disabled:text-slate-500"
              >
                <ArrowUp className="size-5" />
              </button>
            )}
          </div>
          <p className="mt-2 text-center text-xs text-slate-400 dark:text-slate-500">
            Answers come only from your policy documents. Check the cited passage before acting on it.
          </p>
        </form>
      </div>
    </div>
  );
}
