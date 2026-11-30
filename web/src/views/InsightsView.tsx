import { CheckCircle2, Download, Languages, MessageCircleQuestion, ThumbsDown, ThumbsUp } from "lucide-react";
import { useEffect, useState } from "react";
import { Bar as RBar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, ApiError } from "../api";
import { ChartTooltip, chartColors, Legend, useDarkMode } from "../components/charts";
import { Bar, Empty, PageHeader, Section, Segmented, Skeleton, Stat } from "../components/ui";
import { pct, timeAgo } from "../lib/format";
import type { Insights } from "../types";

function downloadCsv(rows: Insights["unanswered"]) {
  const quote = (v: string | number) => `"${String(v).replace(/"/g, '""')}"`;
  const lines = [["question", "searched_as", "times_asked", "languages", "last_asked"], ...rows.map((r) => [r.question, r.search_query, r.count, r.languages.join(" "), r.last_asked])];
  const blob = new Blob(["﻿" + lines.map((l) => l.map(quote).join(",")).join("\n")], { type: "text/csv;charset=utf-8" });
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: "policy-gaps.csv" });
  a.click();
  URL.revokeObjectURL(a.href);
}

const shortDate = (d: string | number) => new Date(`${d}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" });

export function InsightsView() {
  const [days, setDays] = useState(30);
  const [data, setData] = useState<Insights | null>(null);
  const [error, setError] = useState<string | null>(null);
  const dark = useDarkMode();
  const c = chartColors(dark);

  useEffect(() => {
    setData(null);
    api
      .insights(days)
      .then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load insights."));
  }, [days]);

  const daily = data?.daily.map((d) => ({ ...d, answered: d.questions - d.unanswered })) ?? [];
  const maxTopic = Math.max(1, ...(data?.topics.map((t) => t.questions) ?? []));

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
      <PageHeader title="HR insights" subtitle="What staff ask, how the answers land, and which questions the policies don't answer yet.">
        <Segmented
          value={days}
          onChange={setDays}
          options={[
            { value: 7, label: "7 days" },
            { value: 30, label: "30 days" },
            { value: 90, label: "90 days" },
          ]}
        />
      </PageHeader>

      {error ? (
        <Empty icon={<MessageCircleQuestion className="size-5" />} title="Insights unavailable">
          {error}
        </Empty>
      ) : !data ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-32" />
          ))}
          <Skeleton className="h-72 sm:col-span-2 lg:col-span-4" />
        </div>
      ) : data.totals.questions === 0 ? (
        <Empty icon={<MessageCircleQuestion className="size-5" />} title="No questions yet">
          Ask a few questions and they will show up here.
        </Empty>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Questions asked" value={data.totals.questions} hint={`in the last ${days} days`} icon={<MessageCircleQuestion className="size-4" />} />
            <Stat
              label="Answered from policy"
              value={pct(data.totals.answer_rate)}
              hint={`${data.totals.unanswered} not covered`}
              icon={<CheckCircle2 className="size-4" />}
              accent="bg-emerald-50 text-emerald-600 dark:bg-emerald-400/10 dark:text-emerald-300"
            />
            <Stat
              label="Rated helpful"
              value={pct(data.totals.helpful_rate)}
              hint={`${data.totals.rated} ratings`}
              icon={<ThumbsUp className="size-4" />}
              accent="bg-sky-50 text-sky-600 dark:bg-sky-400/10 dark:text-sky-300"
            />
            <Stat
              label="Asked in Arabic"
              value={data.totals.arabic_questions}
              hint={pct(data.totals.arabic_questions / data.totals.questions) + " of questions"}
              icon={<Languages className="size-4" />}
              accent="bg-violet-50 text-violet-600 dark:bg-violet-400/10 dark:text-violet-300"
            />
          </div>

          <Section title="Questions per day" description="Answered questions and questions the policies could not answer." actions={<Legend items={[{ label: "Answered", color: c.primary }, { label: "Not covered", color: c.secondary }]} />}>
            <div className="h-64">
              <ResponsiveContainer>
                <BarChart data={daily} margin={{ left: -24, right: 4, top: 4 }} barCategoryGap="25%">
                  <CartesianGrid vertical={false} stroke={c.grid} />
                  <XAxis dataKey="date" tickFormatter={shortDate} tick={{ fill: c.axis, fontSize: 11 }} axisLine={false} tickLine={false} minTickGap={24} />
                  <YAxis allowDecimals={false} tick={{ fill: c.axis, fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip cursor={{ fill: c.cursor }} content={(p) => <ChartTooltip {...p} labelFormat={shortDate} />} />
                  <RBar dataKey="answered" name="Answered" stackId="q" fill={c.primary} stroke={c.surface} strokeWidth={2} />
                  <RBar dataKey="unanswered" name="Not covered" stackId="q" fill={c.secondary} stroke={c.surface} strokeWidth={2} radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Section>

          <Section
            title="Policy gaps"
            description="Questions the documents don't answer, grouped across English and Arabic. Treat it as a to-do list for the next policy update."
            actions={
              data.unanswered.length > 0 && (
                <button className="btn-ghost border border-slate-200 dark:border-white/10" onClick={() => downloadCsv(data.unanswered)}>
                  <Download className="size-4" /> Export CSV
                </button>
              )
            }
          >
            {data.unanswered.length === 0 ? (
              <p className="text-sm text-slate-500">Every question was answered from the policies.</p>
            ) : (
              <div className="-mx-2 overflow-x-auto">
                <table className="w-full min-w-[560px] text-sm">
                  <thead>
                    <tr className="text-left text-xs text-slate-400 dark:text-slate-500">
                      <th className="px-2 pb-2 font-medium">Question</th>
                      <th className="px-2 pb-2 text-right font-medium">Asked</th>
                      <th className="px-2 pb-2 font-medium">Language</th>
                      <th className="px-2 pb-2 text-right font-medium">Last asked</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-white/[.05]">
                    {data.unanswered.map((g) => (
                      <tr key={g.search_query}>
                        <td className="px-2 py-2.5">
                          <div dir="auto" className="font-medium text-slate-800 dark:text-slate-100">
                            {g.question}
                          </div>
                          {g.question !== g.search_query && <div className="text-xs text-slate-500">searched as “{g.search_query}”</div>}
                        </td>
                        <td className="px-2 py-2.5 text-right font-semibold tabular-nums">{g.count}×</td>
                        <td className="px-2 py-2.5">
                          <div className="flex gap-1">
                            {g.languages.map((l) => (
                              <span key={l} className="chip border-slate-200 text-slate-600 uppercase dark:border-white/10 dark:text-slate-400">
                                {l}
                              </span>
                            ))}
                          </div>
                        </td>
                        <td className="px-2 py-2.5 text-right whitespace-nowrap text-slate-500">{timeAgo(g.last_asked)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>

          <div className="grid gap-6 lg:grid-cols-2">
            <Section title="Topics" description="Answered questions by policy document.">
              <div className="space-y-3.5">
                {data.topics.map((t) => (
                  <div key={t.topic}>
                    <div className="mb-1.5 flex items-center justify-between gap-3 text-sm">
                      <span className="truncate font-medium text-slate-700 dark:text-slate-200">{t.topic}</span>
                      <span className="flex shrink-0 items-center gap-3 text-xs text-slate-500 tabular-nums">
                        {t.helpful > 0 && (
                          <span className="inline-flex items-center gap-1">
                            <ThumbsUp className="size-3" /> {t.helpful}
                          </span>
                        )}
                        {t.not_helpful > 0 && (
                          <span className="inline-flex items-center gap-1">
                            <ThumbsDown className="size-3" /> {t.not_helpful}
                          </span>
                        )}
                        <span className="font-semibold text-slate-700 dark:text-slate-200">{t.questions}</span>
                      </span>
                    </div>
                    <Bar value={t.questions / maxTopic} />
                  </div>
                ))}
              </div>
            </Section>
            <Section title="Most-read sections" description="The policy sections answers cite most often.">
              <ol className="space-y-2.5">
                {data.top_sections.map((s, i) => (
                  <li key={`${s.topic}-${s.section}`} className="flex items-center gap-3 text-sm">
                    <span className="grid size-6 shrink-0 place-items-center rounded-md bg-slate-100 text-xs font-semibold text-slate-500 dark:bg-white/5 dark:text-slate-400">{i + 1}</span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium text-slate-800 dark:text-slate-100">{s.section}</span>
                      <span className="block truncate text-xs text-slate-500">{s.topic}</span>
                    </span>
                    <span className="font-semibold tabular-nums">{s.questions}</span>
                  </li>
                ))}
              </ol>
            </Section>
          </div>

          {data.not_helpful.length > 0 && (
            <Section title="Answers rated unhelpful" description="Staff feedback on answers that missed the mark.">
              <div className="space-y-3">
                {data.not_helpful.map((n) => (
                  <div key={n.asked_at + n.question} className="rounded-xl border border-slate-200 p-4 dark:border-white/[.07]">
                    <div className="flex items-start justify-between gap-3">
                      <div dir="auto" className="font-medium text-slate-900 dark:text-white">
                        {n.question}
                      </div>
                      <span className="shrink-0 text-xs text-slate-400">{timeAgo(n.asked_at)}</span>
                    </div>
                    <p dir="auto" className="mt-1 line-clamp-2 text-sm text-slate-500 dark:text-slate-400">
                      {n.answer}
                    </p>
                    {n.comment && (
                      <p className="mt-2 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-400/10 dark:text-rose-300">
                        <ThumbsDown className="mr-1.5 inline size-3.5" />
                        {n.comment}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            </Section>
          )}
        </div>
      )}
    </div>
  );
}
