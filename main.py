"""
main.py – FastAPI entry-point for the DevMind AI service.

Currently exposes:
  GET  /health  → liveness check
  POST /index   → parse a project, store its dependency graph and its vectors
  POST /search  → temporary endpoint to test retrieval
  POST /ask     → RAG answer generation with source citations (alias: /query)
  POST /impact  → what could be affected by changing a function, class or file
  GET  /projects/{id}/entities → search functions and classes by name
  DELETE /projects/{id}        → remove a project's graph and vectors
"""

import os
import re
import logging
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from dotenv import load_dotenv

import code_parser
import graph_store
import impact_analyzer
import indexer
from graph_builder import build_graph
from indexer import index_project
from retriever import search
from llm import complete, generate_answer, is_configured, LLMConfigError, LLMError

logger = logging.getLogger("devmind.api")

# ── Load .env into os.environ ────────────────────────────────────────────────
load_dotenv()

# ── App instance ─────────────────────────────────────────────────────────────
app = FastAPI(
    title="DevMind AI Service",
    description="RAG backend – embeds code chunks, stores them in Qdrant, "
                "and answers developer questions with cited sources.",
    version="0.1.0",
)


# ── Request / Response schemas ───────────────────────────────────────────────
class AskRequest(BaseModel):
    """Body for POST /ask."""
    question: str            # the developer's question
    project_id: str          # scope the search to one project


class IndexRequest(BaseModel):
    """Body for POST /index."""
    project_id: str                  # which project to index
    project_path: str | None = None  # extracted project directory (sent by Spring Boot)
    chunks_path: str | None = None   # or: JSON file with already-parsed chunks (vectors only)

    @model_validator(mode="after")
    def _one_source(self):
        if bool(self.project_path) == bool(self.chunks_path):
            raise ValueError("Provide either project_path or chunks_path")
        return self


class IndexResponse(BaseModel):
    """Response for POST /index."""
    indexed: int             # number of chunks that were indexed
    entities: int = 0        # graph nodes
    dependencies: int = 0    # graph edges
    warnings: list[str] = []


class SearchRequest(BaseModel):
    """Body for temporary POST /search."""
    project_id: str                 # scope search to one project
    question: str                   # user query
    k: int = 3                      # number of results to retrieve
    score_threshold: float | None = None  # optional similarity threshold override


class Source(BaseModel):
    """A single source reference returned alongside the answer."""
    file_path: str
    start_line: int
    end_line: int


class AskResponse(BaseModel):
    """Response for POST /ask."""
    answer: str
    sources: list[Source]


class ImpactRequest(BaseModel):
    """Body for POST /impact. Give an entity_id, or a question / symbol name."""
    project_id: str
    entity_id: str | None = None        # exact choice, from /projects/{id}/entities
    question: str = ""                  # "What breaks if I change calculateTotal()?"
    file_path: str | None = None        # narrows down a name defined in several files
    max_depth: int = Field(default=impact_analyzer.DEFAULT_DEPTH, ge=1, le=impact_analyzer.MAX_DEPTH)

    @model_validator(mode="after")
    def _has_target(self):
        if not self.entity_id and not self.question.strip():
            raise ValueError("Provide entity_id or question")
        return self


# Stopwords to ignore when analyzing code identifier overlap
_STOP_WORDS = {
    "public", "private", "protected", "class", "def", "return", "import", "from",
    "true", "false", "none", "null", "string", "int", "boolean", "void", "self",
    "this", "function", "const", "var", "let", "the", "and", "for", "with", "that"
}


