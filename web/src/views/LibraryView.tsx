import clsx from "clsx";
import { BookOpen, FileText, FileType2, Globe, Loader2, Trash2, UploadCloud } from "lucide-react";
import { useRef, useState } from "react";
import { api, ApiError } from "../api";
import { Empty, PageHeader, Skeleton } from "../components/ui";
import type { DocumentInfo } from "../types";

const ICONS: Record<string, typeof FileText> = { pdf: FileType2, html: Globe, htm: Globe };

export function LibraryView({ documents, onChange }: { documents: DocumentInfo[] | null; onChange: () => void }) {
  const [drag, setDrag] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  async function upload(files: File[]) {
    if (!files.length) return;
    setBusy(true);
    setMessage(null);
    try {
      const r = await api.upload(files);
      const added = r.documents.map((d) => `${d.source} (${d.chunks} chunks, ${d.status})`).join(", ");
      const failed = r.errors.map((e) => `${e.source}: ${e.error}`).join("; ");
      setMessage({ ok: !failed, text: [added && `Indexed ${added}.`, failed && `Failed: ${failed}`].filter(Boolean).join(" ") });
      onChange();
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Upload failed." });
    } finally {
      setBusy(false);
    }
  }

  async function remove(doc: DocumentInfo) {
    if (confirm !== doc.doc_id) {
      setConfirm(doc.doc_id);
      setTimeout(() => setConfirm((c) => (c === doc.doc_id ? null : c)), 4000);
      return;
    }
    setConfirm(null);
    setDeleting(doc.doc_id);
    try {
      await api.deleteDocument(doc.doc_id);
      onChange();
    } finally {
      setDeleting(null);
    }
  }

  const total = documents?.reduce((n, d) => n + d.chunks, 0) ?? 0;

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6 sm:py-10">
      <PageHeader title="Policy library" subtitle="Documents PolicyPilot answers from. New uploads are chunked, embedded and searchable straight away." />

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          upload([...e.dataTransfer.files]);
        }}
        onClick={() => input.current?.click()}
        className={clsx(
          "grid cursor-pointer place-items-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition",
          drag ? "border-brand-400 bg-brand-50/60 dark:bg-brand-500/10" : "border-slate-200 bg-white/60 hover:border-brand-300 dark:border-white/10 dark:bg-white/[.02]",
        )}
      >
        <input ref={input} type="file" multiple hidden accept=".pdf,.docx,.html,.htm,.md,.txt" onChange={(e) => upload([...(e.target.files ?? [])])} />
        <div className="grid size-12 place-items-center rounded-2xl bg-gradient-to-br from-brand-500 to-violet-500 text-white shadow-lg shadow-brand-500/30">
          {busy ? <Loader2 className="size-5 animate-spin" /> : <UploadCloud className="size-5" />}
        </div>
        <div className="mt-3 font-medium text-slate-900 dark:text-white">{busy ? "Indexing…" : "Drop policy documents here, or click to browse"}</div>
        <div className="mt-1 text-sm text-slate-500 dark:text-slate-400">PDF, Word, HTML, Markdown or plain text</div>
      </div>
      {message && <p className={clsx("mt-3 text-sm", message.ok ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400")}>{message.text}</p>}

      <div className="mt-8 mb-3 flex items-baseline justify-between">
        <h2 className="font-semibold text-slate-900 dark:text-white">Indexed documents</h2>
        {documents && (
          <span className="text-sm text-slate-500 dark:text-slate-400">
            {documents.length} documents · {total} chunks
          </span>
        )}
      </div>
      {documents === null ? (
        <div className="space-y-2">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-16" />
          ))}
        </div>
      ) : documents.length === 0 ? (
        <Empty icon={<BookOpen className="size-5" />} title="No documents yet">
          Upload a policy above, or run <code>make ingest</code> to load the sample handbook.
        </Empty>
      ) : (
        <div className="card divide-y divide-slate-100 dark:divide-white/[.06]">
          {documents.map((d) => {
            const ext = d.source.split(".").pop()?.toLowerCase() ?? "";
            const Icon = ICONS[ext] ?? FileText;
            return (
              <div key={d.doc_id} className="group flex items-center gap-4 px-4 py-3.5">
                <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-slate-100 text-slate-500 dark:bg-white/5 dark:text-slate-400">
                  <Icon className="size-5" />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="truncate font-medium text-slate-900 dark:text-white">{d.title}</div>
                  <div className="truncate text-xs text-slate-500 dark:text-slate-400">
                    {d.source} · {d.chunks} chunks{d.pages ? ` · ${d.pages} pages` : ""}
                  </div>
                </div>
                <span className="chip hidden border-slate-200 text-slate-500 uppercase sm:inline-flex dark:border-white/10 dark:text-slate-400">{ext}</span>
                <button
                  aria-label={`Remove ${d.title}`}
                  onClick={() => remove(d)}
                  className={clsx("btn-ghost !p-2 hover:!text-rose-600", confirm === d.doc_id ? "!text-rose-600" : "opacity-60 group-hover:opacity-100")}
                >
                  {deleting === d.doc_id ? <Loader2 className="size-4 animate-spin" /> : <Trash2 className="size-4" />}
                  {confirm === d.doc_id && <span className="text-xs font-medium">Remove?</span>}
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
