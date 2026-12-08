import { useMemo, useState } from "react";
import { api } from "../api";
import GraphView, { LAYERS } from "../components/GraphView";
import { Badge, Card, Empty, ErrorBox, Notice, PageHeader, Select, Spinner, useAsync } from "../components/ui";

export default function KnowledgeGraph() {
  const machines = useAsync(() => api.machines(), []);
  const stats = useAsync(() => api.graphStats(), []);
  const [machine, setMachine] = useState("P-101");
  const [hidden, setHidden] = useState<string[]>(["Document"]);
  const [selected, setSelected] = useState<string | null>(null);
  const graph = useAsync(() => api.graph(machine || undefined), [machine]);
  const node = useAsync(() => (selected ? api.graphNode(selected) : Promise.resolve(null)), [selected]);

  const view = useMemo(() => {
    if (!graph.data) return null;
    const nodes = graph.data.nodes.filter((n) => !hidden.includes(n.label));
    const ids = new Set(nodes.map((n) => n.id));
    return { nodes, edges: graph.data.edges.filter((e) => ids.has(e.source) && ids.has(e.target)) };
  }, [graph.data, hidden]);

  return (
    <>
      <PageHeader title="Knowledge Graph" description="Machines, components, sensors, symptoms, error codes, failures, root causes, maintenance actions, documents and reviewed incidents. Click a node to inspect its relationships."
        actions={stats.data && <div className="text-xs text-slate-500">Backend <b>{stats.data.backend}</b> · {stats.data.nodes} nodes · {stats.data.edges} relationships</div>} />
      <div className="mb-4 flex flex-wrap items-end gap-4">
        <Select label="Machine instances" value={machine} onChange={(e) => { setMachine(e.target.value); setSelected(null); }}>
          <option value="">All machines</option>
          {machines.data?.map((m) => <option key={m.machine_id} value={m.machine_id}>{m.machine_id} · {m.name}</option>)}
        </Select>
        <div className="flex flex-wrap gap-3 pb-1.5">
          {Object.entries(LAYERS).map(([label, s]) => (
            <label key={label} className="flex items-center gap-1.5 text-xs text-slate-600">
              <input type="checkbox" checked={!hidden.includes(label)} onChange={(e) => setHidden(e.target.checked ? hidden.filter((h) => h !== label) : [...hidden, label])} />
              <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: s.color }} />{label}
            </label>
          ))}
        </div>
      </div>
      <div className="grid gap-5 xl:grid-cols-4">
        <Card className="xl:col-span-3" title="Causal chain: Machine → Component → Sensor → Symptom → Failure → Root cause → Action" subtitle="Drag to pan, scroll to zoom, click legend entries to toggle types">
          {graph.loading ? <Spinner /> : graph.error ? <ErrorBox message={graph.error} /> : view ? (
            <GraphView nodes={view.nodes} edges={view.edges} selected={selected} onSelect={setSelected} />
          ) : null}
        </Card>
        <div className="space-y-5">
          <Card title="Node details">
            {!selected ? <Empty>Click a node in the graph.</Empty> : node.loading ? <Spinner /> : node.data ? (
              <div className="space-y-3 text-sm">
                <div><Badge tone="sample">{node.data.node.label}</Badge><div className="mt-1 font-semibold text-navy-900">{node.data.node.name}</div><div className="font-mono text-[11px] text-slate-400">{node.data.node.id}</div></div>
                <div>
                  <div className="text-xs font-medium text-slate-600">Outgoing</div>
                  <ul className="mt-1 space-y-1 text-xs">{node.data.outgoing.map((o, i) => <li key={i}><span className="font-mono text-[10px] text-navy-500">{o.rel}</span> → <button className="text-left hover:underline" onClick={() => setSelected(o.target)}>{o.name}</button></li>)}{!node.data.outgoing.length && <li className="text-slate-400">none</li>}</ul>
                </div>
                <div>
                  <div className="text-xs font-medium text-slate-600">Incoming</div>
                  <ul className="mt-1 space-y-1 text-xs">{node.data.incoming.map((o, i) => <li key={i}><button className="text-left hover:underline" onClick={() => setSelected(o.source)}>{o.name}</button> → <span className="font-mono text-[10px] text-navy-500">{o.rel}</span></li>)}{!node.data.incoming.length && <li className="text-slate-400">none</li>}</ul>
                </div>
              </div>
            ) : <ErrorBox message={node.error ?? "Not found"} />}
          </Card>
          {stats.data && (
            <Card title="Relationship types">
              <ul className="space-y-1 text-xs">{Object.entries(stats.data.relationship_types).map(([k, v]) => <li key={k} className="flex justify-between"><span className="font-mono text-navy-700">{k}</span><span className="tabular-nums">{v}</span></li>)}</ul>
            </Card>
          )}
          <Notice>Default backend is NetworkX (in-memory). Set CT_GRAPH_BACKEND=neo4j to use Neo4j through the same interface.</Notice>
        </div>
      </div>
    </>
  );
}