def filter_supporting_sources(answer: str, chunks: list[dict]) -> list[Source]:
    """
    Select sources from retrieved chunks that genuinely support the generated answer.

    A chunk is considered supporting if:
    1. Its file path or base name is referenced in the answer.
    2. Its symbol name or class name is referenced in the answer.
    3. Multiple distinctive code identifiers from the snippet appear in the answer.

    If the answer is a high-level paraphrase without verbatim tokens,
    the highest-scoring chunk from the retrieved context is preserved to guarantee attribution.
    """
    if not chunks:
        return []

    answer_lower = answer.lower()
    supporting_sources: list[Source] = []
    seen_sources = set()

    for chunk in chunks:
        is_supported = False
        file_path = chunk.get("file_path", "")
        base_name = os.path.basename(file_path)
        symbol_name = chunk.get("symbol_name") or ""
        class_name = chunk.get("class_name") or ""
        code = chunk.get("code") or ""

        # 1. Mention of file path or file base name
        if file_path and file_path.lower() in answer_lower:
            is_supported = True
        elif base_name and len(base_name) > 3 and base_name.lower() in answer_lower:
            is_supported = True

        # 2. Mention of symbol or class name
        if not is_supported and symbol_name and len(symbol_name) >= 3:
            if symbol_name.lower() in answer_lower:
                is_supported = True
        if not is_supported and class_name and len(class_name) >= 3:
            if class_name.lower() in answer_lower:
                is_supported = True

        # 3. Substantive code token overlap (handles paraphrasing without verbatim names)
        if not is_supported and code:
            tokens = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]{3,}", code))
            tokens = {t.lower() for t in tokens if t.lower() not in _STOP_WORDS}
            matches = sum(1 for t in tokens if t in answer_lower)
            if matches >= 2:
                is_supported = True

        if is_supported:
            key = (chunk["file_path"], chunk["start_line"], chunk["end_line"])
            if key not in seen_sources:
                seen_sources.add(key)
                supporting_sources.append(
                    Source(
                        file_path=chunk["file_path"],
                        start_line=chunk["start_line"],
                        end_line=chunk["end_line"],
                    )
                )

    # Fallback for general paraphrases: retain the top-ranked chunk provided in context
    if not supporting_sources and chunks:
        top_chunk = chunks[0]
        supporting_sources.append(
            Source(
                file_path=top_chunk["file_path"],
                start_line=top_chunk["start_line"],
                end_line=top_chunk["end_line"],
            )
        )

    return supporting_sources


# ── Endpoints ────────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    """Simple liveness probe – returns 200 if the service is up."""
    return {"status": "ok"}


@app.post("/index", response_model=IndexResponse)
async def index(body: IndexRequest):
    """
    Index a project.

    With ``project_path``: parse the code, store its dependency graph, then embed
    the chunks into Qdrant. With ``chunks_path``: only embed chunks from that JSON file.
    """
    if body.chunks_path:
        return IndexResponse(indexed=index_project(body.project_id, body.chunks_path))

    path = Path(body.project_path)
    if not path.is_dir():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Not a directory: {path}")

    graph = build_graph(path)
    graph_store.save_graph(body.project_id, graph)
    warnings = list(graph.warnings)

    # Impact analysis only needs the graph, so it stays available when the
    # embedding model or Qdrant is not.
    count = 0
    try:
        count = indexer.index_chunks(code_parser.index_project(path, body.project_id))
    except Exception as e:
        logger.exception("Vector indexing failed for project %s", body.project_id)
        warnings.append(f"Vector indexing failed, so general chat questions will not work: {e}")

    return IndexResponse(indexed=count, entities=len(graph.entities),
                         dependencies=len(graph.edges), warnings=warnings)


@app.delete("/projects/{project_id}")
async def delete_project(project_id: str):
    """Remove a project's graph and vectors."""
    graph_store.delete_graph(project_id)
    indexer.delete_project(project_id)
    return {"deleted": project_id}


def _require_graph(project_id: str) -> None:
    if graph_store.get_project(project_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "This project has no dependency graph. Upload it again to index it.")


@app.get("/projects/{project_id}/entities")
async def entities(project_id: str, q: str = "", limit: int = Query(default=50, ge=1, le=200)):
    """Functions, methods and classes whose name or file matches ``q``."""
    _require_graph(project_id)
    return [impact_analyzer.brief(e) for e in graph_store.search_entities(project_id, q, limit)]


