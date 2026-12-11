"""
graph_store.py – Saves and queries the code graph in a relational database.

Uses SQLite by default (no setup) and PostgreSQL when GRAPH_DATABASE_URL is set:
    GRAPH_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/devmind

Tables
    graph_projects  one row per indexed project
    graph_nodes     files, classes, functions, methods (with their source lines)
    graph_edges     "source depends on target", with line numbers and confidence

Impact analysis reads edges backwards (who points at this node?), so
graph_edges is indexed on (project_id, target_id).
"""

from __future__ import annotations

import os
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Iterable

from dotenv import load_dotenv
from sqlalchemy import (
    JSON, Boolean, Column, DateTime, Float, Index, Integer, MetaData, Table, Text,
    create_engine, delete, func, insert, or_, select,
)
from sqlalchemy.engine import Engine

from graph_builder import CodeGraph

load_dotenv()

metadata = MetaData()

projects = Table(
    "graph_projects", metadata,
    Column("project_id", Text, primary_key=True),
    Column("node_count", Integer, nullable=False),
    Column("edge_count", Integer, nullable=False),
    Column("warnings", JSON, nullable=False),
    Column("indexed_at", DateTime(timezone=True), nullable=False),
)

nodes = Table(
    "graph_nodes", metadata,
    Column("project_id", Text, primary_key=True),
    Column("id", Text, primary_key=True),
    Column("kind", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("qualified_name", Text, nullable=False),
    Column("class_name", Text),
    Column("file_path", Text, nullable=False),
    Column("language", Text, nullable=False),
    Column("start_line", Integer, nullable=False),
    Column("end_line", Integer, nullable=False),
    Column("signature", Text, nullable=False),
    Column("code", Text, nullable=False),
    Column("is_test", Boolean, nullable=False),
    Column("parent_id", Text),
    Index("ix_graph_nodes_name", "project_id", "name"),
    Index("ix_graph_nodes_file", "project_id", "file_path"),
)

edges = Table(
    "graph_edges", metadata,
    Column("project_id", Text, primary_key=True),
    Column("source_id", Text, primary_key=True),
    Column("target_id", Text, primary_key=True),
    Column("kind", Text, primary_key=True),
    Column("confidence", Float, nullable=False),
    Column("lines", JSON, nullable=False),
    Column("reason", Text, nullable=False),
    Index("ix_graph_edges_target", "project_id", "target_id"),
)

_BATCH = 500        # SQLite limits how many values one query may carry

_engine: Engine | None = None


def get_engine() -> Engine:
    """Return the shared engine, creating the tables on first use."""
    global _engine
    if _engine is None:
        default = "sqlite:///" + os.path.join(os.path.dirname(os.path.abspath(__file__)), "devmind_graph.db")
        url = os.getenv("GRAPH_DATABASE_URL", "").strip() or default
        engine = create_engine(url, pool_pre_ping=True)
        metadata.create_all(engine)
        _engine = engine
    return _engine


def _batches(items: Iterable[Any]) -> Iterable[list[Any]]:
    items = list(items)
    for i in range(0, len(items), _BATCH):
        yield items[i:i + _BATCH]


# ── Writing ──────────────────────────────────────────────────────────────────

def save_graph(project_id: str, graph: CodeGraph) -> None:
    """Replace the stored graph of a project. All or nothing."""
    with get_engine().begin() as conn:
        _delete(conn, project_id)
        conn.execute(insert(projects).values(
            project_id=project_id, node_count=len(graph.entities), edge_count=len(graph.edges),
            warnings=graph.warnings, indexed_at=datetime.now(timezone.utc),
        ))
        for batch in _batches(graph.entities):
            conn.execute(insert(nodes), [{"project_id": project_id, **asdict(e)} for e in batch])
        for batch in _batches(graph.edges):
            conn.execute(insert(edges), [{"project_id": project_id, **asdict(e)} for e in batch])


def delete_graph(project_id: str) -> None:
    with get_engine().begin() as conn:
        _delete(conn, project_id)


def _delete(conn: Any, project_id: str) -> None:
    for table in (edges, nodes, projects):
        conn.execute(delete(table).where(table.c.project_id == project_id))


# ── Reading ──────────────────────────────────────────────────────────────────

def _rows(statement: Any) -> list[dict[str, Any]]:
    with get_engine().connect() as conn:
        return [dict(r) for r in conn.execute(statement).mappings()]


def get_project(project_id: str) -> dict[str, Any] | None:
    found = _rows(select(projects).where(projects.c.project_id == project_id))
    return found[0] if found else None


def get_entities(project_id: str, ids: Iterable[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for batch in _batches(ids):
        for row in _rows(select(nodes).where(nodes.c.project_id == project_id, nodes.c.id.in_(batch))):
            out[row["id"]] = row
    return out


def find_by_name(project_id: str, names: Iterable[str]) -> list[dict[str, Any]]:
    """Entities whose name matches exactly (case-sensitive)."""
    out: list[dict[str, Any]] = []
    for batch in _batches(set(names)):
        out += _rows(select(nodes).where(nodes.c.project_id == project_id, nodes.c.name.in_(batch))
                     .order_by(nodes.c.file_path, nodes.c.start_line))
    return out


def search_entities(project_id: str, query: str = "", limit: int = 50) -> list[dict[str, Any]]:
    """Case-insensitive "contains" search, best matches first. Used by the symbol picker."""
    q = query.strip().removesuffix("()").lower()
    name, qualified = func.lower(nodes.c.name), func.lower(nodes.c.qualified_name)
    statement = select(nodes).where(nodes.c.project_id == project_id, nodes.c.kind != "file")
    if q:
        statement = statement.where(or_(
            qualified.contains(q, autoescape=True),
            func.lower(nodes.c.file_path).contains(q, autoescape=True),
        )).order_by(
            (name == q).desc(), name.startswith(q, autoescape=True).desc(),
            name.contains(q, autoescape=True).desc(),
        )
    return _rows(statement.order_by(
        nodes.c.is_test, nodes.c.file_path, nodes.c.start_line).limit(limit))


def descendants(project_id: str, entity_id: str) -> dict[str, dict[str, Any]]:
    """Everything defined inside a class or file."""
    found: dict[str, dict[str, Any]] = {}
    frontier = [entity_id]
    while frontier:
        children: list[dict[str, Any]] = []
        for batch in _batches(frontier):
            children += _rows(select(nodes).where(
                nodes.c.project_id == project_id, nodes.c.parent_id.in_(batch)))
        frontier = [c["id"] for c in children if c["id"] not in found]
        found.update({c["id"]: c for c in children})
    return found


def edges_into(project_id: str, target_ids: Iterable[str], kinds: Iterable[str]) -> list[dict[str, Any]]:
    """Edges pointing at these entities, i.e. who depends on them."""
    return _edges(project_id, edges.c.target_id, target_ids, kinds)


def edges_out_of(project_id: str, source_ids: Iterable[str], kinds: Iterable[str]) -> list[dict[str, Any]]:
    """Edges leaving these entities, i.e. what they depend on."""
    return _edges(project_id, edges.c.source_id, source_ids, kinds)


def _edges(project_id: str, column: Any, ids: Iterable[str], kinds: Iterable[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    kinds = list(kinds)
    for batch in _batches(ids):
        out += _rows(select(edges).where(
            edges.c.project_id == project_id, column.in_(batch), edges.c.kind.in_(kinds),
        ).order_by(edges.c.source_id, edges.c.target_id, edges.c.kind))
    return out


def count_dependents(project_id: str, ids: Iterable[str], kinds: Iterable[str]) -> dict[str, int]:
    """How many different entities depend directly on each of these."""
    out: dict[str, int] = {}
    kinds = list(kinds)
    for batch in _batches(ids):
        for row in _rows(select(
            edges.c.target_id, func.count(func.distinct(edges.c.source_id)).label("n"),
        ).where(
            edges.c.project_id == project_id, edges.c.target_id.in_(batch), edges.c.kind.in_(kinds),
        ).group_by(edges.c.target_id)):
            out[row["target_id"]] = row["n"]
    return out


def project_graph(project_id: str) -> dict[str, list[dict[str, Any]]]:
    """Every node (without its code) and every edge of a project, for drawing the whole graph."""
    columns = [c for c in nodes.c if c.name not in ("project_id", "code")]
    return {
        "nodes": _rows(select(*columns).where(nodes.c.project_id == project_id)
                       .order_by(nodes.c.file_path, nodes.c.start_line)),
        "edges": _rows(select(edges.c.source_id, edges.c.target_id, edges.c.kind, edges.c.confidence, edges.c.lines)
                       .where(edges.c.project_id == project_id)
                       .order_by(edges.c.source_id, edges.c.target_id, edges.c.kind)),
    }
