"""Build the knowledge graph from the domain knowledge, the machine registry,
indexed documents and reviewed incidents."""
from __future__ import annotations

import json
import logging

from causaltrace import db
from causaltrace.config import get_settings
from causaltrace.graph.base import GraphStore
from causaltrace.graph.networkx_store import NetworkXGraphStore
from causaltrace.knowledge import (
    ERROR_CODES, FAILURES, MACHINE_TYPES, MAINTENANCE_ACTIONS, ROOT_CAUSES, SENSOR_UNITS, SYMPTOM_SENSOR, SYMPTOMS,
    cause_label,
)

log = logging.getLogger(__name__)


def nid(kind: str, *parts: str) -> str:
    return f"{kind}:" + ":".join(parts)


def build_knowledge_layer(g: GraphStore) -> None:
    """Machine-independent knowledge: symptoms, failures, causes, actions, error codes."""
    for s, label in SYMPTOMS.items():
        g.add_node(nid("symptom", s), "Symptom", name=label, key=s)
    for f, info in FAILURES.items():
        g.add_node(nid("failure", f), "Failure", name=info["label"], key=f)
        for s in info["symptoms"]:
            g.add_edge(nid("symptom", s), "ASSOCIATED_WITH", nid("failure", f))
    for a, label in MAINTENANCE_ACTIONS.items():
        g.add_node(nid("action", a), "MaintenanceAction", name=label, key=a)
    for c, info in ROOT_CAUSES.items():
        g.add_node(nid("cause", c), "RootCause", name=info["label"], key=c, component=info["component"])
        for f in info["failures"]:
            g.add_edge(nid("failure", f), "CAUSED_BY", nid("cause", c))
        for a in info["actions"]:
            g.add_edge(nid("cause", c), "ADDRESSED_BY", nid("action", a))
    for code, info in ERROR_CODES.items():
        g.add_node(nid("code", code), "ErrorCode", name=f"{code} {info['description']}", key=code)
        if info["symptom"]:
            g.add_edge(nid("code", code), "INDICATES", nid("symptom", info["symptom"]))
        for c in info["indicates"]:
            g.add_edge(nid("code", code), "SUGGESTS", nid("cause", c))


def add_machine(g: GraphStore, machine_id: str, name: str, machine_type: str) -> None:
    g.add_node(nid("machine", machine_id), "Machine", name=f"{machine_id} {name}", key=machine_id, machine_type=machine_type)
    for comp, sensors in MACHINE_TYPES.get(machine_type, MACHINE_TYPES["generic"]).items():
        cid = nid("component", machine_id, comp)
        g.add_node(cid, "Component", name=comp, key=comp, machine_id=machine_id)
        g.add_edge(nid("machine", machine_id), "HAS_COMPONENT", cid)
        for s in sensors:
            sid = nid("sensor", machine_id, s)
            g.add_node(sid, "Sensor", name=f"{s} ({SENSOR_UNITS[s]})", key=s, machine_id=machine_id)
            g.add_edge(cid, "HAS_SENSOR", sid)
            for sym, sensor in SYMPTOM_SENSOR.items():
                if sensor == s or sym == "implausible_reading":
                    g.add_edge(sid, "DETECTS", nid("symptom", sym))
        # causes located in this component type
        for c, info in ROOT_CAUSES.items():
            if info["component"] == comp:
                g.add_edge(nid("cause", c), "INVOLVES", cid)


def add_documents(g: GraphStore) -> None:
    for d in db.rows("SELECT name, doc_type, mentioned_causes FROM documents"):
        did = nid("doc", d["name"])
        g.add_node(did, "Document", name=d["name"], key=d["name"], doc_type=d["doc_type"])
        for c in json.loads(d["mentioned_causes"]):
            if c in ROOT_CAUSES:
                g.add_edge(did, "MENTIONS", nid("cause", c))


def add_reviewed_incidents(g: GraphStore) -> None:
    """Incidents with human feedback become part of the graph (institutional memory)."""
    for r in db.rows(
        "SELECT f.incident_id, f.verdict, f.suggested_cause, f.actual_cause, i.machine_id, i.title "
        "FROM feedback f JOIN incidents i ON i.id = f.incident_id ORDER BY f.id"
    ):
        iid = nid("incident", str(r["incident_id"]))
        g.add_node(iid, "Incident", name=f"Incident #{r['incident_id']}", key=str(r["incident_id"]), title=r["title"])
        if g.node(nid("machine", r["machine_id"])):
            g.add_edge(nid("machine", r["machine_id"]), "HAD_INCIDENT", iid)
        if r["actual_cause"] in ROOT_CAUSES:
            g.add_edge(iid, "CONFIRMED_AS", nid("cause", r["actual_cause"]), reviewed=True)
        if r["verdict"] == "rejected" and r["suggested_cause"] in ROOT_CAUSES:
            g.add_edge(iid, "RULED_OUT", nid("cause", r["suggested_cause"]), reviewed=True)


def build_graph(g: GraphStore) -> GraphStore:
    g.clear()
    build_knowledge_layer(g)
    for m in db.rows("SELECT machine_id, name, machine_type FROM machines ORDER BY machine_id"):
        add_machine(g, m["machine_id"], m["name"], m["machine_type"])
    add_documents(g)
    add_reviewed_incidents(g)
    log.info("Knowledge graph built (%s): %s", g.backend, {k: v for k, v in g.stats().items() if k in ("nodes", "edges")})
    return g


_GRAPH: GraphStore | None = None


def make_store() -> GraphStore:
    s = get_settings()
    if s.graph_backend.lower() == "neo4j":
        try:
            from causaltrace.graph.neo4j_store import Neo4jGraphStore

            return Neo4jGraphStore(s.neo4j_uri, s.neo4j_user, s.neo4j_password)
        except Exception as exc:  # driver missing, bad URI, server down...
            log.warning("Neo4j unavailable (%s); falling back to NetworkX.", exc)
    return NetworkXGraphStore()


def get_graph() -> GraphStore:
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph(make_store())
    return _GRAPH


def rebuild_graph() -> GraphStore:
    global _GRAPH
    _GRAPH = build_graph(_GRAPH or make_store())
    return _GRAPH


__all__ = ["get_graph", "rebuild_graph", "build_graph", "nid", "cause_label"]
