"""
Shared fixtures. Tests run offline: the embedding model and the LLM are replaced
by small fakes, and every test gets its own SQLite graph database (or the one in
TEST_GRAPH_DATABASE_URL, to run the same tests against PostgreSQL).
"""

import os
import re
import sys
import types
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DEMO = ROOT / "demo" / "shop-demo"


def _fake_embed(texts):
    """Bag-of-words vectors: texts that share words are similar."""
    vectors = []
    for text in texts:
        v = [0.001] * 384
        for word in re.findall(r"[a-z]+", re.sub(r"([A-Z])", r" \1", text).lower()):
            v[zlib.crc32(word.encode()) % 384] += 1.0
        vectors.append(v)
    return vectors


fake_embeddings = types.ModuleType("embeddings")
fake_embeddings.embed_texts = _fake_embed
sys.modules["embeddings"] = fake_embeddings


@pytest.fixture(autouse=True)
def graph_db(tmp_path, monkeypatch):
    import graph_store

    url = os.getenv("TEST_GRAPH_DATABASE_URL") or f"sqlite:///{tmp_path / 'graph.db'}"
    monkeypatch.setenv("GRAPH_DATABASE_URL", url)
    monkeypatch.setattr(graph_store, "_engine", None)
    graph_store.metadata.drop_all(graph_store.get_engine())
    graph_store.metadata.create_all(graph_store.get_engine())
    yield
    graph_store.get_engine().dispose()


@pytest.fixture
def demo():
    """The demo shop, stored as project "demo"."""
    import graph_store
    from graph_builder import build_graph

    graph_store.save_graph("demo", build_graph(DEMO))
    return "demo"


@pytest.fixture
def dependents(tmp_path):
    """dependents({path: code}, "Cart.total") -> {qualified name: (kind, confidence)}"""
    from graph_builder import build_graph

    def run(files, target, kinds=("CALLS", "REFERENCES", "INSTANTIATES", "OVERRIDES", "INHERITS")):
        root = tmp_path / "project"
        for path, code in files.items():
            file = root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(code, encoding="utf-8")
        graph = build_graph(root)
        names = {e.id: e.qualified_name for e in graph.entities}
        assert target in names.values(), f"{target} not found in {sorted(names.values())}"
        return {names[e.source_id]: (e.kind, e.confidence) for e in graph.edges
                if names[e.target_id] == target and e.kind in kinds}
    return run
