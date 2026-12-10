"""Which call resolves to which definition."""


# ── Python ───────────────────────────────────────────────────────────────────

def test_python_imports_aliases_and_modules(dependents):
    found = dependents({
        "wrapper/shop/__init__.py": "from .pricing import total\n",
        "wrapper/shop/pricing.py": "def total(items):\n    return sum(items)\n",
        "wrapper/a.py": "from shop.pricing import total as t\ndef direct():\n    return t([1])\n",
        "wrapper/b.py": "import shop.pricing\ndef dotted():\n    return shop.pricing.total([1])\n",
        "wrapper/c.py": "from shop import total\ndef reexported():\n    return total([1])\n",
        "wrapper/d.py": "from shop.pricing import *\ndef star():\n    return total([1])\n",
        "wrapper/e.py": "def lazy():\n    from shop import pricing as p\n    return p.total([1])\n",
        "wrapper/f.py": "def total(x):\n    return x\ndef own_total():\n    return total(1)\n",
    }, "total")
    assert {"direct", "dotted", "reexported", "star", "lazy"} <= set(found)


def test_python_same_name_in_two_modules_is_not_mixed_up(dependents):
    files = {
        "a.py": "def total():\n    return 1\ndef use_a():\n    return total()\n",
        "b.py": "from a import total as other\ndef summary():\n    return 2\ndef use_b(total):\n    return total()\n",
    }
    assert set(dependents(files, "total")) == {"use_a"}      # use_b's `total` is its parameter


def test_python_receiver_types(dependents):
    found = dependents({
        "cart.py": "class Cart:\n    def total(self):\n        return 1\n    def show(self):\n        return self.total()\n"
                   "class Other:\n    def total(self):\n        return 2\n",
        "use.py": "from cart import Cart, Other\n"
                  "class Shop:\n"
                  "    def __init__(self, cart: Cart):\n        self.cart = cart\n"
                  "    def field(self):\n        return self.cart.total()\n"
                  "def local():\n    c = Cart()\n    return c.total()\n"
                  "def hint(c: 'Cart'):\n    return c.total()\n"
                  "def optional(c: Cart | None):\n    return c.total()\n"
                  "def loop(carts: list[Cart]):\n    return [c.total() for c in carts]\n"
                  "def make() -> Cart:\n    return Cart()\n"
                  "def returned():\n    return make().total()\n"
                  "def wrong(o: Other):\n    return o.total()\n",
    }, "Cart.total")
    assert set(found) == {"Cart.show", "Shop.field", "local", "hint", "optional", "loop", "returned"}
    assert all(confidence >= 0.95 for _, confidence in found.values())


def test_python_inheritance_super_and_polymorphism(dependents):
    files = {
        "m.py": "class Base:\n    def run_it(self):\n        return 1\n    def template(self):\n        return self.run_it()\n"
                "class Child(Base):\n    def run_it(self):\n        return super().run_it()\n"
                "class Leaf(Child):\n    pass\n"
                "def inherited():\n    return Leaf().template()\n",
    }
    base = dependents(files, "Base.run_it")
    assert base["Base.template"][1] == 1.0
    assert "Child.run_it" in base
    # Base.template may call the override at runtime.
    assert dependents(files, "Child.run_it") == {"Base.template": ("CALLS", 0.7)}
    assert set(dependents(files, "Base.template")) == {"inherited"}


def test_python_callbacks_properties_decorators(dependents):
    files = {
        "m.py": "def total(x):\n    return x\n"
                "def callback(xs):\n    return list(map(total, xs))\n"
                "def deco(f):\n    return f\n"
                "@deco\ndef decorated():\n    return 1\n"
                "class Cart:\n    @property\n    def price(self):\n        return 1\n"
                "def reads(c: Cart):\n    return c.price\n",
    }
    assert dependents(files, "total") == {"callback": ("REFERENCES", 0.8)}
    assert set(dependents(files, "deco")) == {"decorated"}
    assert dependents(files, "Cart.price")["reads"][0] == "CALLS"


def test_python_unknown_receiver_is_low_confidence(dependents):
    files = {
        "m.py": "class Cart:\n    def grand_total(self):\n        return 1\n    def get(self, k):\n        return k\n"
                "def maybe(x):\n    return x.grand_total()\n"
                "def dictionary(x):\n    return x.get('a')\n",
    }
    assert dependents(files, "Cart.grand_total") == {"maybe": ("CALLS", 0.5)}
    assert dependents(files, "Cart.get") == {}


def test_python_module_level_code_and_recursion(dependents):
    found = dependents({
        "m.py": "def fact(n):\n    return 1 if n < 2 else n * fact(n - 1)\nprint(fact(5))\n",
    }, "fact")
    assert set(found) == {"m.py"}       # the function is not its own dependent


def test_python_stdlib_module_is_not_confused_with_project_file(dependents):
    found = dependents({
        "app/utils/json.py": "def dumps(x):\n    return x\n",
        "app/main.py": "import json\ndef save(x):\n    return json.dumps(x)\n",
    }, "dumps")
    assert found == {}


# ── Java ─────────────────────────────────────────────────────────────────────

def test_java_overloads_are_told_apart(dependents):
    files = {
        "A.java": "class A {\n int f(int a) { return a; }\n int f(int a, int b) { return a + b; }\n"
                  " int one() { return f(1); }\n int two() { return f(1, 2); }\n}\n",
    }
    found = dependents(files, "A.f")
    assert set(found) == {"A.one", "A.two"}
    assert all(confidence == 1.0 for _, confidence in found.values())


