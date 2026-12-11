"""The HTTP API, with a real local Qdrant and fake embeddings / LLM."""

import pytest
from fastapi.testclient import TestClient

from conftest import DEMO

QUESTION = "What could be affected if I modify calculateTotal()?"


@pytest.fixture
def client(monkeypatch):
    from qdrant_client import QdrantClient

    import indexer
    import main

    monkeypatch.setattr(indexer, "_client", QdrantClient(":memory:"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    return TestClient(main.app)


@pytest.fixture
def indexed(client):
    r = client.post("/index", json={"project_id": "p1", "project_path": str(DEMO)})
    assert r.status_code == 200, r.text
    return client


def test_index_builds_graph_and_vectors(client):
    body = client.post("/index", json={"project_id": "p1", "project_path": str(DEMO)}).json()
    assert body["indexed"] > 20 and body["entities"] > 20 and body["dependencies"] > 20
    assert body["warnings"] == []


def test_index_rejects_bad_input(client):
    assert client.post("/index", json={"project_id": "p"}).status_code == 422
    assert client.post("/index", json={"project_id": "p", "project_path": "/nope"}).status_code == 400


def test_impact_works_without_vectors(client, monkeypatch):
    import indexer

    def fail(chunks):
        raise RuntimeError("model could not be downloaded")
    monkeypatch.setattr(indexer, "index_chunks", fail)
    body = client.post("/index", json={"project_id": "p1", "project_path": str(DEMO)}).json()
    assert body["indexed"] == 0 and "model could not be downloaded" in body["warnings"][0]
    r = client.post("/impact", json={"project_id": "p1", "question": QUESTION}).json()
    assert r["status"] == "ok" and r["summary"]["direct"] == 3


def test_pick_an_entity_then_analyse_it(indexed):
    entity = indexed.get("/projects/p1/entities", params={"q": "calculateTotal"}).json()[0]
    r = indexed.post("/impact", json={"project_id": "p1", "entity_id": entity["id"]}).json()
    assert r["status"] == "ok" and len(r["affected"]) == 6


def test_unknown_project(client):
    assert client.post("/impact", json={"project_id": "x", "question": QUESTION}).status_code == 404
    assert client.get("/projects/x/entities").status_code == 404


@pytest.mark.parametrize("path", ["/ask", "/query"])
def test_chat_answers_impact_questions_from_the_graph(indexed, path):
    body = indexed.post(path, json={"project_id": "p1", "question": QUESTION}).json()
    assert "CheckoutService.checkout" in body["answer"]
    assert "will not necessarily break" in body["answer"]
    assert body["sources"][0]["file_path"].endswith("PriceCalculator.java")


def test_chat_without_a_named_function_uses_vector_search(indexed, monkeypatch):
    import retriever

    # The fake embeddings score lower than the real model.
    monkeypatch.setattr(retriever, "DEFAULT_SCORE_THRESHOLD", 0.0)
    body = indexed.post("/ask", json={
        "project_id": "p1", "question": "What is affected if I change how an invoice is generated for a customer?",
    }).json()
    assert "closest match by meaning" in body["answer"]
    assert "generateInvoice" in body["answer"]


def test_ordinary_question_gets_graph_neighbours_as_context(indexed, monkeypatch):
    import main

    seen = {}

    def answer(question, chunks):
        seen["names"] = [c["symbol_name"] for c in chunks]
        return "ok"
    monkeypatch.setattr(main, "generate_answer", answer)
    monkeypatch.setattr(main, "search", lambda **kw: [c for c in [{
        "file_path": "analytics/revenue.py", "symbol_name": "calculate_revenue", "class_name": None,
        "start_line": 8, "end_line": 9, "code": "", "symbol_type": "function"}]])
    assert indexed.post("/ask", json={"project_id": "p1", "question": "Explain revenue"}).status_code == 200
    assert seen["names"][0] == "calculate_revenue"
    assert set(seen["names"][1:]) == {"order_value", "summary"}


def test_delete_removes_graph_and_vectors(indexed):
    from retriever import search

    assert search("p1", "invoice", score_threshold=0.0)
    assert indexed.delete("/projects/p1").status_code == 200
    assert search("p1", "invoice", score_threshold=0.0) == []
    assert indexed.post("/impact", json={"project_id": "p1", "question": QUESTION}).status_code == 404


def test_whole_graph(indexed):
    body = indexed.get("/projects/p1/graph").json()
    ids = {n["id"] for n in body["nodes"]}
    assert {"file", "class", "method"} <= {n["kind"] for n in body["nodes"]}
    assert "code" not in body["nodes"][0]
    assert body["edges"] and all(e["source_id"] in ids and e["target_id"] in ids for e in body["edges"])
    assert indexed.get("/projects/nope/graph").status_code == 404
