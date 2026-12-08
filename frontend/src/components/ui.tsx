import { AlertTriangle, Inbox, Loader2 } from "lucide-react";
import { ReactNode, useCallback, useEffect, useState } from "react";

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(fn, deps);
  const reload = useCallback(() => {
    setLoading(true);
    setError(null);
    run().then(setData).catch((e: Error) => setError(e.message)).finally(() => setLoading(false));
  }, [run]);
  useEffect(() => { reload(); }, [reload]);
  return { data, error, loading, reload, setData };
}

export function Card({ title, subtitle, actions, children, className = "" }: { title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl border border-slate-200 bg-white shadow-card ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 px-5 py-3.5">
          <div>
            {title && <h2 className="text-sm font-semibold text-navy-800">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
          </div>
          {actions}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-navy-900">{title}</h1>
        {description && <p className="mt-1 max-w-3xl text-sm text-slate-500">{description}</p>}
      </div>
      {actions}
    </div>
  );
}

export function Stat({ label, value, hint, tone = "default" }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "default" | "warn" | "good" }) {
  const color = tone === "warn" ? "text-amber-700" : tone === "good" ? "text-emerald-700" : "text-navy-800";
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-4 py-3.5 shadow-card">
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className={`mt-1 text-2xl font-semibold ${color}`}>{value}</div>
      {hint && <div className="mt-0.5 text-xs text-slate-500">{hint}</div>}
    </div>
  );
}

const BADGE: Record<string, string> = {
  high: "bg-rose-50 text-rose-700 ring-rose-200", medium: "bg-amber-50 text-amber-700 ring-amber-200", low: "bg-slate-50 text-slate-600 ring-slate-200",
  open: "bg-sky-50 text-sky-700 ring-sky-200", investigated: "bg-indigo-50 text-indigo-700 ring-indigo-200",
  confirmed: "bg-emerald-50 text-emerald-700 ring-emerald-200", corrected: "bg-teal-50 text-teal-700 ring-teal-200",
  rejected: "bg-rose-50 text-rose-700 ring-rose-200", awaiting_review: "bg-amber-50 text-amber-700 ring-amber-200",
  reviewed: "bg-emerald-50 text-emerald-700 ring-emerald-200", unconfirmed: "bg-amber-50 text-amber-700 ring-amber-200",
  completed: "bg-emerald-50 text-emerald-700 ring-emerald-200", failed: "bg-rose-50 text-rose-700 ring-rose-200",
  ingested: "bg-emerald-50 text-emerald-700 ring-emerald-200", "not investigated": "bg-slate-50 text-slate-600 ring-slate-200",
  sample: "bg-navy-50 text-navy-600 ring-navy-200", synthetic: "bg-violet-50 text-violet-700 ring-violet-200",
};

export function Badge({ children, tone }: { children: ReactNode; tone?: string }) {
  const key = tone ?? String(children);
  return <span className={`inline-flex items-center whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${BADGE[key] ?? "bg-slate-50 text-slate-600 ring-slate-200"}`}>{String(children).replace(/_/g, " ")}</span>;
}

export function Spinner({ label = "Loading…" }: { label?: string }) {
  return <div className="flex items-center gap-2 py-6 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" />{label}</div>;
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="flex-1">{message}</div>
      {onRetry && <button className="text-xs font-medium underline" onClick={onRetry}>Retry</button>}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="flex flex-col items-center gap-2 py-8 text-center text-sm text-slate-500"><Inbox className="h-5 w-5 text-slate-400" />{children}</div>;
}

export function Notice({ children, tone = "info" }: { children: ReactNode; tone?: "info" | "warn" }) {
  const c = tone === "warn" ? "border-amber-200 bg-amber-50 text-amber-900" : "border-navy-100 bg-navy-50 text-navy-700";
  return <div className={`rounded-lg border px-4 py-2.5 text-xs leading-relaxed ${c}`}>{children}</div>;
}

export function Button({ children, variant = "primary", className = "", ...rest }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" }) {
  const v = variant === "primary" ? "bg-navy-700 text-white hover:bg-navy-800 disabled:bg-navy-200"
    : variant === "secondary" ? "border border-slate-300 bg-white text-navy-700 hover:bg-slate-50 disabled:text-slate-400"
    : "text-navy-600 hover:bg-navy-50";
  return <button className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-3.5 py-2 text-sm font-medium transition disabled:cursor-not-allowed ${v} ${className}`} {...rest}>{children}</button>;
}

export function Select({ label, className = "", children, ...rest }: React.SelectHTMLAttributes<HTMLSelectElement> & { label?: string }) {
  return (
    <label className={`flex flex-col gap-1 text-xs font-medium text-slate-600 ${className}`}>
      {label}
      <select className="rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-800 focus:border-navy-400 focus:outline-none focus:ring-2 focus:ring-navy-100" {...rest}>{children}</select>
    </label>
  );
}

export function Input({ label, className = "", ...rest }: React.InputHTMLAttributes<HTMLInputElement> & { label?: string }) {
  return (
    <label className={`flex flex-col gap-1 text-xs font-medium text-slate-600 ${className}`}>
      {label}
      <input className="rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-800 focus:border-navy-400 focus:outline-none focus:ring-2 focus:ring-navy-100" {...rest} />
    </label>
  );
}

export function ProbBar({ value, max = 1, tone = "navy" }: { value: number; max?: number; tone?: "navy" | "slate" }) {
  const pct = Math.max(0, Math.min(100, (value / max) * 100));
  return (
    <div className="h-2 w-full rounded-full bg-slate-100">
      <div className={`h-2 rounded-full ${tone === "navy" ? "bg-navy-500" : "bg-slate-400"}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

// Model probabilities are never shown as exactly 0 % or 100 %.
export const pct = (v: number | null | undefined, d = 1) => {
  if (v === null || v === undefined) return "–";
  const lim = 0.5 * 10 ** -(d + 2);
  if (v < lim) return `<${(100 * 2 * lim).toFixed(d)}%`;
  if (v < 1 && v > 1 - lim) return `>${(100 - 100 * 2 * lim).toFixed(d)}%`;
  return `${(v * 100).toFixed(d)}%`;
};
export const fmtTs = (ts: string | null | undefined) => (ts ? ts.replace("T", " ").slice(0, 16) : "–");
