"""Optional Neo4j backend, enabled with CT_GRAPH_BACKEND=neo4j.

It implements the same GraphStore interface with parameterised Cypher. It has
NOT been tested against a live Neo4j server in this project (none was available
locally); the NetworkX backend is the tested default.
"""
from __future__ import annotations

import re

from causaltrace.graph.base import GraphStore

_SAFE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _ident(name: str) -> str:
    """Labels and relationship types cannot be Cypher parameters, so whitelist them."""
    if not _SAFE.match(name):
        raise ValueError(f"Unsafe Cypher identifier: {name!r}")
    return name


class Neo4jGraphStore(GraphStore):
    backend = "neo4j"

    def __init__(self, uri: str, user: str, password: str) -> None:
        from neo4j import GraphDatabase  # imported lazily: optional dependency

        if not uri:
            raise ValueError("CT_NEO4J_URI is not set")
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        self.driver.verify_connectivity()

    def _run(self, cypher: str, **params) -> list[dict]:
        with self.driver.session() as s:
            return [r.data() for r in s.run(cypher, **params)]

    def clear(self) -> None:
        self._run("MATCH (n:CTNode) DETACH DELETE n")

    def add_node(self, node_id: str, label: str, **props) -> None:
        self._run(f"MERGE (n:CTNode {{id: $id}}) SET n:{_ident(label)}, n += $props, n.label = $label",
                  id=node_id, label=label, props=props)

    def add_edge(self, src: str, rel: str, dst: str, **props) -> None:
        self._run(f"MATCH (a:CTNode {{id: $s}}), (b:CTNode {{id: $d}}) MERGE (a)-[r:{_ident(rel)}]->(b) SET r += $props",
                  s=src, d=dst, props=props)

    def node(self, node_id: str) -> dict | None:
        res = self._run("MATCH (n:CTNode {id: $id}) RETURN properties(n) AS p", id=node_id)
        return res[0]["p"] if res else None

    def nodes(self, label: str | None = None) -> list[dict]:
        if label:
            return [r["p"] for r in self._run(f"MATCH (n:{_ident(label)}:CTNode) RETURN properties(n) AS p")]
        return [r["p"] for r in self._run("MATCH (n:CTNode) RETURN properties(n) AS p")]

    def _edges(self, where: str = "", **params) -> list[dict]:
        rows = self._run(f"MATCH (a:CTNode)-[r]->(b:CTNode) {where} "
                         "RETURN a.id AS source, b.id AS target, type(r) AS rel, properties(r) AS p", **params)
        return [{"source": r["source"], "target": r["target"], "rel": r["rel"], **r["p"]} for r in rows]

    def edges(self) -> list[dict]:
        return self._edges()

    def out_edges(self, node_id: str, rel: str | None = None) -> list[dict]:
        return [e for e in self._edges("WHERE a.id = $id", id=node_id) if rel is None or e["rel"] == rel]

    def in_edges(self, node_id: str, rel: str | None = None) -> list[dict]:
        return [e for e in self._edges("WHERE b.id = $id", id=node_id) if rel is None or e["rel"] == rel]
