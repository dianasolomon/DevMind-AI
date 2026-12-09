"""Impact of changing a function in the demo shop, where the right answer is known."""

import pytest

import graph_store
import impact_analyzer as impact

CALC = "src/main/java/com/shop/pricing/PriceCalculator.java"


def run(question="What could be affected if I modify calculateTotal()?", **kw):
    return impact.run("demo", question=question, **kw)


def names(result, relation=None):
    return [a["qualified_name"] for a in result["affected"] if relation in (None, a["relation"])]


# ── The analysis ─────────────────────────────────────────────────────────────

def test_calculate_total_direct_indirect_files(demo):
    r = run()
    assert r["status"] == "ok"
    assert r["target"]["qualified_name"] == "PriceCalculator.calculateTotal"
    assert set(names(r, "direct")) == {
        "CheckoutService.checkout", "InvoiceService.generateInvoice",
        "PriceCalculatorTest.addsTaxToTheSubtotal"}
    assert set(names(r, "indirect")) == {
        "OrderController.placeOrder", "NotificationService.emailInvoice", "OrderController.resendInvoice"}
    assert {f["file_path"].rsplit("/", 1)[-1] for f in r["affected_files"]} == {
        "CheckoutService.java", "InvoiceService.java", "PriceCalculatorTest.java",
        "OrderController.java", "NotificationService.java"}
    assert r["summary"] == {"direct": 3, "indirect": 3, "files": 5, "tests": 1,
                            "max_depth": 4, "truncated": False}


def test_line_numbers_point_at_the_real_code(demo, request):
    root = request.config.rootpath / "demo" / "shop-demo"
    r = run()
    for a in r["affected"]:
        lines = (root / a["file_path"]).read_text().splitlines()
        assert a["name"] in "\n".join(lines[a["start_line"] - 1:a["end_line"]])
        called = a["path"][0]["to"].split(".")[-1]
        for usage in a["usages"]:
            assert lines[usage["line"] - 1].strip() == usage["text"]
            assert called in usage["text"]


def test_path_explains_how_the_change_travels(demo):
    item = next(a for a in run()["affected"] if a["qualified_name"] == "OrderController.resendInvoice")
    assert item["hops"] == 3
    assert [p["to"] for p in item["path"]] == [
        "NotificationService.emailInvoice", "InvoiceService.generateInvoice", "PriceCalculator.calculateTotal"]


def test_ranking(demo):
    r = run()
    scores = [a["score"] for a in r["affected"]]
    assert scores == sorted(scores, reverse=True)
    assert [a["rank"] for a in r["affected"]] == list(range(1, 7))
    assert [a["hops"] for a in r["affected"]] == [1, 1, 1, 2, 2, 3]


def test_certain_direct_dependent_always_outranks_an_indirect_one():
    weakest_direct = impact.score_entity(1, 0.95, dependents=0, usages=1)
    strongest_indirect = impact.score_entity(2, 1.0, dependents=1000, usages=100)
    assert weakest_direct > strongest_indirect
    assert impact.score_entity(1, 1.0, 1000, 100) == 100


def test_depth_limit_is_reported(demo):
    r = run(max_depth=1)
    assert set(names(r)) == set(names(r, "direct")) and r["summary"]["truncated"] is True
    assert run(max_depth=3)["summary"]["truncated"] is False


def test_function_nobody_uses(demo):
    r = run("What breaks if I change calculateTotalTax()?")
    assert r["affected"] == [] and "No code that depends on" in r["explanation"]


def test_class_and_file_targets_cover_their_members(demo):
    by_class = run("impact of changing class PriceCalculator")
    assert {"CheckoutService.checkout", "InvoiceService"} <= set(names(by_class))
    assert not any(n.startswith("PriceCalculator.") for n in names(by_class))
    by_file = run("What is affected if I edit PriceCalculator.java?")
    assert by_file["target"]["kind"] == "file"
    assert set(names(by_file)) == set(names(by_class))


def test_interface_change_reaches_implementations_but_not_siblings(demo):
    interface = run("What is affected if I change PaymentGateway.charge?")
    assert {"CardPayment.charge", "UpiPayment.charge", "CheckoutService.checkout"} == set(names(interface, "direct"))
    card = run("What is affected if I change CardPayment.charge?")
    assert "UpiPayment.charge" not in names(card)
    assert "CheckoutService.checkout" in names(card, "direct")


