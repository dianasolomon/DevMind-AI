"""
run_evaluation.py – Experiments 1 and 2 of the end-semester evaluation.

Experiment 1, retrieval: for each question, is the code needed to answer it in the
context the system builds?
    vector top-5          the mid-sem system: Qdrant similarity search only
    vector top-9          the same, with as much context as the graph version gets
    vector top-5 + graph  the end-sem system: top-5 plus callers and callees from the graph

Experiment 2, change impact: for each function, does the system list the code that
really depends on it (traced by hand, see datasets/*.json)?
    vector baseline       the 5 chunks most similar to the function's code
    graph impact          impact_analyzer.analyze(), ranked by its score

Every dataset is indexed from scratch into a temporary SQLite graph and an in-memory
Qdrant, so the running app and its data are not touched.

Usage (from the repository root):
    .venv/bin/python evaluation/run_evaluation.py              # all datasets
    .venv/bin/python evaluation/run_evaluation.py shop-demo    # one dataset
    .venv/bin/python evaluation/run_evaluation.py --check      # only validate the ground truth
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATASETS = HERE / "datasets"
RESULTS = HERE / "results"
CACHE = HERE / ".cache"          # downloaded repositories (git-ignored)

K = 5
GRAPH_EXTRA = 4                  # chunks related_chunks() adds at most (its default limit)

# Keep the evaluation away from the app's own graph database and vector store.
_tmp = tempfile.TemporaryDirectory(prefix="devmind-eval-")
os.environ["GRAPH_DATABASE_URL"] = f"sqlite:///{_tmp.name}/graph.db"
os.environ["QDRANT_COLLECTION"] = "devmind_eval"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from qdrant_client import QdrantClient  # noqa: E402

import code_parser  # noqa: E402
import graph_store  # noqa: E402
import impact_analyzer  # noqa: E402
import indexer  # noqa: E402
from graph_builder import build_graph  # noqa: E402
from metrics import covered, mean, precision_at, recall_at, reciprocal_rank  # noqa: E402
from retriever import DEFAULT_SCORE_THRESHOLD, search  # noqa: E402

indexer._client = QdrantClient(":memory:")


class GroundTruthError(Exception):
    pass


# ── Preparing a dataset ──────────────────────────────────────────────────────

def project_dir(dataset: dict[str, Any]) -> Path:
    """The code to index: a folder in this repository, or a pinned commit of a git repository."""
    source = dataset["source"]
    if "path" in source:
        return ROOT / source["path"]
    dest = CACHE / dataset["name"]
    commit = source["commit"]
    if not (dest / ".git").exists():
        dest.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "--quiet", str(dest)], check=True)
        subprocess.run(["git", "-C", str(dest), "remote", "add", "origin", source["git"]], check=True)
    head = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head != commit:
        print(f"  downloading {source['git']} at {commit[:10]}...")
        subprocess.run(["git", "-C", str(dest), "fetch", "--quiet", "--depth", "1", "origin", commit], check=True)
        subprocess.run(["git", "-C", str(dest), "checkout", "--quiet", "--detach", "FETCH_HEAD"], check=True)
    return dest


def index(project_id: str, path: Path) -> None:
    """Exactly what POST /index does: the dependency graph, then the vectors."""
    graph_store.save_graph(project_id, build_graph(path))
    indexer.index_chunks(code_parser.index_project(path, project_id))


def resolver(project_id: str):
    """
    Turns a ground-truth name into the graph entity it means (only to find its file and
    lines; the graph never decides what is relevant).
        "Class.method"           a unique method or function name
        "Owner.getPet(Integer)"  one overload, by parameter types
        "analytics/cli.py"       a file's top-level code
    """
    nodes = graph_store.project_graph(project_id)["nodes"]

    def find(spec: str) -> dict[str, Any]:
        if "(" in spec:
            hits = [n for n in nodes if n["id"].endswith("::" + spec)]
        elif spec.endswith((".py", ".java")):
            hits = [n for n in nodes if n["kind"] == "file" and (n["id"] == spec or n["id"].endswith("/" + spec))]
        else:
            hits = [n for n in nodes if n["kind"] != "file" and n["qualified_name"] == spec]
        if len(hits) != 1:
            options = ", ".join(n["id"].split("::")[-1] for n in hits[:6])
            raise GroundTruthError(f"{spec!r} matches {len(hits)} entities{': ' + options if hits else ''}")
        return hits[0]

    return find


# ── Experiment 1: retrieval ──────────────────────────────────────────────────

def chunk_covers(chunk: dict[str, Any], entity: dict[str, Any]) -> bool:
    """A chunk contains the entity's code (a class chunk contains all of its methods)."""
    return (chunk["file_path"] == entity["file_path"]
            and chunk["start_line"] <= entity["start_line"] and chunk["end_line"] >= entity["end_line"])


