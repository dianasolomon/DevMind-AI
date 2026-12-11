# Evaluation (Section 4 of the end-semester plan)

Compares the mid-sem system (vector search only) with the end-sem system (vector search
plus the dependency graph).

```bash
# from the repository root
.venv/bin/python evaluation/run_evaluation.py           # all datasets, writes results/
.venv/bin/python evaluation/run_evaluation.py --check   # only check the ground-truth names
.venv/bin/python evaluation/run_evaluation.py shop-demo # one dataset
```

Each dataset is indexed from scratch into a temporary SQLite graph and an in-memory Qdrant,
using the same code as `POST /index` and the real embedding model. The running app and its
data are not touched, and no LLM is called, so the numbers are repeatable.

## Datasets

| Dataset | Code | Questions | Impact targets |
|---|---|---|---|
| `shop-demo` | `demo/shop-demo`, Java + Python, 15 files | 8 | 12 |
| `library-demo` | `demo/library-demo`, Java + Python, 17 files | 8 | 14 |
| `spring-petclinic` | [spring-projects/spring-petclinic](https://github.com/spring-projects/spring-petclinic) at commit `1a87d29`, Java, 50 files | 10 | 14 |

spring-petclinic is downloaded into `evaluation/.cache/` (git-ignored) the first time. It is
only parsed, never built or run.

## Ground truth

`datasets/*.json` hold the expected answers, written by reading the code (and `grep` for
test usages), **not** by running the graph, so the test is not circular:

- `retrieval[].relevant`: the functions a full answer to the question needs.
- `impact[].affected`: everything that could be affected by changing `target`, following
  callers transitively. Implementations of an interface method, calls through an interface
  that reach the target at runtime, and test methods all count.

Names are `Class.method`, `Class.method(ParamType, ...)` for one overload, a Python function
name, or a file path for a Python file's top-level code. `--check` fails if a name matches no
entity or more than one.

**Review before using the numbers in the report.** If you disagree with an entry, edit the JSON
and re-run.

## Metrics

- **Experiment 1, retrieval.** A retrieved chunk is relevant when it contains a ground-truth
  function (a class chunk contains its methods). P@5, R@5 and MRR use the first 5 chunks.
  P and R use the whole context sent to the LLM:
  - vector top-5 (mid-sem)
  - vector top-9 (the same context size as the graph version)
  - vector top-5 + up to 4 callers/callees from the graph (end-sem, as in `POST /ask`)
- **Experiment 2, impact.** The graph's ranked list (`impact_analyzer.analyze`, depth 8) is
  compared with the 5 chunks most similar to the target's code, which is what vector search
  alone would offer. *Best P@5* is the ceiling when a target has fewer than 5 real dependents.

Retrieval uses the app's similarity threshold (0.35, `--threshold` to change it), so some
questions get fewer than 5 chunks.

## Results

The latest run is in `results/results.md`, with every ranked list in `results/results.json`.
Summary over all datasets:

| Experiment | Method | P@5 | R@5 | MRR | Recall of whole context / list |
|---|---|---|---|---|---|
| 1. Retrieval (26 questions) | vector top-5 | 0.38 | 0.59 | 0.73 | 0.59 |
| | vector top-9 | 0.38 | 0.59 | 0.73 | 0.68 |
| | vector top-5 + graph | 0.41 | 0.61 | 0.73 | **0.78** |
| 2. Impact (40 targets) | vector similarity | 0.32 | 0.40 | 0.42 | 0.40 |
| | graph impact analysis | **0.70** (best 0.72) | **0.83** | **1.00** | **1.00** (precision 0.98) |

Limitations worth stating in the report:

- The two demos were written for this project, so they favour the graph; spring-petclinic
  is the fairer test.
- On spring-petclinic the graph cannot always tell overloads apart (`Owner.getPet(Integer)`
  vs `getPet(String)`), so it lists some code that only uses the other overload.
- Dependencies Spring creates at runtime (e.g. `PetValidator.validate` called by
  `WebDataBinder`) are invisible to static analysis, in the ground truth and in the graph.
- 26 questions and 40 targets are a small sample.
