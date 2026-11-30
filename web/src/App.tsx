import clsx from "clsx";
import { BarChart3, BookOpen, FlaskConical, Menu, MessageSquareText, Moon, Search, Sun, X } from "lucide-react";
import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { Segmented } from "./components/ui";
import { shortModel } from "./lib/format";
import type { DocumentInfo, Health } from "./types";
import { AskView } from "./views/AskView";
import { ExploreView } from "./views/ExploreView";
import { LibraryView } from "./views/LibraryView";

const InsightsView = lazy(() => import("./views/InsightsView").then((m) => ({ default: m.InsightsView })));
const EvaluationView = lazy(() => import("./views/EvaluationView").then((m) => ({ default: m.EvaluationView })));

export interface Settings {
  mode: "hybrid" | "dense";
  topK: number;
}

type View = "ask" | "explore" | "library" | "insights" | "evaluation";

const NAV: { id: View; label: string; icon: typeof Search; hint: string }[] = [
  { id: "ask", label: "Ask", icon: MessageSquareText, hint: "Cited answers" },
  { id: "explore", label: "Explore", icon: Search, hint: "Raw retrieval" },
  { id: "library", label: "Library", icon: BookOpen, hint: "Policy documents" },
  { id: "insights", label: "HR insights", icon: BarChart3, hint: "Usage and gaps" },
  { id: "evaluation", label: "Evaluation", icon: FlaskConical, hint: "Measured quality" },
];

function Logo({ compact }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <img src="/favicon.svg" alt="" className="size-8 drop-shadow-[0_4px_12px_rgba(99,102,241,.45)]" />
      <div className="leading-tight">
        <div className="font-semibold tracking-tight text-slate-900 dark:text-white">PolicyPilot</div>
        {!compact && <div className="text-[11px] text-slate-500 dark:text-slate-400">Policy answers you can check</div>}
      </div>
    </div>
  );
}

function useTheme() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    try {
      localStorage.setItem("pp-theme", dark ? "dark" : "light");
    } catch {
      /* storage unavailable */
    }
  }, [dark]);
  return [dark, setDark] as const;
}

const initialView = (): View => {
  const hash = location.hash.slice(1) as View;
  return NAV.some((n) => n.id === hash) ? hash : "ask";
};

