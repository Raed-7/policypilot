import { useEffect, useState } from "react";

export function useDarkMode() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));
  useEffect(() => {
    const observer = new MutationObserver(() => setDark(document.documentElement.classList.contains("dark")));
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    return () => observer.disconnect();
  }, []);
  return dark;
}

export function chartColors(dark: boolean) {
  return {
    primary: dark ? "#818cf8" : "#6366f1",
    secondary: "#d97706",
    grid: dark ? "rgba(255,255,255,.06)" : "#eef0f4",
    axis: dark ? "#64748b" : "#94a3b8",
    surface: dark ? "#11131b" : "#ffffff",
    cursor: dark ? "rgba(255,255,255,.04)" : "rgba(99,102,241,.06)",
  };
}

interface TooltipProps {
  active?: boolean;
  label?: string | number;
  payload?: readonly { name?: string | number; value?: unknown; color?: string; dataKey?: unknown }[];
  format?: (v: number) => string;
  labelFormat?: (l: string | number) => string;
}

export function ChartTooltip({ active, payload, label, format = String, labelFormat = String }: TooltipProps) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-slate-200 bg-white/95 px-3 py-2 text-xs shadow-lg backdrop-blur dark:border-white/10 dark:bg-slate-900/95">
      {label != null && <div className="mb-1 font-medium text-slate-900 dark:text-white">{labelFormat(label)}</div>}
      {payload.map((p) => (
        <div key={String(p.dataKey)} className="flex items-center gap-2 text-slate-600 dark:text-slate-300">
          <span className="size-2 rounded-sm" style={{ background: p.color }} />
          <span className="flex-1">{p.name}</span>
          <span className="font-medium text-slate-900 tabular-nums dark:text-white">{format(Number(p.value))}</span>
        </div>
      ))}
    </div>
  );
}

export function Legend({ items }: { items: { label: string; color: string }[] }) {
  return (
    <div className="flex flex-wrap gap-4 text-xs text-slate-500 dark:text-slate-400">
      {items.map((i) => (
        <span key={i.label} className="inline-flex items-center gap-1.5">
          <span className="size-2.5 rounded-sm" style={{ background: i.color }} />
          {i.label}
        </span>
      ))}
    </div>
  );
}
