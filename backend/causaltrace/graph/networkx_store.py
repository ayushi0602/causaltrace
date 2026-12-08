"""In-memory graph backend (default). A NetworkX MultiDiGraph."""
from __future__ import annotations

import networkx as nx

from causaltrace.graph.base import GraphStore


class NetworkXGraphStore(GraphStore):
    backend = "networkx"

    def __init__(self) -> None:
        self.g = nx.MultiDiGraph()

    def clear(self) -> None:
        self.g.clear()

    def add_node(self, node_id: str, label: str, **props) -> None:
        self.g.add_node(node_id, label=label, **props)

    def add_edge(self, src: str, rel: str, dst: str, **props) -> None:
        if src not in self.g or dst not in self.g:
            raise KeyError(f"Both nodes must exist before adding edge {src} -[{rel}]-> {dst}")
        # avoid duplicate identical relations
        if any(d.get("rel") == rel for d in self.g.get_edge_data(src, dst, default={}).values()):
            return
        self.g.add_edge(src, dst, key=rel, rel=rel, **props)

    def node(self, node_id: str) -> dict | None:
        if node_id not in self.g:
            return None
        return {"id": node_id, **self.g.nodes[node_id]}

    def nodes(self, label: str | None = None) -> list[dict]:
        return [{"id": n, **d} for n, d in self.g.nodes(data=True) if label is None or d.get("label") == label]

    def edges(self) -> list[dict]:
        return [{"source": u, "target": v, **d} for u, v, d in self.g.edges(data=True)]

    def out_edges(self, node_id: str, rel: str | None = None) -> list[dict]:
        if node_id not in self.g:
            return []
        return [{"source": u, "target": v, **d} for u, v, d in self.g.out_edges(node_id, data=True)
                if rel is None or d.get("rel") == rel]

    def in_edges(self, node_id: str, rel: str | None = None) -> list[dict]:
        if node_id not in self.g:
            return []
        return [{"source": u, "target": v, **d} for u, v, d in self.g.in_edges(node_id, data=True)
                if rel is None or d.get("rel") == rel]