export default function App() {
  const [view, setView] = useState<View>(initialView);
  const [menu, setMenu] = useState(false);
  const [dark, setDark] = useTheme();
  const [settings, setSettings] = useState<Settings>({ mode: "hybrid", topK: 5 });
  const [health, setHealth] = useState<Health | null>(null);
  const [offline, setOffline] = useState(false);
  const [documents, setDocuments] = useState<DocumentInfo[] | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [h, d] = await Promise.all([api.health(), api.documents()]);
      setHealth(h);
      setDocuments(d);
      setOffline(false);
    } catch {
      setOffline(true);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    const onHash = () => setView(initialView());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    history.replaceState(null, "", `#${view}`);
    setMenu(false);
  }, [view]);

  const sidebar = (
    <div className="flex h-full flex-col gap-6 p-4">
      <div className="flex items-center justify-between px-1 pt-1">
        <Logo />
        <button className="btn-ghost !p-1.5 lg:hidden" aria-label="Close menu" onClick={() => setMenu(false)}>
          <X className="size-5" />
        </button>
      </div>

      <nav className="space-y-0.5">
        {NAV.map(({ id, label, icon: Icon, hint }) => (
          <button
            key={id}
            onClick={() => setView(id)}
            className={clsx(
              "group flex w-full items-center gap-3 rounded-xl px-3 py-2 text-left text-sm transition",
              view === id
                ? "bg-white font-medium text-slate-900 shadow-sm ring-1 ring-slate-200/80 dark:bg-white/[.07] dark:text-white dark:ring-white/10"
                : "text-slate-600 hover:bg-white/60 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-white/[.04] dark:hover:text-white",
            )}
          >
            <Icon className={clsx("size-4.5", view === id ? "text-brand-600 dark:text-brand-400" : "text-slate-400 group-hover:text-slate-600 dark:group-hover:text-slate-300")} />
            <span className="flex-1">{label}</span>
            <span className="hidden text-[11px] text-slate-400 xl:inline dark:text-slate-500">{hint}</span>
          </button>
        ))}
      </nav>

      <div className="space-y-3 px-1">
        <div className="label">Retrieval</div>
        <Segmented
          value={settings.mode}
          onChange={(mode) => setSettings((s) => ({ ...s, mode }))}
          options={[
            { value: "hybrid", label: "Hybrid" },
            { value: "dense", label: "Semantic" },
          ]}
        />
        <label className="block">
          <div className="flex justify-between text-xs text-slate-500 dark:text-slate-400">
            <span>Passages per answer</span>
            <span className="font-medium text-slate-700 tabular-nums dark:text-slate-200">{settings.topK}</span>
          </div>
          <input
            type="range"
            min={1}
            max={10}
            value={settings.topK}
            onChange={(e) => setSettings((s) => ({ ...s, topK: Number(e.target.value) }))}
            className="mt-2 w-full accent-brand-600"
          />
        </label>
      </div>

      <div className="mt-auto space-y-3">
        <div className="rounded-xl border border-slate-200/80 bg-white/60 p-3 text-xs dark:border-white/[.07] dark:bg-white/[.03]">
          <div className="flex items-center gap-2 font-medium text-slate-700 dark:text-slate-200">
            <span className={clsx("size-2 rounded-full", offline ? "bg-rose-500" : health ? "bg-emerald-500 shadow-[0_0_0_3px_rgba(16,185,129,.2)]" : "bg-slate-300")} />
            {offline ? "API unreachable" : health ? "Connected" : "Connecting…"}
          </div>
          {health && (
            <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-slate-500 dark:text-slate-400">
              <dt>Library</dt>
              <dd className="truncate text-right text-slate-700 dark:text-slate-300">
                {health.documents} docs · {health.chunks} chunks
              </dd>
              <dt>Embeddings</dt>
              <dd className="truncate text-right text-slate-700 dark:text-slate-300">{shortModel(health.embedding_model)}</dd>
              <dt>Answers</dt>
              <dd className="truncate text-right text-slate-700 dark:text-slate-300">{health.provider === "extractive" ? "extractive" : `${health.provider} · ${shortModel(health.model)}`}</dd>
            </dl>
          )}
        </div>
        <div className="flex items-center justify-between px-1">
          <span className="text-xs text-slate-400 dark:text-slate-500">v{health?.version ?? "–"}</span>
          <button className="btn-ghost !p-1.5" aria-label="Toggle dark mode" onClick={() => setDark(!dark)}>
            {dark ? <Sun className="size-4" /> : <Moon className="size-4" />}
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex h-dvh overflow-hidden">
      <aside className="hidden w-72 shrink-0 border-r border-slate-200/70 bg-slate-100/50 lg:block dark:border-white/[.06] dark:bg-white/[.015]">{sidebar}</aside>

      {menu && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/30 backdrop-blur-sm" onClick={() => setMenu(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 bg-slate-50 shadow-2xl dark:bg-[#0e1119]">{sidebar}</aside>
        </div>
      )}

      <main className="scroll-thin relative flex-1 overflow-y-auto">
        <div className="pointer-events-none absolute inset-x-0 top-0 h-[420px] bg-grid [mask-image:linear-gradient(to_bottom,black,transparent)]" />
        <div className="pointer-events-none absolute top-[-180px] left-1/2 h-[360px] w-[720px] -translate-x-1/2 rounded-full bg-gradient-to-r from-brand-400/20 via-violet-400/20 to-fuchsia-400/10 blur-3xl dark:from-brand-500/15 dark:via-violet-500/10" />

        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200/70 bg-slate-50/80 px-4 py-3 backdrop-blur lg:hidden dark:border-white/[.06] dark:bg-[#0b0d14]/80">
          <button className="btn-ghost !p-1.5" aria-label="Open menu" onClick={() => setMenu(true)}>
            <Menu className="size-5" />
          </button>
          <Logo compact />
          <button className="btn-ghost !p-1.5" aria-label="Toggle dark mode" onClick={() => setDark(!dark)}>
            {dark ? <Sun className="size-4" /> : <Moon className="size-4" />}
          </button>
        </header>

        {offline && (
          <div className="relative mx-4 mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 sm:mx-6 dark:border-rose-400/20 dark:bg-rose-400/10 dark:text-rose-300">
            Can't reach the PolicyPilot API. Start it with <code className="font-mono">make api</code> or <code className="font-mono">docker compose up</code>, then{" "}
            <button className="font-medium underline" onClick={refresh}>
              retry
            </button>
            .
          </div>
        )}

        <div className="relative min-h-[calc(100%-1px)]">
          <div className={view === "ask" ? "contents" : "hidden"}>
            <AskView settings={settings} />
          </div>
          {view === "explore" && <ExploreView settings={settings} />}
          {view === "library" && <LibraryView documents={documents} onChange={refresh} />}
          <Suspense fallback={null}>
            {view === "insights" && <InsightsView />}
            {view === "evaluation" && <EvaluationView />}
          </Suspense>
        </div>
      </main>
    </div>
  );
}