def test_java_packages_imports_and_statics(dependents):
    found = dependents({
        "p/x/Util.java": "package x;\npublic class Util {\n public static int total(int a) { return a; }\n}\n",
        "p/y/Util.java": "package y;\npublic class Util {\n public static int total(int a) { return -a; }\n"
                         " int own() { return total(1); }\n}\n",
        "p/z/Single.java": "package z;\nimport x.Util;\nclass Single { int a() { return Util.total(1); } }\n",
        "p/z/Star.java": "package z;\nimport x.*;\nclass Star { int b() { return Util.total(1); } }\n",
        "p/z/Stat.java": "package z;\nimport static x.Util.total;\nclass Stat { int c() { return total(1); } }\n",
        "p/z/Full.java": "package z;\nclass Full { int d() { return x.Util.total(1); } }\n",
        "p/x/Same.java": "package x;\nclass Same { int e() { return Util.total(1); } }\n",
    }, "Util.total")
    # y.Util.own belongs to the other Util.total, which has the same qualified name.
    assert set(found) == {"Single.a", "Star.b", "Stat.c", "Full.d", "Same.e", "Util.own"}


def test_java_interface_calls_reach_implementations(dependents):
    files = {
        "S.java": "interface Pricer { double price(int q); }\n"
                  "class Flat implements Pricer { public double price(int q) { return q; } }\n"
                  "class Bulk implements Pricer { public double price(int q) { return q * 0.9; } }\n"
                  "class Shop {\n private Pricer pricer;\n double viaInterface() { return pricer.price(1); }\n"
                  " double exact() { return new Flat().price(1); }\n}\n",
    }
    assert dependents(files, "Flat.price") == {
        "Shop.viaInterface": ("CALLS", 0.7), "Shop.exact": ("CALLS", 0.95)}
    assert set(dependents(files, "Bulk.price")) == {"Shop.viaInterface"}
    assert {"Flat.price", "Bulk.price", "Shop.viaInterface"} == set(dependents(files, "Pricer.price"))


def test_java_lambdas_method_references_and_chains(dependents):
    found = dependents({
        "S.java": "import java.util.*;\n"
                  "class Item { double cost() { return 1; } }\n"
                  "class Box { Item item() { return new Item(); } }\n"
                  "class Use {\n"
                  " double lambda(List<Item> xs) { return xs.stream().mapToDouble(i -> i.cost()).sum(); }\n"
                  " double ref(List<Item> xs) { return xs.stream().mapToDouble(Item::cost).sum(); }\n"
                  " double chain(Box b) { return b.item().cost(); }\n"
                  " double var(Box b) { var i = b.item(); return i.cost(); }\n"
                  " double map(Map<String, Item> m) { return m.get(\"a\").cost(); }\n"
                  " double loop(Item[] xs) { for (Item i : xs) { return i.cost(); } return 0; }\n"
                  " double cast(Object o) { return ((Item) o).cost(); }\n"
                  " double pattern(Object o) { if (o instanceof Item i) { return i.cost(); } return 0; }\n"
                  " Runnable anon(Item i) { return new Runnable() { public void run() { i.cost(); } }; }\n"
                  "}\n",
    }, "Item.cost")
    assert set(found) == {f"Use.{n}" for n in (
        "lambda", "ref", "chain", "var", "map", "loop", "cast", "pattern", "anon")}
    assert all(confidence >= 0.8 for _, confidence in found.values())


def test_java_constructors_super_enums_records(dependents):
    files = {
        "S.java": "class Base { Base(int a) {} int go() { return 1; } }\n"
                  "class Child extends Base { Child() { super(1); } int go() { return super.go(); } }\n"
                  "enum Plan { FREE(0), PRO(10); final int p; Plan(int p) { this.p = p; } int cost() { return p; } }\n"
                  "record Order(Plan plan) { int due() { return plan.cost(); } }\n"
                  "class Use { int x() { return Plan.PRO.cost(); } Base make() { return new Base(2); } }\n",
    }
    assert set(dependents(files, "Base.Base")) == {"Child.Child", "Use.make"}
    assert set(dependents(files, "Base.go")) == {"Child.go"}
    assert set(dependents(files, "Plan.cost")) == {"Order.due", "Use.x"}


def test_java_external_types_are_never_guessed(dependents):
    found = dependents({
        "S.java": "import java.math.BigDecimal;\n"
                  "class Money { Money negate() { return this; } }\n"
                  "class Use { Object a(BigDecimal b) { return b.negate(); } }\n",
    }, "Money.negate")
    assert found == {}


def test_broken_and_empty_files_do_not_stop_indexing(tmp_path):
    from graph_builder import build_graph

    (tmp_path / "ok.py").write_text("def a():\n    return b()\ndef b():\n    return 1\n")
    (tmp_path / "broken.py").write_text("def broken(:\n  ((\n")
    (tmp_path / "Broken.java").write_text("class X { void f( { }")
    (tmp_path / "empty.py").write_text("")
    (tmp_path / "bytes.py").write_bytes(b"\x00\xff\xfe x = 1\n")
    graph = build_graph(tmp_path)
    assert any(e.kind == "CALLS" for e in graph.edges)
    assert any("broken.py" in w for w in graph.warnings)