def label(chunk: dict[str, Any]) -> str:
    name = f"{chunk['class_name']}.{chunk['symbol_name']}" if chunk.get("class_name") and \
        chunk["class_name"] != chunk["symbol_name"] else chunk["symbol_name"]
    return f"{name} ({chunk['file_path']}:{chunk['start_line']})"


def retrieval(project_id: str, item: dict[str, Any], find, threshold: float) -> dict[str, Any]:
    truth = {spec: find(spec) for spec in item["relevant"]}
    rel = lambda chunk: {s for s, e in truth.items() if chunk_covers(chunk, e)}  # noqa: E731
    wanted = set(truth)

    top5 = search(project_id, item["question"], k=K, score_threshold=threshold)
    top9 = search(project_id, item["question"], k=K + GRAPH_EXTRA, score_threshold=threshold)
    graph = top5 + impact_analyzer.related_chunks(project_id, top5, limit=GRAPH_EXTRA)

    def run(ranked: list[dict]) -> dict[str, Any]:
        return {
            "context": len(ranked),
            "precision_at_5": precision_at(ranked, rel, K),
            "recall_at_5": recall_at(ranked, rel, wanted, K),
            "mrr": reciprocal_rank(ranked, rel),
            "precision": precision_at(ranked, rel),
            "recall": recall_at(ranked, rel, wanted),
            "retrieved": [{"chunk": label(c), "score": round(c["score"], 3), "covers": sorted(rel(c))} for c in ranked],
        }

    out = {"question": item["question"], "relevant": item["relevant"],
           "vector_top5": run(top5), "vector_top9": run(top9), "graph": run(graph)}
    out["found_only_with_graph"] = sorted(covered(graph, rel) - covered(top5, rel))
    return out


# ── Experiment 2: change impact ──────────────────────────────────────────────

def impact(project_id: str, item: dict[str, Any], find) -> dict[str, Any]:
    target = find(item["target"])
    target = graph_store.get_entities(project_id, [target["id"]])[target["id"]]   # with its code
    truth = {find(spec)["id"]: spec for spec in item["affected"]}
    wanted = set(truth.values())

    # The graph: everything analyze() reports, best first.
    result = impact_analyzer.analyze(project_id, target, max_depth=impact_analyzer.MAX_DEPTH)
    graph = result["affected"]
    graph_rel = lambda a: {truth[a["id"]]} if a["id"] in truth else set()  # noqa: E731

    # Without a graph: the code most similar to the function, apart from the function itself.
    similar = [c for c in search(project_id, target["code"], k=K + 1, score_threshold=0.0)
               if not (c["file_path"] == target["file_path"] and c["start_line"] == target["start_line"])][:K]
    entity_of = {id(c): impact_analyzer.entity_for_chunk(project_id, c) for c in similar}
    vector_rel = lambda c: {truth[e["id"]]} if (e := entity_of[id(c)]) and e["id"] in truth else set()  # noqa: E731

    def run(ranked: list, rel, names) -> dict[str, Any]:
        return {
            "listed": len(ranked),
            "precision_at_5": precision_at(ranked, rel, K),
            "recall_at_5": recall_at(ranked, rel, wanted, K),
            "mrr": reciprocal_rank(ranked, rel),
            "precision": precision_at(ranked, rel),
            "recall": recall_at(ranked, rel, wanted),
            "ranked": [{"entity": names(r), "relevant": bool(rel(r))} for r in ranked],
        }

    return {
        "target": item["target"], "affected": item["affected"],
        "vector": run(similar, vector_rel, label),
        "graph": run(graph, graph_rel, lambda a: f"{a['qualified_name']} ({a['file_path']}:{a['start_line']})"),
        "missed_by_graph": sorted(wanted - covered(graph, graph_rel)),
    }


# ── Reporting ────────────────────────────────────────────────────────────────

def averages(rows: list[dict], method: str, keys: list[str]) -> dict[str, float]:
    return {k: mean(r[method][k] for r in rows) for k in keys}


RETRIEVAL_KEYS = ["context", "precision_at_5", "recall_at_5", "mrr", "precision", "recall"]
IMPACT_KEYS = ["listed", "precision_at_5", "recall_at_5", "mrr", "precision", "recall"]


