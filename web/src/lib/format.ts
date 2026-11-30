export const pct = (x: number | null | undefined, digits = 0) => (x == null ? "–" : `${(100 * x).toFixed(digits)}%`);

export const shortModel = (name: string) => name.split("/").pop() ?? name;

export const isArabic = (text: string) => (text.match(/[؀-ۿ]/g)?.length ?? 0) > (text.match(/[A-Za-z]/g)?.length ?? 0);

const STOPWORDS = new Set(
  "a an and are as at be by can do does for from has have how i if in is it me my of on or should the to was what when where which who why will with you your".split(" "),
);

export function queryTerms(query: string): string[] {
  return [...new Set((query.toLowerCase().match(/[\w£%]+/g) ?? []).filter((t) => t.length > 2 && !STOPWORDS.has(t)))];
}

export type Span = { text: string; quoted?: boolean; term?: boolean };

/** The part of a passage around the sentences an answer quotes, split into plain, quoted and query-term spans. */
export function excerpt(text: string, answer: string, query: string, limit = 700): { spans: Span[]; before: boolean; after: boolean } {
  const quoted = answer
    .split(/\s*\[\d+(?:\s*,\s*\d+)*\]\s*/)
    .map((q) => q.trim().replace(/\.$/, ""))
    .filter((q) => q.length > 15 && text.includes(q));
  const firstQuote = quoted.length ? Math.min(...quoted.map((q) => text.indexOf(q))) : -1;
  let start = firstQuote > 200 ? text.indexOf(" ", firstQuote - 200) + 1 : 0;
  if (start < 0) start = 0;
  let end = Math.min(text.length, Math.max(start + limit, firstQuote >= 0 ? text.indexOf(quoted[quoted.length - 1]) + quoted[quoted.length - 1].length + 80 : 0));
  if (end < text.length) end = text.lastIndexOf(" ", end) > start ? text.lastIndexOf(" ", end) : end;
  const window = text.slice(start, end);

  const marks: [number, number, "quoted" | "term"][] = [];
  for (const q of quoted) {
    const i = window.indexOf(q);
    if (i >= 0) marks.push([i, i + q.length, "quoted"]);
  }
  for (const term of queryTerms(query)) {
    const re = new RegExp(`\\b${term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\w*`, "gi");
    for (const m of window.matchAll(re)) marks.push([m.index!, m.index! + m[0].length, "term"]);
  }
  marks.sort((a, b) => a[0] - b[0] || (a[2] === "quoted" ? -1 : 1));

  const spans: Span[] = [];
  let pos = 0;
  for (const [s, e, kind] of marks) {
    if (s < pos) continue;
    if (s > pos) spans.push({ text: window.slice(pos, s) });
    if (kind === "quoted") {
      // keep term emphasis inside quoted spans
      spans.push(...splitTerms(window.slice(s, e), query).map((sp) => ({ ...sp, quoted: true })));
    } else spans.push({ text: window.slice(s, e), term: true });
    pos = e;
  }
  if (pos < window.length) spans.push({ text: window.slice(pos) });
  return { spans, before: start > 0, after: end < text.length };
}

function splitTerms(text: string, query: string): Span[] {
  const terms = queryTerms(query);
  if (!terms.length) return [{ text }];
  const re = new RegExp(`\\b(?:${terms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})\\w*`, "gi");
  const out: Span[] = [];
  let pos = 0;
  for (const m of text.matchAll(re)) {
    if (m.index! > pos) out.push({ text: text.slice(pos, m.index) });
    out.push({ text: m[0], term: true });
    pos = m.index! + m[0].length;
  }
  if (pos < text.length) out.push({ text: text.slice(pos) });
  return out;
}

export const timeAgo = (iso: string) => {
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  const s = (Date.now() - d.getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
};
