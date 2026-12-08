from causaltrace.rag.retriever import build_query, retrieve_evidence
from causaltrace.rag.store import chunk_text, get_store


def test_chunking_respects_size():
    text = "Paragraph one about coolant flow.\n\n" + ("Bearing wear raises vibration. " * 60)
    chunks = chunk_text(text)
    assert len(chunks) > 1 and all(len(c) <= 600 for c in chunks)


def test_sample_documents_indexed(loaded_db):
    docs = loaded_db.rows("SELECT name, chunks, mentioned_causes FROM documents WHERE is_sample=1")
    assert len(docs) == 9 and all(d["chunks"] > 0 for d in docs)
    assert len(get_store()) >= sum(d["chunks"] for d in docs)


def test_query_includes_symptoms_and_code_descriptions():
    q = build_query(["high_temperature"], ["E520"], "centrifugal_pump")
    assert "centrifugal pump" in q and "high temperature" in q and "coolant flow low" in q


def test_retrieval_returns_scored_passages_supporting_the_right_cause(loaded_db):
    res = retrieve_evidence(["high_temperature"], ["E520", "E101"], "centrifugal_pump", k=5)
    passages = res["passages"]
    assert len(passages) == 5
    assert all({"document", "text", "score", "supports"} <= set(p) for p in passages)
    assert passages[0]["score"] >= passages[-1]["score"]
    assert any("cooling_failure" in p["supports"] for p in passages[:3])


def test_retrieval_for_pressure_fluctuation(loaded_db):
    res = retrieve_evidence(["pressure_fluctuation"], ["E310"], "centrifugal_pump",
                            candidate_causes=["valve_malfunction", "seal_leakage"], k=5)
    assert any("valve_malfunction" in p["supports"] for p in res["passages"][:3])
    # supports is restricted to the candidate causes
    assert all(set(p["supports"]) <= {"valve_malfunction", "seal_leakage"} for p in res["passages"])


def test_remove_document(loaded_db):
    store = get_store()
    n = len(store)
    store.add_document("tmp_note.txt", "Temporary note about seal leakage and gasket failure on the press. " * 3, "note")
    assert len(store) > n
    store.remove_document("tmp_note.txt")
    assert len(store) == n
