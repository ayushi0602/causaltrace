import pytest

from causaltrace import db
from causaltrace.graph.builder import build_graph, build_knowledge_layer, add_machine, nid
from causaltrace.graph.networkx_store import NetworkXGraphStore
from causaltrace.graph.queries import candidate_causes, machine_components, neighbourhood, subgraph
from causaltrace.knowledge import ROOT_CAUSES


@pytest.fixture()
def g():
    store = NetworkXGraphStore()
    build_knowledge_layer(store)
    add_machine(store, "P-101", "Centrifugal Pump A", "centrifugal_pump")
    add_machine(store, "C-201", "Screw Air Compressor", "air_compressor")
    return store


def test_required_relationships_exist(g):
    rels = g.stats()["relationship_types"]
    for r in ("HAS_COMPONENT", "HAS_SENSOR", "DETECTS", "ASSOCIATED_WITH", "CAUSED_BY", "ADDRESSED_BY"):
        assert rels.get(r, 0) > 0, r
    # every root cause is reachable from at least one failure and has an action
    for c in ROOT_CAUSES:
        assert g.in_edges(nid("cause", c), "CAUSED_BY")
        assert g.out_edges(nid("cause", c), "ADDRESSED_BY")


def test_edges_require_existing_nodes(g):
    with pytest.raises(KeyError):
        g.add_edge("symptom:high_temperature", "ASSOCIATED_WITH", "failure:does_not_exist")


def test_candidate_causes_from_symptoms_and_codes(g):
    res = candidate_causes(g, ["high_temperature"], ["E520"], machine_id="P-101")
    by = {r["cause"]: r for r in res}
    assert "cooling_failure" in by and "lubrication_deficiency" in by
    cf = by["cooling_failure"]
    assert any("E520" in p for p in cf["paths"])
    assert any(p.startswith("High temperature") for p in cf["paths"])
    assert cf["components"] == ["Cooling system"]
    assert cf["actions"]
    # pressure causes are not reachable from a temperature symptom
    assert "valve_malfunction" not in by


def test_machine_components_and_subgraph(g):
    comps = {c["component"]: c["sensors"] for c in machine_components(g, "P-101")}
    assert "Bearing assembly" in comps and comps["Bearing assembly"] == ["vibration (mm/s)"]
    sg = subgraph(g, machine_id="P-101")
    machine_nodes = [n for n in sg["nodes"] if n["label"] == "Machine"]
    assert [n["key"] for n in machine_nodes] == ["P-101"]
    ids = {n["id"] for n in sg["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in sg["edges"])
    nb = neighbourhood(g, "cause:bearing_wear")
    assert any(o["rel"] == "ADDRESSED_BY" for o in nb["outgoing"])


def test_build_from_database_includes_machines_and_documents(loaded_db):
    store = build_graph(NetworkXGraphStore())
    st = store.stats()
    assert st["node_types"]["Machine"] >= 5
    assert st["node_types"]["Document"] >= 9
    assert st["relationship_types"]["MENTIONS"] > 0