def test_cycles_terminate(tmp_path):
    from graph_builder import build_graph

    (tmp_path / "m.py").write_text(
        "def a():\n    return b()\ndef b():\n    return c()\ndef c():\n    return a()\n")
    graph_store.save_graph("demo", build_graph(tmp_path))
    r = run("what breaks if I change a()")
    assert [(a["name"], a["hops"]) for a in r["affected"]] == [("c", 1), ("b", 2)]


# ── Finding the target ───────────────────────────────────────────────────────

def test_ambiguous_then_chosen(demo):
    r = run("What breaks if I change charge()?")
    assert r["status"] == "ambiguous" and len(r["candidates"]) == 3
    chosen = impact.run("demo", entity_id=r["candidates"][0]["id"])
    assert chosen["status"] == "ok"


@pytest.mark.parametrize("question", [
    "calculateTotal", "calculateTotal()", "PriceCalculator.calculateTotal",
    "What happens if I rename `calculateTotal`?",
    "which parts break when I change the method calculateTotal in PriceCalculator.java",
])
def test_ways_to_name_the_target(demo, question):
    assert run(question)["target"]["name"] == "calculateTotal"


def test_misspelt_name_is_not_found_instead_of_guessed(demo):
    r = run("What breaks if I change calculateTotl()?", vector_search=lambda q: pytest.fail("guessed"))
    assert r["status"] == "not_found"


@pytest.mark.parametrize("question,expected", [
    ("What could be affected if I modify calculateTotal()?", True),
    ("If I change this function, what will break?", True),
    ("Who calls calculateTotal?", True),
    ("What depends on PriceCalculator?", True),
    ("What does PriceCalculator depend on?", False),
    ("Explain the project architecture.", False),
    ("What does this function do?", False),
    ("Where is authentication handled?", False),
])
def test_impact_questions_are_recognised(question, expected):
    assert impact.is_impact_question(question) is expected


# ── The explanation ──────────────────────────────────────────────────────────

def test_rule_based_explanation_is_fully_supported_by_the_graph(demo):
    r = run()
    assert r["explanation_source"] == "rules"
    assert impact.invalid_citations(r["explanation"], r) == []
    assert "src/main/java/com/shop/service/CheckoutService.java:16-19" in r["explanation"]


def test_llm_gets_only_graph_facts(demo):
    seen = {}

    def llm(system, user):
        seen["user"] = user
        return "CheckoutService.java:17 could be affected."
    r = run(llm=llm)
    assert r["explanation_source"] == "llm"
    assert "calculateTotal(items)" in seen["user"] and "TaxReport" not in seen["user"]


@pytest.mark.parametrize("text,valid", [
    ("See src/main/java/com/shop/service/CheckoutService.java:16-19.", True),
    ("See CheckoutService.java, line 17.", True),
    ("See CheckoutService.java (lines 16-19) and InvoiceService.java.", True),
    ("The change could reach 3 callers in CheckoutService.java.", True),
    ("See CheckoutService.java:90.", False),
    ("See CheckoutService.java (lines 16-80).", False),
    ("PaymentController.java:10 could be affected.", False),
    ("TaxReport.java could be affected.", False),
])
def test_citation_check(demo, text, valid):
    r = run()
    assert (impact.invalid_citations(text, r) == []) is valid


def test_llm_that_invents_code_or_fails_is_replaced(demo):
    def broken(system, user):
        raise RuntimeError("quota exceeded")
    for llm in (lambda s, u: "GhostService.java:12 will break.", broken, lambda s, u: ""):
        r = run(llm=llm)
        assert r["explanation_source"] == "rules" and r["explanation_note"]
        assert "Ghost" not in r["explanation"]


# ── Storage ──────────────────────────────────────────────────────────────────

def test_reindexing_replaces_and_projects_are_isolated(demo, tmp_path):
    from graph_builder import build_graph

    (tmp_path / "m.py").write_text("def calculateTotal():\n    return 1\n")
    graph_store.save_graph("other", build_graph(tmp_path))
    assert len(run()["affected"]) == 6
    assert impact.run("other", question="calculateTotal")["affected"] == []
    graph_store.save_graph("demo", build_graph(tmp_path))
    assert run()["affected"] == []
    graph_store.delete_graph("other")
    assert graph_store.get_project("other") is None and graph_store.get_project("demo")


def test_symbol_search(demo):
    found = [e["qualified_name"] for e in graph_store.search_entities("demo", "calculatetotal")]
    assert found[0] == "PriceCalculator.calculateTotal"
    assert "TaxReport.calculateTotalTax" in found
    assert graph_store.search_entities("demo", "100%_") == []