def report(results: list[dict], threshold: float) -> str:
    lines = [
        "# DevMind AI – evaluation results",
        "",
        f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC by `evaluation/run_evaluation.py`. "
        f"Similarity threshold {threshold}, K = {K}.",
        "",
        "## Experiment 1 – Retrieval: vector-only vs. graph-augmented",
        "",
        "Precision, recall and MRR of the code put in the LLM's context. *Context* is the average number of",
        "chunks; *P* and *R* are measured over the whole context. The graph version keeps the vector",
        "top-5 in front, so @5 it only differs when the similarity threshold left fewer than 5 chunks",
        "and graph chunks fill the free places. Its gain shows in *R*, the recall of the whole context.",
        "",
        "| Dataset | Questions | Method | Context | P@5 | R@5 | MRR | P | R |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    names = {"vector_top5": "vector top-5 (mid-sem)", "vector_top9": "vector top-9 (same budget)",
             "graph": "vector top-5 + graph (end-sem)"}
    every = [q for r in results for q in r["retrieval"]]
    for title, rows in [(r["name"], r["retrieval"]) for r in results] + [("**All**", every)]:
        for method, name in names.items():
            a = averages(rows, method, RETRIEVAL_KEYS)
            lines.append(f"| {title} | {len(rows)} | {name} | {a['context']:.1f} | {a['precision_at_5']:.2f} | "
                         f"{a['recall_at_5']:.2f} | {a['mrr']:.2f} | {a['precision']:.2f} | {a['recall']:.2f} |")
    lines += [
        "",
        "## Experiment 2 – Change impact analysis",
        "",
        "Ranked list of affected code vs. the dependents traced by hand. *Listed* is the average list",
        "length; *P* and *R* are over the whole list (the vector baseline always lists 5). Many functions",
        "have fewer than 5 real dependents, so *Best P@5* is the highest P@5 any method could reach.",
        "",
        "| Dataset | Targets | Method | Listed | P@5 (Best P@5) | R@5 | MRR | P | R |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    every = [t for r in results for t in r["impact"]]
    for title, rows in [(r["name"], r["impact"]) for r in results] + [("**All**", every)]:
        for method, name in {"vector": "vector similarity (no graph)", "graph": "graph impact analysis"}.items():
            a = averages(rows, method, IMPACT_KEYS)
            best = mean(min(len(t["affected"]), K) / K for t in rows)
            lines.append(f"| {title} | {len(rows)} | {name} | {a['listed']:.1f} | {a['precision_at_5']:.2f} ({best:.2f}) | "
                         f"{a['recall_at_5']:.2f} | {a['mrr']:.2f} | {a['precision']:.2f} | {a['recall']:.2f} |")

    lines += ["", "## Where the graph helped or missed", ""]
    for r in results:
        lines.append(f"### {r['name']}")
        lines.append("")
        for q in r["retrieval"]:
            if q["found_only_with_graph"]:
                lines.append(f"- Retrieval, *{q['question']}*: the graph added {', '.join(q['found_only_with_graph'])}")
        for t in r["impact"]:
            if t["missed_by_graph"]:
                lines.append(f"- Impact of `{t['target']}`: not listed: {', '.join(t['missed_by_graph'])}")
            wrong = [x["entity"] for x in t["graph"]["ranked"] if not x["relevant"]]
            if wrong:
                lines.append(f"- Impact of `{t['target']}`: listed but not in the ground truth: {', '.join(wrong)}")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("datasets", nargs="*", help="dataset names (default: all in evaluation/datasets)")
    parser.add_argument("--threshold", type=float, default=DEFAULT_SCORE_THRESHOLD,
                        help=f"similarity threshold for retrieval (default {DEFAULT_SCORE_THRESHOLD}, as in the app)")
    parser.add_argument("--check", action="store_true", help="only check that every ground-truth name exists")
    args = parser.parse_args()

    files = sorted(DATASETS.glob("*.json"))
    if args.datasets:
        files = [DATASETS / f"{name}.json" for name in args.datasets]
    results, problems = [], []
    for file in files:
        dataset = json.loads(file.read_text())
        name = dataset["name"]
        print(f"{name}: indexing...")
        project_id = f"eval-{name}"
        index(project_id, project_dir(dataset))
        find = resolver(project_id)
        for spec in {s for q in dataset["retrieval"] for s in q["relevant"]} | \
                {s for t in dataset["impact"] for s in [t["target"], *t["affected"]]}:
            try:
                find(spec)
            except GroundTruthError as e:
                problems.append(f"{name}: {e}")
        if problems or args.check:
            continue
        print(f"{name}: {len(dataset['retrieval'])} questions, {len(dataset['impact'])} impact targets")
        results.append({
            "name": name,
            "retrieval": [retrieval(project_id, q, find, args.threshold) for q in dataset["retrieval"]],
            "impact": [impact(project_id, t, find) for t in dataset["impact"]],
        })

    if problems:
        print("\nGround truth problems:\n  " + "\n  ".join(sorted(problems)))
        return 1
    if args.check:
        print("Ground truth OK: every name matches exactly one function, class or file.")
        return 0

    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "results.json").write_text(json.dumps(results, indent=2))
    text = report(results, args.threshold)
    (RESULTS / "results.md").write_text(text + "\n")
    print("\n" + text.split("\n## Where")[0])
    print(f"Details: {RESULTS / 'results.md'} and results.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