@app.get("/projects/{project_id}/graph")
async def project_graph(project_id: str):
    """The whole dependency graph: every file, class and function, and every edge between them."""
    _require_graph(project_id)
    return graph_store.project_graph(project_id)


def _run_impact(project_id: str, question: str, guess: bool = True, **target) -> dict:
    return impact_analyzer.run(
        project_id, question=question, llm=complete if is_configured() else None,
        vector_search=(lambda q: search(project_id=project_id, question=q, k=5)) if guess else None,
        **target)


@app.post("/impact")
async def impact(body: ImpactRequest):
    """
    Change impact analysis.

    ``status`` is "ok", "ambiguous" (choose one of ``candidates`` and send its id
    as ``entity_id``) or "not_found".
    """
    _require_graph(body.project_id)
    return _run_impact(body.project_id, body.question, entity_id=body.entity_id,
                       file_path=body.file_path, max_depth=body.max_depth)


def _impact_answer(project_id: str, question: str) -> AskResponse | None:
    """Answer a chat question from the graph, or None if it is not about impact."""
    if not impact_analyzer.is_impact_question(question) or graph_store.get_project(project_id) is None:
        return None
    result = _run_impact(project_id, question, guess=impact_analyzer.is_change_question(question))

    if result["status"] == "not_found":
        return None
    if result["status"] == "ambiguous":
        options = "\n".join(f"- {c['qualified_name']} in {c['file_path']}:{c['start_line']}"
                            for c in result["candidates"])
        return AskResponse(
            answer=f"Several code entities match. Which one do you mean?\n{options}\n\n"
                   "Name the class or file as well, or pick it in Impact Analysis.",
            sources=[])

    parts = [result["assumption"], result["explanation"], result["disclaimer"]]
    cited = [result["target"]] + result["affected"][:9]
    return AskResponse(
        answer="\n\n".join(p for p in parts if p),
        sources=[Source(**{k: c[k] for k in ("file_path", "start_line", "end_line")}) for c in cited])


@app.post("/search")
async def search_endpoint(body: SearchRequest):
    """
    Temporary search endpoint to test retrieval before LLM is connected.
    """
    return search(
        project_id=body.project_id,
        question=body.question,
        k=body.k,
        score_threshold=body.score_threshold,
    )



@app.post("/ask", response_model=AskResponse)
@app.post("/query", response_model=AskResponse)      # the name Spring Boot calls
async def ask(body: AskRequest):
    """
    Answer a question using retrieved code chunks and an LLM:
      0. Questions about the effect of a change are answered from the graph.
      1. Search Qdrant for top-k matching chunks in project_id.
      2. If no chunks found, return message with empty sources (no LLM call).
      3. Add the callers and callees of those chunks from the dependency graph.
      4. Call the LLM with context and question.
      5. Return the generated answer and source references.
    """
    # 0. Change impact questions
    impact_answer = _impact_answer(body.project_id, body.question)
    if impact_answer:
        return impact_answer

    # 1. Retrieve relevant chunks with separate retrieval error handling
    try:
        chunks = search(project_id=body.project_id, question=body.question, k=5)
    except Exception as e:
        logger.exception("Retrieval failed during /ask")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Retrieval error: {str(e)}",
        )

    # 2. Return early if no relevant code was found
    if not chunks:
        return AskResponse(
            answer="No relevant code was found for this question in the selected project.",
            sources=[],
        )

    # 3. Graph context: what the retrieved code calls and is called by
    chunks = chunks + impact_analyzer.related_chunks(body.project_id, chunks)

    # 4. Generate answer via LLM
    try:
        answer = generate_answer(question=body.question, chunks=chunks)
    except LLMConfigError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"LLM configuration error: {str(e)}",
        )
    except LLMError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(e),
        )
    except Exception as e:
        logger.exception("Unexpected error during answer generation")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while generating the answer.",
        )

    # 5. Filter sources to those that genuinely support the generated answer
    sources = filter_supporting_sources(answer=answer, chunks=chunks)

    return AskResponse(
        answer=answer,
        sources=sources,
    )
