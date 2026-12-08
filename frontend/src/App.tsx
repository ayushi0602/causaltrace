import { Activity, ClipboardCheck, Cpu, FileText, Gauge, Network, Search, Upload } from "lucide-react";
import { Suspense, lazy } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { Spinner, useAsync } from "./components/ui";
import { api } from "./api";
import Dashboard from "./pages/Dashboard";
import Machines from "./pages/Machines";
import SensorMonitoring from "./pages/SensorMonitoring";
import DataUpload from "./pages/DataUpload";
import Investigation from "./pages/Investigation";
// Plotly is large, so the graph page is loaded on demand.
const KnowledgeGraph = lazy(() => import("./pages/KnowledgeGraph"));
import Reports from "./pages/Reports";
import FeedbackHistory from "./pages/FeedbackHistory";

const NAV = [
  { to: "/", label: "Dashboard", icon: Gauge },
  { to: "/machines", label: "Machines", icon: Cpu },
  { to: "/sensors", label: "Sensor Monitoring", icon: Activity },
  { to: "/upload", label: "Data Upload", icon: Upload },
  { to: "/investigate", label: "Incident Investigation", icon: Search },
  { to: "/graph", label: "Knowledge Graph", icon: Network },
  { to: "/reports", label: "Diagnosis Reports", icon: FileText },
  { to: "/feedback", label: "Feedback & History", icon: ClipboardCheck },
];

export default function App() {
  const health = useAsync(() => api.health(), []);
  return (
    <div className="flex min-h-screen bg-canvas text-slate-800">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-slate-200 bg-white md:flex">
        <div className="flex items-center gap-2.5 px-5 py-5">
          <img src="/favicon.svg" alt="" className="h-8 w-8" />
          <div>
            <div className="text-sm font-semibold text-navy-900">CausalTrace</div>
            <div className="text-[11px] text-slate-500">Explainable RCA</div>
          </div>
        </div>
        <nav className="flex-1 space-y-0.5 px-3">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === "/"}
              className={({ isActive }) => `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition ${isActive ? "bg-navy-50 font-medium text-navy-800" : "text-slate-600 hover:bg-slate-50 hover:text-navy-700"}`}>
              <Icon className="h-4 w-4" />{label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-slate-100 px-5 py-4 text-[11px] leading-relaxed text-slate-500">
          {health.data ? (
            <>
              <div><span className={`mr-1.5 inline-block h-1.5 w-1.5 rounded-full ${health.data.status === "ok" ? "bg-emerald-500" : "bg-rose-500"}`} />API {health.data.status}</div>
              <div>Graph: {health.data.graph_backend}</div>
              <div>LLM: none (extractive mode)</div>
            </>
          ) : health.error ? <div className="text-rose-600">API unreachable</div> : <div>Connecting…</div>}
          <div className="mt-2 text-slate-400">Sample data is synthetic.</div>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <nav className="flex gap-1 overflow-x-auto border-b border-slate-200 bg-white px-3 py-2 md:hidden">
          {NAV.map(({ to, label }) => (
            <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => `whitespace-nowrap rounded-md px-2.5 py-1.5 text-xs ${isActive ? "bg-navy-50 font-medium text-navy-800" : "text-slate-600"}`}>{label}</NavLink>
          ))}
        </nav>
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 md:px-8 md:py-8">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/machines" element={<Machines />} />
            <Route path="/machines/:id" element={<Machines />} />
            <Route path="/sensors" element={<SensorMonitoring />} />
            <Route path="/upload" element={<DataUpload />} />
            <Route path="/investigate" element={<Investigation />} />
            <Route path="/graph" element={<Suspense fallback={<Spinner label="Loading graph view…" />}><KnowledgeGraph /></Suspense>} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/reports/:id" element={<Reports />} />
            <Route path="/feedback" element={<FeedbackHistory />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
