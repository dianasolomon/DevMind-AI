# DevMind-AI
An AI-powered assistant that helps developers understand large codebases

## Running the project

You need Java 21+, Python 3.10+ and Node 20+. Start the three services in separate terminals.

Windows (PowerShell):

```powershell
# 1. AI service (http://localhost:8000), from the repository root
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\python -m uvicorn main:app --port 8000

# 2. Backend (http://localhost:8080)
cd springboot-backend
.\mvnw.cmd spring-boot:run

# 3. Frontend (http://localhost:3000)
cd frontend
npm install
npm run dev
```

Linux / Mac: use `.venv/bin/python` instead of `.\.venv\Scripts\python`, `cp` instead of `copy`,
and `sh mvnw` instead of `.\mvnw.cmd`.

To check that the three parts work together, run `python demo/check_demo.py` in another terminal.

Only the LLM explanation needs an API key. Without one, impact analysis returns a rule-based
explanation built from the same data.

## Change impact analysis

Select a function and DevMind AI shows what could be affected by modifying it: direct and
indirect dependents, the files they are in, a ranking, and an explanation with file names and
line numbers. Java and Python are supported.

```
upload ZIP ─► Spring Boot ─► FastAPI /index
                               ├─ graph_builder.py  Tree-sitter → who depends on whom
                               ├─ graph_store.py    graph_nodes, graph_edges (SQLite / PostgreSQL)
                               └─ indexer.py        embeddings → Qdrant

question ───► Spring Boot ─► FastAPI /impact ─► impact_analyzer.py
                               1. find the function   by name, or by vector search if none is named
                               2. walk the graph      backwards: 1 hop = direct, 2+ = indirect
                               3. rank                distance, confidence, how widely used
                               4. explain             LLM, limited to facts from the graph
```

The graph decides what is affected. The LLM only words the explanation, and its answer is
discarded if it cites a file or line that the graph did not return.

**Score** (0–100): `100 × confidence × 0.6^(hops − 1) × (0.80 + 0.12 × popularity + 0.08 × usage)`.
HIGH is 70 or more, MEDIUM 40 or more. The confidence of each kind of link is listed at the top of
`graph_builder.py`.

**Limits.** The analysis is static. It reports code that is *potentially* affected, not code that
will break. Reflection, dependency injection by name, SQL, HTTP calls between services and changes
to fields or constants are not tracked.

### Demo

1. Zip the folder `demo/shop-demo` and upload it on the dashboard.
2. Open **Impact Analysis**, type `calculateTotal` and choose `PriceCalculator.calculateTotal`.
3. Expected: 3 direct and 3 indirect dependents in 5 files. `TaxReport.calculateTotalTax` has a
   similar name but does not depend on it, so it is correctly left out.
4. Ask `What could be affected if I change charge()?` to see an ambiguous name, and choose
   `CardPayment.charge` to see a dependency found through an interface.

### Tests

```bash
python -m pytest tests
```

They run offline, without an API key or the embedding model.
