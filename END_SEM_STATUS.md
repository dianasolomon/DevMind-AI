# End-semester status

Where each part of the end-semester plan stands, where it lives, and what is still to do.

## Plan vs. what is built

| Plan item | Status | Where | How to show it |
|---|---|---|---|
| **Feature 1:** Repository dependency graph (classes, functions, methods; CALLS, IMPORTS, INHERITS, …) | Done | `graph_builder.py`, `graph_store.py` | Upload a ZIP, then open **Dependency Graph** |
| Graph stored in PostgreSQL | Partly | `graph_store.py` uses SQLite by default; PostgreSQL works by setting `GRAPH_DATABASE_URL` (see `.env.example`) | See "Still to do" |
| **Feature 2:** Graph-augmented RAG (Qdrant + callers/callees → LLM) | Done | `main.py` `/ask`, `impact_analyzer.related_chunks` | **AI Assistant**: ask a question; sources include connected code |
| **Feature 3:** Change impact analysis (direct + indirect dependents, files, ranking, explanation with lines) | Done | `impact_analyzer.py`, **Impact Analysis** page | Pick `calculateTotal` in shop-demo |
| Graph visualization in the UI | Done | `frontend/src/components/GraphView.tsx`, `GET /api/projects/{id}/graph` | **Dependency Graph** page: all files, click one for its classes and functions |
| **Experiment 1:** vector-only vs. graph-augmented retrieval | Done | `evaluation/` | `.venv/bin/python evaluation/run_evaluation.py` |
| **Experiment 2:** impact analysis, Precision@5, Recall@5, MRR | Done | `evaluation/` | Same command; results in `evaluation/results/results.md` |
| **Experiment 3:** end-to-end demonstration | To prepare | — | Script below |

### Evaluation results (details in `evaluation/README.md`)

| Experiment | Method | P@5 | R@5 | MRR | Recall of whole context / list |
|---|---|---|---|---|---|
| 1. Retrieval (26 questions) | vector only (mid-sem) | 0.38 | 0.59 | 0.73 | 0.59 |
| | vector + graph (end-sem) | 0.41 | 0.61 | 0.73 | **0.78** |
| 2. Impact (40 functions) | vector similarity | 0.32 | 0.40 | 0.42 | 0.40 |
| | graph impact analysis | **0.70** (best possible 0.72) | **0.83** | **1.00** | **1.00** |

How it was done: the expected answers in `evaluation/datasets/*.json` were written by reading the
code (not from the graph). The script indexes each project from scratch and scores each method's
ranked list against them. `--check` verifies every expected name exists in the code, and
`tests/test_evaluation_metrics.py` checks the metric formulas.

## Still to do

In rough order of importance for the final evaluation:

1. **Review the ground truth** in `evaluation/datasets/*.json`. The numbers are only as good as these answers.
2. **Put the results into the report**: the two tables above, the method paragraph, and the
   limitations listed in `evaluation/README.md` (demos favour the graph; overloads are sometimes
   confused; runtime wiring such as Spring dependency injection is invisible to static analysis).
3. **PostgreSQL**, if the report must say it. The plan says graph nodes and edges are stored
   in PostgreSQL, but the app runs on SQLite by default. Either:
   - run it on PostgreSQL once: `docker compose up -d postgres`, set
     `GRAPH_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/devmind` in `.env`,
     restart the AI service, run the tests with `TEST_GRAPH_DATABASE_URL` set to the same URL;
     **or**
   - say in the report that the storage layer supports both, and that SQLite is used for the demo.
4. **Experiment 3 demo script.** Rehearse one flow, for example:
   1. Upload `demo/shop-demo.zip` on the Dashboard.
   2. **Dependency Graph**: show `CheckoutService.java` and its callers and callees.
   3. **AI Assistant**: "What happens when a customer places an order?". Click a source to jump to the exact lines.
   4. **Impact Analysis**: `calculateTotal` (3 direct, 3 indirect, the test, and `TaxReport` correctly not listed).
   5. Show the evaluation tables.
5. **Commit and open a pull request.** Nothing from this work is committed yet. Suggested commits:
   chat and explorer improvements · dependency graph page and API · evaluation.
6. ~~**Upgrade Next.js**~~ Done: Next.js 16.4.0 → 16.5.1 (security fix); `npm audit` reports 0 vulnerabilities.
7. **Small clean-ups:**
   - The sidebar and Settings still say "Person 1: Frontend … for mid-term evaluation".
   - The local graph database still holds ~24 old test projects that no longer exist in the backend.
   - The README doesn't mention the graph page or the evaluation yet.

## Checks run on this work

- AI service tests: `.venv/bin/python -m pytest tests` (67 passed).
- Spring Boot tests: `sh mvnw test` (passed).
- Frontend type check: `npx tsc --noEmit` (passed).
- Browser checks with headless Chrome: graph page with both demos, file drill-down, all arrow types switched off.
