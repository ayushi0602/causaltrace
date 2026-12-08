"""Graph store interface. Every backend (NetworkX, Neo4j) implements these methods,
so the rest of the app never depends on which database is used."""
from __future__ import annotations

from abc import ABC, abstractmethod


class GraphStore(ABC):
    backend: str = "abstract"

    @abstractmethod
    def clear(self) -> None: ...

    @abstractmethod
    def add_node(self, node_id: str, label: str, **props) -> None: ...

    @abstractmethod
    def add_edge(self, src: str, rel: str, dst: str, **props) -> None: ...

    @abstractmethod
    def node(self, node_id: str) -> dict | None: ...

    @abstractmethod
    def nodes(self, label: str | None = None) -> list[dict]: ...

    @abstractmethod
    def edges(self) -> list[dict]: ...

    @abstractmethod
    def out_edges(self, node_id: str, rel: str | None = None) -> list[dict]: ...

    @abstractmethod
    def in_edges(self, node_id: str, rel: str | None = None) -> list[dict]: ...

    def stats(self) -> dict:
        counts: dict[str, int] = {}
        for n in self.nodes():
            counts[n["label"]] = counts.get(n["label"], 0) + 1
        rels: dict[str, int] = {}
        for e in self.edges():
            rels[e["rel"]] = rels.get(e["rel"], 0) + 1
        return {"backend": self.backend, "nodes": sum(counts.values()), "edges": sum(rels.values()),
                "node_types": counts, "relationship_types": rels}
