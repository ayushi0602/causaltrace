"""Graph queries written against the GraphStore interface (backend independent)."""
from __future__ import annotations

from causaltrace.graph.base import GraphStore
from causaltrace.graph.builder import nid


def _name(g: GraphStore, node_id: str) -> str:
    n = g.node(node_id)
    return n.get("name", node_id) if n else node_id


def candidate_causes(g: GraphStore, symptoms: list[str], error_codes: list[str], machine_id: str | None = None) -> list[dict]:
    """Root causes reachable from observed symptoms and error codes, with the explaining paths.

    Paths followed:
      Symptom -ASSOCIATED_WITH-> Failure -CAUSED_BY-> RootCause
      ErrorCode -SUGGESTS-> RootCause
      ErrorCode -INDICATES-> Symptom -> Failure -> RootCause
    """
    found: dict[str, dict] = {}

    def hit(cause_id: str, path: list[str]) -> None:
        key = cause_id.split(":", 1)[1]
        entry = found.setdefault(key, {"cause": key, "name": _name(g, cause_id), "paths": [], "actions": [], "components": []})
        text = " → ".join(path)
        if text not in entry["paths"]:
            entry["paths"].append(text)

    def from_symptom(sym_id: str, prefix: list[str]) -> None:
        for e1 in g.out_edges(sym_id, "ASSOCIATED_WITH"):
            for e2 in g.out_edges(e1["target"], "CAUSED_BY"):
                hit(e2["target"], prefix + [_name(g, sym_id), _name(g, e1["target"]), _name(g, e2["target"])])

    for s in symptoms:
        from_symptom(nid("symptom", s), [])
    for code in error_codes:
        cid = nid("code", code)
        if not g.node(cid):
            continue
        for e in g.out_edges(cid, "SUGGESTS"):
            hit(e["target"], [_name(g, cid), _name(g, e["target"])])
        for e in g.out_edges(cid, "INDICATES"):
            from_symptom(e["target"], [_name(g, cid)])

    for key, entry in found.items():
        cid = nid("cause", key)
        entry["actions"] = [_name(g, e["target"]) for e in g.out_edges(cid, "ADDRESSED_BY")]
        comps = [e["target"] for e in g.out_edges(cid, "INVOLVES")]
        if machine_id:
            comps = [c for c in comps if c.startswith(nid("component", machine_id) + ":")]
        entry["components"] = [_name(g, c) for c in comps]
        entry["documents"] = [_name(g, e["source"]) for e in g.in_edges(cid, "MENTIONS")]
        entry["confirmed_incidents"] = len(g.in_edges(cid, "CONFIRMED_AS"))
    return sorted(found.values(), key=lambda x: -len(x["paths"]))


def machine_components(g: GraphStore, machine_id: str) -> list[dict]:
    out = []
    for e in g.out_edges(nid("machine", machine_id), "HAS_COMPONENT"):
        sensors = [_name(g, s["target"]) for s in g.out_edges(e["target"], "HAS_SENSOR")]
        out.append({"component": _name(g, e["target"]), "sensors": sensors})
    return out


def subgraph(g: GraphStore, machine_id: str | None = None, labels: list[str] | None = None) -> dict:
    """Nodes + edges for visualisation. With machine_id, only that machine's instance nodes are kept."""
    keep = []
    for n in g.nodes():
        mid = n.get("machine_id") or (n.get("key") if n["label"] == "Machine" else None)
        if machine_id and n["label"] in ("Machine", "Component", "Sensor") and mid != machine_id:
            continue
        if n["label"] == "Incident" and machine_id:
            if not any(e["source"] == nid("machine", machine_id) for e in g.in_edges(n["id"], "HAD_INCIDENT")):
                continue
        if labels and n["label"] not in labels:
            continue
        keep.append(n)
    ids = {n["id"] for n in keep}
    edges = [e for e in g.edges() if e["source"] in ids and e["target"] in ids]
    return {"nodes": keep, "edges": edges}


def neighbourhood(g: GraphStore, node_id: str) -> dict:
    n = g.node(node_id)
    if not n:
        return {}
    return {
        "node": n,
        "outgoing": [{"rel": e["rel"], "target": e["target"], "name": _name(g, e["target"])} for e in g.out_edges(node_id)],
        "incoming": [{"rel": e["rel"], "source": e["source"], "name": _name(g, e["source"])} for e in g.in_edges(node_id)],
    }
