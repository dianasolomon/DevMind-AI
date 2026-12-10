"""
graph_builder.py – Turns a project directory into a code dependency graph.

Nodes (entities): file, class, function, method
Edges ("source depends on target"):

    CALLS         source calls target
    REFERENCES    source mentions target without calling it (callback, type, Cart::total)
    INSTANTIATES  source creates an object of the target class
    INHERITS      source class extends / implements the target class
    OVERRIDES     source method overrides / implements the target method
    IMPORTS       source file imports target by name

Every edge keeps the source line numbers that prove it, and a confidence:

    1.00  resolved directly (same file, import, self/this)
    0.95  resolved through the receiver's type            cart.total()  (cart: Cart)
    0.80  referenced, not called / overrides
    0.70  might be reached through polymorphism           service.total()  (interface)
    0.60  several overloads fit
    0.50  receiver type unknown, only one method in the project has this name
    0.30  receiver type unknown, two or three methods have this name

It works in two passes, because a call can only be resolved once every
definition in the project is known:
    1. collect all files, classes, functions, imports and fields
    2. walk every body and resolve what it uses

This is static analysis: reflection, dependency-injection wiring by string name
and other runtime behaviour cannot be seen.
"""

from __future__ import annotations

import posixpath
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tree_sitter_language_pack import get_parser

from code_parser import LANGUAGES, MAX_FILE_BYTES, node_text, should_skip

EXACT, TYPED, REFERENCE, OVERRIDE = 1.0, 0.95, 0.8, 0.8
DISPATCH, OVERLOAD, NAME_UNIQUE, NAME_FEW = 0.7, 0.6, 0.5, 0.3

# If the receiver's type is unknown, `x.get()` is far more likely to be a
# dict / List / String method than a project method, so we never guess on these.
COMMON_METHOD_NAMES = {
    name for t in (str, bytes, list, dict, set, tuple, int, float, object) for name in dir(t)
} | {
    "equals", "hashCode", "toString", "getClass", "length", "size", "isEmpty", "contains",
    "containsKey", "charAt", "substring", "trim", "put", "putAll", "addAll", "stream", "map",
    "collect", "forEach", "toList", "iterator", "next", "hasNext", "compareTo", "valueOf", "of",
    "close", "read", "write", "run", "execute", "build", "builder", "apply", "accept", "test",
    "getName", "getId", "setName", "setId", "save", "delete", "findById", "findAll", "commit",
    "info", "debug", "warn", "warning", "error", "exception", "log", "print", "println",
}

# Methods of List / Map / Optional / Stream that hand back one element.
ELEMENT_METHODS = {
    "get", "getFirst", "getLast", "orElse", "orElseThrow", "orElseGet", "next", "pop", "poll",
    "peek", "remove", "getOrDefault", "first", "last",
}
SAME_CONTAINER_METHODS = {
    "stream", "parallelStream", "filter", "sorted", "limit", "skip", "distinct", "iterator",
    "values", "findFirst", "findAny", "toList", "copy", "subList", "reversed",
}


# ── Public data ──────────────────────────────────────────────────────────────

@dataclass
class Entity:
    id: str
    kind: str                 # file | class | function | method
    name: str
    qualified_name: str       # Cart.calculateTotal
    class_name: str | None
    file_path: str
    language: str
    start_line: int
    end_line: int
    signature: str
    code: str
    is_test: bool
    parent_id: str | None     # enclosing class, or the file


@dataclass
class Edge:
    source_id: str
    target_id: str
    kind: str
    confidence: float
    lines: list[int]
    reason: str


@dataclass
class CodeGraph:
    entities: list[Entity]
    edges: list[Edge]
    warnings: list[str]


# ── Internal symbol table ────────────────────────────────────────────────────

@dataclass(eq=False)
class Func:
    entity: Entity
    node: Any
    file: "SourceFile"
    cls: "Class | None"
    min_args: int = 0
    max_args: int | None = 0      # None = varargs
    is_static: bool = False
    is_private: bool = False
    is_property: bool = False
    decorators: list[Any] = field(default_factory=list)

    def accepts(self, argc: int | None) -> bool:
        if argc is None:
            return True
        return argc >= self.min_args and (self.max_args is None or argc <= self.max_args)


@dataclass(eq=False)
class Class:
    entity: Entity
    node: Any
    file: "SourceFile"
    outer: "Class | None"
    base_nodes: list[Any] = field(default_factory=list)
    bases: list["Class"] = field(default_factory=list)
    subclasses: list["Class"] = field(default_factory=list)
    methods: dict[str, list[Func]] = field(default_factory=dict)
    constructors: list[Func] = field(default_factory=list)
    fields: dict[str, Any] = field(default_factory=dict)
    inner: dict[str, "Class"] = field(default_factory=dict)
    decorators: list[Any] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.entity.name

    def ancestors(self) -> list["Class"]:
        """This class, then its bases, nearest first (safe with cyclic code)."""
        order, queue = [], [self]
        while queue:
            c = queue.pop(0)
            if c not in order:
                order.append(c)
                queue.extend(c.bases)
        return order

    def descendants(self) -> list["Class"]:
        order, queue = [], list(self.subclasses)
        while queue:
            c = queue.pop(0)
            if c is not self and c not in order:
                order.append(c)
                queue.extend(c.subclasses)
        return order

    def find_field(self, name: str) -> Any:
        for c in self.ancestors():
            if name in c.fields:
                return c.fields[name]
        return None

    def find_methods(self, name: str) -> list[Func]:
        """Methods with this name on the nearest class that defines it."""
        for c in self.ancestors():
            if name in c.methods:
                return c.methods[name]
        return []


@dataclass(eq=False)
class SourceFile:
    path: str
    language: str
    source: bytes
    root: Any
    entity: Entity
    package: str = ""                                        # java
    functions: dict[str, Func] = field(default_factory=dict)  # python module functions
    classes: dict[str, Class] = field(default_factory=dict)   # top-level classes
    imports: dict[str, tuple[str, str | None, int]] = field(default_factory=dict)
    star_imports: list[str] = field(default_factory=list)
    static_imports: dict[str, tuple[str, int]] = field(default_factory=dict)
    static_stars: list[str] = field(default_factory=list)

    def text(self, node: Any) -> str:
        return node_text(self.source, node)


# What an expression evaluates to. None means "unknown".
@dataclass(frozen=True)
class Instance:
    cls: Class


@dataclass(frozen=True)
class ClassRef:
    cls: Class


@dataclass(frozen=True)
class FuncRef:
    funcs: tuple[Func, ...]
    confidence: float
    receiver: Class | None = None     # static type, for polymorphism


@dataclass(frozen=True)
class Module:
    dotted: str
    file: SourceFile | None


@dataclass(frozen=True)
class Container:
    element: Any


class _External:
    """A value that definitely comes from outside the project (str, HashMap, ...)."""


EXTERNAL = _External()


def line_of(node: Any) -> int:
    return node.start_point[0] + 1


def is_test_path(path: str) -> bool:
    parts = path.lower().split("/")
    stem = posixpath.splitext(posixpath.basename(path))[0]
    return (
        any(p in {"test", "tests"} for p in parts[:-1])
        or stem.startswith("test_") or stem.endswith("_test")
        or stem.endswith(("Test", "Tests"))
    )


# ── Builder ──────────────────────────────────────────────────────────────────

class GraphBuilder:
    def __init__(self) -> None:
        self.files: list[SourceFile] = []
        self.classes: list[Class] = []
        self.funcs: list[Func] = []
        self.entities: dict[str, Entity] = {}
        self.edges: dict[tuple[str, str, str], Edge] = {}
        self.warnings: list[str] = []
        self.methods_by_name: dict[tuple[str, str], list[Func]] = {}
        self.java_classes: dict[str, list[Class]] = {}
        self.py_modules: dict[str, list[tuple[str, SourceFile]]] = {}

    # -- entry point ---------------------------------------------------------

    def build(self, project_dir: Path) -> CodeGraph:
        root = project_dir.resolve()
        if not root.is_dir():
            raise ValueError(f"Project directory does not exist: {root}")

        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root)
            if path.suffix.lower() in LANGUAGES and path.is_file() and not should_skip(rel):
                self._load(path, rel.as_posix())

        for c in self.classes:
            if c.entity.language == "java":
                names = [c.entity.qualified_name]
                if c.file.package:
                    names = [f"{c.file.package}.{c.entity.qualified_name}"]
                for n in names:
                    self.java_classes.setdefault(n, []).append(c)
        for f in self.funcs:
            if f.cls is not None and f not in f.cls.constructors:
                key = (f.entity.language, f.entity.name)
                self.methods_by_name.setdefault(key, []).append(f)

        walkers = {"python": PythonWalker(self), "java": JavaWalker(self)}
        for c in self.classes:
            walkers[c.file.language].link_bases(c)
        for c in self.classes:
            walkers[c.file.language].collect_fields(c)
        self._link_overrides()

        old_limit = sys.getrecursionlimit()
        sys.setrecursionlimit(max(old_limit, 10_000))
        try:
            for f in self.files:
                walkers[f.language].walk_imports(f)
                self._guard(walkers[f.language].walk_file, f, f.entity)
            for c in self.classes:
                self._guard(walkers[c.file.language].walk_class, c, c.entity)
            for fn in self.funcs:
                self._guard(walkers[fn.file.language].walk_function, fn, fn.entity)
        finally:
            sys.setrecursionlimit(old_limit)

        return CodeGraph(list(self.entities.values()), list(self.edges.values()), self.warnings)

    def _guard(self, walk: Any, item: Any, entity: Entity) -> None:
        try:
            walk(item)
        except RecursionError:
            self.warnings.append(f"{entity.id}: too deeply nested, its dependencies are incomplete")

    # -- loading -------------------------------------------------------------

    def _load(self, path: Path, rel: str) -> None:
        language = LANGUAGES[path.suffix.lower()]
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                self.warnings.append(f"{rel}: skipped, larger than {MAX_FILE_BYTES} bytes")
                return
            source = path.read_bytes()
            root = get_parser(language).parse(source).root_node
        except (OSError, ValueError, RuntimeError) as exc:
            self.warnings.append(f"{rel}: could not be parsed ({exc})")
            return
        if root.has_error:
            self.warnings.append(f"{rel}: has syntax errors, results for it may be incomplete")

        entity = Entity(
            id=rel, kind="file", name=posixpath.basename(rel), qualified_name=rel, class_name=None,
            file_path=rel, language=language, start_line=1,
            end_line=max(1, len(source.splitlines())), signature=rel, code="",
            is_test=is_test_path(rel), parent_id=None,
        )
        self.entities[entity.id] = entity
        f = SourceFile(rel, language, source, root, entity)
        self.files.append(f)
        if language == "python":
            self._register_module(f)
            self._collect_python(f, root, None, [])
        else:
            self._collect_java(f, root, None)

    def _register_module(self, f: SourceFile) -> None:
        parts = f.path[: -len(posixpath.splitext(f.path)[1])].split("/")
        if parts[-1] == "__init__":
            parts = parts[:-1]
        # ZIPs usually have a wrapping folder and often a src/ folder, so any
        # suffix of the path may be the importable name.
        for i in range(len(parts)):
            source_root = "/".join(parts[:i])
            self.py_modules.setdefault(".".join(parts[i:]), []).append((source_root, f))

    def _entity(self, f: SourceFile, node: Any, kind: str, name: str, cls: Class | None,
                signature: str, id_suffix: str = "") -> Entity:
        qualified = f"{cls.entity.qualified_name}.{name}" if cls else name
        entity_id = f"{f.path}::{qualified}{id_suffix}"
        if entity_id in self.entities:              # redefinition, e.g. @overload
            entity_id = f"{entity_id}@{line_of(node)}"
        entity = Entity(
            id=entity_id, kind=kind, name=name, qualified_name=qualified,
            class_name=cls.name if cls else (name if kind == "class" else None),
            file_path=f.path, language=f.language, start_line=line_of(node),
            end_line=node.end_point[0] + 1, signature=" ".join(signature.split()),
            code=f.text(node).strip().replace("\x00", ""), is_test=f.entity.is_test,
            parent_id=cls.entity.id if cls else f.entity.id,
        )
        self.entities[entity_id] = entity
        return entity

    # -- pass 1: python ------------------------------------------------------

    def _collect_python(self, f: SourceFile, node: Any, cls: Class | None, decorators: list) -> None:
        if node.type == "decorated_definition":
            decs = [c for c in node.children if c.type == "decorator"]
            self._collect_python(f, node.child_by_field_name("definition"), cls, decs)
            return

        if node.type == "class_definition":
            name = f.text(node.child_by_field_name("name"))
            supers = node.child_by_field_name("superclasses")
            entity = self._entity(f, node, "class", name, cls,
                                  f"class {name}{f.text(supers) if supers else ''}")
            c = Class(entity, node, f, cls, decorators=decorators)
            if supers:
                c.base_nodes = [n for n in supers.named_children if n.type != "keyword_argument"]
            self.classes.append(c)
            (cls.inner if cls else f.classes)[name] = c
            self._collect_python(f, node.child_by_field_name("body"), c, [])
            return

        if node.type == "function_definition":
            name = f.text(node.child_by_field_name("name"))
            params = node.child_by_field_name("parameters")
            kind = "method" if cls else "function"
            entity = self._entity(f, node, kind, name, cls, f"{name}{f.text(params)}")
            fn = Func(entity, node, f, cls, decorators=decorators)
            dec_names = {f.text(d).lstrip("@").split("(")[0].strip() for d in decorators}
            fn.is_static = "staticmethod" in dec_names
            fn.is_property = any(
                d.split(".")[-1] in {"property", "cached_property"} for d in dec_names)
            fn.min_args, fn.max_args = self._python_arity(params, skip_self=bool(cls) and not fn.is_static)
            self.funcs.append(fn)
            if cls is None:
                f.functions[name] = fn
            else:
                # A redefinition replaces the earlier one, except property setters
                # and typing overloads, which share the name on purpose.
                cls.methods.setdefault(name, []).append(fn)
                if name == "__init__":
                    cls.constructors.append(fn)
            return

        if cls is None:
            self._python_import(f, node, f.imports, f.star_imports)
        for child in node.named_children:
            self._collect_python(f, child, cls, [])

    @staticmethod
    def _python_arity(params: Any, skip_self: bool) -> tuple[int, int | None]:
        required = total = 0
        unlimited = False
        keyword_only = False
        for p in params.named_children:
            if p.type in {"comment", "positional_separator"}:
                continue
            inner = p.named_children[0].type if p.type == "typed_parameter" and p.named_children else p.type
            if inner in {"list_splat_pattern", "dictionary_splat_pattern"}:
                unlimited = True
                keyword_only = keyword_only or inner == "list_splat_pattern"
            elif inner == "keyword_separator":
                keyword_only = True
            else:
                total += 1
                if p.type in {"identifier", "typed_parameter"} and not keyword_only:
                    required += 1
        if skip_self:
            required, total = max(0, required - 1), max(0, total - 1)
        return required, None if unlimited else total

    @staticmethod
    def _python_import(f: SourceFile, node: Any, names: dict, stars: list) -> None:
        """Record what an import statement binds: alias -> (module, name or None, line)."""
        if node.type == "import_statement":
            for n in node.children_by_field_name("name"):
                if n.type == "aliased_import":
                    module = f.text(n.child_by_field_name("name"))
                    names[f.text(n.child_by_field_name("alias"))] = (module, None, line_of(node))
                else:
                    top = f.text(n).split(".")[0]
                    names[top] = (top, None, line_of(node))
        elif node.type == "import_from_statement":
            module = f.text(node.child_by_field_name("module_name"))
            if module.startswith("."):
                dots = len(module) - len(module.lstrip("."))
                base = posixpath.dirname(f.path).split("/")
                base = base[: len(base) - (dots - 1)] if dots > 1 else base
                rest = module.lstrip(".")
                # A leading "/" marks an absolute in-project path, not a suffix match.
                module = "/" + ".".join([p for p in base if p] + ([rest] if rest else []))
            if any(c.type == "wildcard_import" for c in node.children):
                stars.append(module)
            for n in node.children_by_field_name("name"):
                if n.type == "aliased_import":
                    names[f.text(n.child_by_field_name("alias"))] = (
                        module, f.text(n.child_by_field_name("name")), line_of(n))
                else:
                    names[f.text(n)] = (module, f.text(n), line_of(n))

    # -- pass 1: java --------------------------------------------------------

    JAVA_CLASSES = {"class_declaration", "interface_declaration", "enum_declaration",
                    "record_declaration", "annotation_type_declaration"}
    JAVA_CTORS = {"constructor_declaration", "compact_constructor_declaration"}

    def _collect_java(self, f: SourceFile, node: Any, cls: Class | None) -> None:
        if node.type == "package_declaration":
            f.package = f.text(node.named_children[-1])
            return
        if node.type == "import_declaration":
            self._java_import(f, node)
            return

        if node.type in self.JAVA_CLASSES:
            name = f.text(node.child_by_field_name("name"))
            body = node.child_by_field_name("body")
            header = f.source[node.start_byte: body.start_byte if body else node.end_byte]
            entity = self._entity(f, node, "class", name, cls, header.decode("utf-8", "replace"))
            c = Class(entity, node, f, cls)
            for child in node.named_children:
                if child.type in {"superclass", "super_interfaces", "extends_interfaces"}:
                    for t in child.named_children:
                        c.base_nodes.extend(t.named_children if t.type == "type_list" else [t])
            self.classes.append(c)
            (cls.inner if cls else f.classes)[name] = c
            if body:
                self._collect_java(f, body, c)
            return

        if cls and (node.type == "method_declaration" or node.type in self.JAVA_CTORS):
            name = f.text(node.child_by_field_name("name"))
            params = node.child_by_field_name("parameters")
            plist = [p for p in params.named_children
                     if p.type in {"formal_parameter", "spread_parameter"}] if params else []
            types = [f.text(p.child_by_field_name("type") or p.named_children[0]) for p in plist]
            entity = self._entity(
                f, node, "method", name, cls,
                f"{name}{f.text(params) if params else '()'}", id_suffix=f"({', '.join(types)})")
            fn = Func(entity, node, f, cls)
            varargs = any(p.type == "spread_parameter" for p in plist)
            fn.min_args = len(plist) - (1 if varargs else 0)
            fn.max_args = None if varargs else len(plist)
            modifiers = next((f.text(c) for c in node.children if c.type == "modifiers"), "")
            words = re.findall(r"\w+", modifiers)
            fn.is_static, fn.is_private = "static" in words, "private" in words
            self.funcs.append(fn)
            if node.type == "method_declaration":
                cls.methods.setdefault(name, []).append(fn)
            else:
                cls.constructors.append(fn)
            return

        for child in node.named_children:
            self._collect_java(f, child, cls)

    @staticmethod
    def _java_import(f: SourceFile, node: Any) -> None:
        name = next((f.text(c) for c in node.named_children
                     if c.type in {"scoped_identifier", "identifier"}), "")
        is_static = any(c.type == "static" for c in node.children)
        is_star = any(c.type == "asterisk" for c in node.children)
        if is_static and is_star:
            f.static_stars.append(name)
        elif is_static:
            f.static_imports[name.rsplit(".", 1)[-1]] = (name.rsplit(".", 1)[0], line_of(node))
        elif is_star:
            f.star_imports.append(name)
        else:
            f.imports[name.rsplit(".", 1)[-1]] = (name, None, line_of(node))

    # -- edges ---------------------------------------------------------------

    def add_edge(self, source: Entity, target: Entity, kind: str, confidence: float,
                 line: int, reason: str) -> None:
        if source.id == target.id:
            return          # recursion does not make a function its own dependent
        key = (source.id, target.id, kind)
        edge = self.edges.get(key)
        if edge is None:
            self.edges[key] = Edge(source.id, target.id, kind, confidence, [line], reason)
            return
        if line not in edge.lines:
            edge.lines.append(line)
            edge.lines.sort()
        if confidence > edge.confidence:
            edge.confidence, edge.reason = confidence, reason

    def _link_overrides(self) -> None:
        for c in self.classes:
            for name, methods in c.methods.items():
                for m in methods:
                    if m.is_static or m.is_private or name == "__init__":
                        continue
                    for base in c.ancestors()[1:]:
                        matches = [b for b in base.methods.get(name, [])
                                   if not b.is_static and not b.is_private and self._same_arity(m, b)]
                        for b in matches:
                            self.add_edge(m.entity, b.entity, "OVERRIDES", OVERRIDE,
                                          m.entity.start_line,
                                          f"overrides {b.entity.qualified_name}")
                        if matches:
                            break

    @staticmethod
    def _same_arity(a: Func, b: Func) -> bool:
        # Python matches overrides by name alone; Java also needs the parameters.
        return a.entity.language == "python" or a.max_args == b.max_args


# ── Shared resolution logic ──────────────────────────────────────────────────

class Walker:
    """Walks one body, evaluating expressions to find out what they depend on."""

    def __init__(self, builder: GraphBuilder) -> None:
        self.b = builder
        self.file: SourceFile = None      # type: ignore[assignment]
        self.cls: Class | None = None
        self.owner: Entity = None         # type: ignore[assignment]
        self.muted = False                # evaluate types without recording edges

    def enter(self, file: SourceFile, cls: Class | None, owner: Entity) -> None:
        self.file, self.cls, self.owner = file, cls, owner

    def record(self, target: Entity, kind: str, confidence: float, node: Any, reason: str) -> None:
        if not self.muted:
            self.b.add_edge(self.owner, target, kind, confidence, line_of(node), reason)

    def method_ref(self, cls: Class, name: str, confidence: float,
                   dispatch: bool = True) -> FuncRef | None:
        funcs = cls.find_methods(name)
        if not funcs:
            return None
        return FuncRef(tuple(funcs), confidence, cls if dispatch else None)

    def record_call(self, ref: FuncRef, argc: int | None, node: Any) -> list[Func]:
        """Record CALLS edges for a resolved callee and everything it may dispatch to."""
        matching = [f for f in ref.funcs if f.accepts(argc)] or list(ref.funcs)
        ambiguous = len(matching) > 1
        for f in matching:
            conf = min(ref.confidence, OVERLOAD) if ambiguous else ref.confidence
            self.record(f.entity, "CALLS", conf, node,
                        "one of several overloads that fit this call" if ambiguous
                        else f"calls {f.entity.qualified_name}")
        if ref.receiver and not all(f.is_static or f.is_private for f in matching):
            for sub in ref.receiver.descendants():
                for f in sub.methods.get(matching[0].entity.name, []):
                    if f.accepts(argc) and not f.is_static:
                        self.record(f.entity, "CALLS", min(DISPATCH, ref.confidence), node,
                                    f"may reach {f.entity.qualified_name} at runtime, "
                                    f"through the type {ref.receiver.name}")
        return matching

    def call_by_name_only(self, name: str, argc: int | None, node: Any) -> None:
        """The receiver's type is unknown: fall back to the method name, at low confidence."""
        if name in COMMON_METHOD_NAMES:
            return
        found = [f for f in self.b.methods_by_name.get((self.file.language, name), [])
                 if f.accepts(argc)]
        if not found or len(found) > 3:
            return
        conf = NAME_UNIQUE if len(found) == 1 else NAME_FEW
        for f in found:
            self.record(f.entity, "CALLS", conf, node,
                        f"calls a method named {name}, but the object's type could not be determined")

    def instantiate(self, cls: Class, argc: int | None, node: Any) -> Instance:
        self.record(cls.entity, "INSTANTIATES", EXACT, node, f"creates {cls.name}")
        ctors = cls.constructors
        if not ctors and cls.entity.language == "python":
            ctors = cls.find_methods("__init__")
        if ctors:
            self.record_call(FuncRef(tuple(ctors), EXACT), argc, node)
        return Instance(cls)

    def reference(self, value: Any, node: Any) -> None:
        """Something was mentioned without being called: a callback, a type, ..."""
        if isinstance(value, FuncRef):
            conf = min(REFERENCE, value.confidence)
            for f in value.funcs:
                self.record(f.entity, "REFERENCES", conf, node,
                            f"passes or refers to {f.entity.qualified_name}")
        elif isinstance(value, ClassRef):
            self.record(value.cls.entity, "REFERENCES", REFERENCE, node,
                        f"refers to {value.cls.name}")

    def nearest(self, items: list[Any], path_of: Any) -> Any:
        """Same name defined twice: prefer the one closest to the current file."""
        here = self.file.path.split("/")

        def shared(item: Any) -> int:
            n = 0
            for a, b in zip(here, path_of(item).split("/")):
                if a != b:
                    break
                n += 1
            return n
        return max(items, key=shared)


# ── Python ───────────────────────────────────────────────────────────────────

class PythonWalker(Walker):

    # -- names and types -----------------------------------------------------

    def find_module(self, dotted: str) -> SourceFile | None:
        if dotted.startswith("/"):                       # from a relative import
            for root, f in self.b.py_modules.get(dotted[1:], []):
                if root == "":
                    return f
            return None
        candidates = self.b.py_modules.get(dotted, [])
        here = posixpath.dirname(self.file.path)
        reachable = [(r, f) for r, f in candidates
                     if r == "" or here == r or here.startswith(r + "/")]
        if reachable:
            return max(reachable, key=lambda rf: len(rf[0]))[1]
        if not candidates or dotted.split(".")[0] in sys.stdlib_module_names:
            return None
        return self.nearest(candidates, lambda rf: rf[1].path)[1]

    def module(self, dotted: str) -> Any:
        f = self.find_module(dotted)
        if f:
            return Module(dotted, f)
        prefix = dotted.lstrip("/") + "."
        if any(m.startswith(prefix) for m in self.b.py_modules):
            return Module(dotted, None)                  # package without __init__.py
        return EXTERNAL

    def module_member(self, mod: Module, name: str, seen: frozenset = frozenset()) -> Any:
        if mod.file:
            found = self.module_name(mod.file, name, seen)
            if found is not None:
                return found
        sep = "" if mod.dotted == "/" else "."
        sub = self.module(f"{mod.dotted}{sep}{name}")
        return None if sub is EXTERNAL else sub

    def imported(self, spec: tuple[str, str | None, int], seen: frozenset = frozenset()) -> Any:
        mod = self.module(spec[0])
        if spec[1] is None or mod is EXTERNAL:
            return mod
        return self.module_member(mod, spec[1], seen)

    def module_name(self, f: SourceFile, name: str, seen: frozenset = frozenset()) -> Any:
        """Look a name up in a module's global scope, following re-exports."""
        if (f.path, name) in seen:
            return None
        seen = seen | {(f.path, name)}
        if name in f.functions:
            return FuncRef((f.functions[name],), EXACT)
        if name in f.classes:
            return ClassRef(f.classes[name])
        current, self.file = self.file, f                # imports resolve relative to f
        try:
            if name in f.imports:
                return self.imported(f.imports[name], seen)
            for star in f.star_imports:
                mod = self.module(star)
                if isinstance(mod, Module) and mod.file:
                    found = self.module_name(mod.file, name, seen)
                    if found is not None:
                        return found
        finally:
            self.file = current
        return None

    def lookup(self, name: str, env: dict) -> Any:
        if name in env:
            return env[name]
        found = self.module_name(self.file, name)
        return EXTERNAL if found is None else found

    def type_of(self, node: Any, env: dict) -> Any:
        """Turn a type annotation into a value of that type."""
        if node is None:
            return None
        if node.type == "type":
            return self.type_of(node.named_children[0], env) if node.named_children else None
        if node.type in {"identifier", "attribute"}:
            ref = self.ev(node, env, callee=True)
            return Instance(ref.cls) if isinstance(ref, ClassRef) else (
                EXTERNAL if ref is EXTERNAL else None)
        if node.type == "string":                        # forward reference: "Cart"
            name = self.file.text(node).strip("\"' ")
            ref = self.lookup(name, env) if name.isidentifier() else None
            return Instance(ref.cls) if isinstance(ref, ClassRef) else None
        if node.type == "binary_operator":               # Cart | None
            for side in ("left", "right"):
                t = self.type_of(node.child_by_field_name(side), env)
                if isinstance(t, (Instance, Container)):
                    return t
            return None
        if node.type in {"generic_type", "subscript"}:
            parts = node.named_children
            base = self.file.text(parts[0]).split(".")[-1]
            args = parts[1].named_children if parts[1].type == "type_parameter" else parts[1:]
            if not args:
                return None
            inner = [self.type_of(a, env) for a in args]
            if base in {"Optional", "Union", "Annotated", "Awaitable"}:
                return next((t for t in inner if isinstance(t, (Instance, Container))), None)
            return Container(inner[-1] if base.lower() in {"dict", "mapping", "defaultdict"} else inner[0])
        return None

    # -- linking -------------------------------------------------------------

    def link_bases(self, c: Class) -> None:
        self.enter(c.file, c, c.entity)
        for node in c.base_nodes:
            target = node.named_children[0] if node.type == "subscript" else node
            self.muted = True
            ref = self.ev(target, {}, callee=True)
            self.muted = False
            if isinstance(ref, ClassRef) and ref.cls is not c:
                c.bases.append(ref.cls)
                ref.cls.subclasses.append(c)
                self.record(ref.cls.entity, "INHERITS", EXACT, node, f"extends {ref.cls.name}")

    def collect_fields(self, c: Class) -> None:
        """Learn field types from class-level annotations and `self.x = ...`."""
        self.enter(c.file, c, c.entity)
        self.muted = True
        try:
            for stmt in c.node.child_by_field_name("body").named_children:
                a = stmt.named_children[0] if stmt.type == "expression_statement" and stmt.named_children else None
                if a is not None and a.type == "assignment" and a.child_by_field_name("left").type == "identifier":
                    name = self.file.text(a.child_by_field_name("left"))
                    t = self.type_of(a.child_by_field_name("type"), {})
                    right = a.child_by_field_name("right")
                    c.fields[name] = t if t is not None or right is None else self.ev(right, {})
            for methods in list(c.methods.values()):
                for m in methods:
                    env = self.function_env(m.node, {}, m)
                    self._self_assignments(m.node.child_by_field_name("body"), env, c)
        finally:
            self.muted = False

    def _self_assignments(self, node: Any, env: dict, c: Class) -> None:
        if node.type == "assignment":
            left = node.child_by_field_name("left")
            if (left.type == "attribute"
                    and self.file.text(left.child_by_field_name("object")) == "self"):
                name = self.file.text(left.child_by_field_name("attribute"))
                t = self.type_of(node.child_by_field_name("type"), env)
                right = node.child_by_field_name("right")
                if t is None and right is not None:
                    t = self.ev(right, env)
                if c.fields.get(name) is None:
                    c.fields[name] = t
        for child in node.named_children:
            self._self_assignments(child, env, c)

    def walk_imports(self, f: SourceFile) -> None:
        self.enter(f, None, f.entity)
        for _, (module, name, line) in f.imports.items():
            value = self.imported((module, name, line))
            target = None
            if isinstance(value, FuncRef):
                target = value.funcs[0].entity
            elif isinstance(value, ClassRef):
                target = value.cls.entity
            elif isinstance(value, Module) and value.file:
                target = value.file.entity
            if target:
                self.b.add_edge(f.entity, target, "IMPORTS", EXACT, line, f"imports {target.name}")

    def walk_file(self, f: SourceFile) -> None:
        self.enter(f, None, f.entity)
        env: dict = {}
        for child in f.root.named_children:
            self.ev(child, env)

    def walk_class(self, c: Class) -> None:
        self.enter(c.file, c, c.entity)
        for d in c.decorators:
            self.ev_decorator(d, {})
        env: dict = {}
        for child in c.node.child_by_field_name("body").named_children:
            self.ev(child, env)

    def walk_function(self, fn: Func) -> None:
        self.enter(fn.file, fn.cls, fn.entity)
        for d in fn.decorators:
            self.ev_decorator(d, {})
        env = self.function_env(fn.node, {}, fn)
        self.ev(fn.node.child_by_field_name("body"), env)

    def ev_decorator(self, node: Any, env: dict) -> None:
        for child in node.named_children:
            self.ev(child, env)

    def function_env(self, node: Any, outer: dict, fn: Func | None) -> dict:
        """Names visible inside a function: its parameters hide outer names."""
        env = dict(outer)
        params = node.child_by_field_name("parameters")
        first = True
        for p in (params.named_children if params else []):
            if p.type in {"comment", "keyword_separator", "positional_separator"}:
                continue
            name_node = p.child_by_field_name("name") or (
                p.named_children[0] if p.type == "typed_parameter" else p)
            annotation = p.child_by_field_name("type")
            value = self.type_of(annotation, outer)
            if annotation is not None:
                self.ev(annotation, outer)
            default = p.child_by_field_name("value")
            if default is not None:
                self.ev(default, outer)
            if first and fn and fn.cls and not fn.is_static:
                value = Instance(fn.cls)
            first = False
            name = self.file.text(name_node).lstrip("*")
            if name_node.type in {"list_splat_pattern", "dictionary_splat_pattern"}:
                value = Container(value)
            env[name] = value
        returns = node.child_by_field_name("return_type")
        if returns is not None:
            self.ev(returns, outer)
        return env

    # -- expressions ---------------------------------------------------------

    def ev(self, node: Any, env: dict, callee: bool = False) -> Any:
        """Evaluate a node: record its dependencies, return what it evaluates to."""
        kind = node.type

        if kind == "identifier":
            value = self.lookup(self.file.text(node), env)
            if not callee:
                self.reference(value, node)
            return value

        if kind == "attribute":
            return self.ev_attribute(node, env, callee)
        if kind == "call":
            return self.ev_call(node, env)

        if kind == "assignment":
            left = node.child_by_field_name("left")
            annotation = node.child_by_field_name("type")
            right = node.child_by_field_name("right")
            value = self.ev(right, env) if right is not None else None
            if annotation is not None:
                self.ev(annotation, env)
                value = self.type_of(annotation, env) or value
            self.bind(left, value, env)
            return value
        if kind == "named_expression":
            value = self.ev(node.child_by_field_name("value"), env)
            self.bind(node.child_by_field_name("name"), value, env)
            return value
        if kind in {"for_statement", "for_in_clause"}:
            value = self.ev(node.child_by_field_name("right"), env)
            self.bind(node.child_by_field_name("left"),
                      value.element if isinstance(value, Container) else None, env)
            for field_name in ("body", "alternative"):
                child = node.child_by_field_name(field_name)
                if child is not None:
                    self.ev(child, env)
            return None
        if kind == "as_pattern":                         # with open() as f / except X as e
            value = self.ev(node.named_children[0], env)
            if isinstance(value, ClassRef):
                value = Instance(value.cls)
            alias = node.child_by_field_name("alias")
            if alias is not None and alias.named_children:
                self.bind(alias.named_children[0], value, env)
            return value

        if kind in {"list_comprehension", "set_comprehension", "generator_expression",
                    "dictionary_comprehension"}:
            inner = dict(env)
            body = node.child_by_field_name("body")
            for child in node.named_children:            # `for` clauses bind names first
                if child != body:
                    self.ev(child, inner)
            return Container(self.ev(body, inner))
        if kind == "lambda":
            inner = self.function_env(node, env, None)
            self.ev(node.child_by_field_name("body"), inner)
            return EXTERNAL

        if kind in {"function_definition", "class_definition", "decorated_definition"}:
            return self.ev_definition(node, env)
        if kind in {"import_statement", "import_from_statement"}:
            if self.owner.kind != "file":                # import inside a function
                names: dict = {}
                self.b._python_import(self.file, node, names, [])
                for alias, spec in names.items():
                    env[alias] = self.imported(spec)
            return None

        if kind in {"parenthesized_expression", "await", "expression_statement"}:
            value = None
            for child in node.named_children:
                value = self.ev(child, env)
            return value
        if kind == "keyword_argument":
            return self.ev(node.child_by_field_name("value"), env)
        if kind == "conditional_expression":
            values = [self.ev(c, env) for c in node.named_children]
            return next((v for v in (values[0], values[-1])
                         if isinstance(v, (Instance, Container))), None)
        if kind in {"list", "tuple", "set"}:
            values = [self.ev(c, env) for c in node.named_children]
            return Container(values[0] if values else None)
        if kind == "subscript":
            value = self.ev(node.child_by_field_name("value"), env)
            for s in node.children_by_field_name("subscript"):
                self.ev(s, env)
            return value.element if isinstance(value, Container) else None

        for child in node.named_children:
            self.ev(child, env)
        if kind in {"string", "integer", "float", "true", "false", "none", "dictionary",
                    "concatenated_string", "comparison_operator", "not_operator"}:
            return EXTERNAL
        return None

    def ev_definition(self, node: Any, env: dict) -> None:
        """A def/class met while walking a body."""
        inner = node.child_by_field_name("definition") if node.type == "decorated_definition" else node
        if self.owner.kind in {"file", "class"}:
            return          # it is its own entity and is walked separately
        # Nested function or local class: code_parser keeps it inside the outer
        # function, so its dependencies belong to the outer function too.
        if node.type == "decorated_definition":
            for d in node.children:
                if d.type == "decorator":
                    self.ev_decorator(d, env)
        env[self.file.text(inner.child_by_field_name("name"))] = EXTERNAL
        body = inner.child_by_field_name("body")
        if inner.type == "function_definition":
            self.ev(body, self.function_env(inner, env, None))
        else:
            supers = inner.child_by_field_name("superclasses")
            if supers is not None:
                self.ev(supers, env)
            self.ev(body, dict(env))

    def bind(self, target: Any, value: Any, env: dict) -> None:
        if target.type == "identifier":
            env[self.file.text(target)] = value
        elif target.type in {"pattern_list", "tuple_pattern", "list_pattern"}:
            for child in target.named_children:
                self.bind(child, None, env)
        elif target.type in {"attribute", "subscript"}:
            self.ev(target.named_children[0], env)

    def member(self, obj: Any, name: str) -> Any:
        if isinstance(obj, Instance):
            ref = self.method_ref(obj.cls, name, EXACT if obj.cls is self.cls else TYPED)
            return ref or obj.cls.find_field(name) or EXTERNAL
        if isinstance(obj, ClassRef):
            if name in obj.cls.inner:
                return ClassRef(obj.cls.inner[name])
            return self.method_ref(obj.cls, name, EXACT, dispatch=False) or obj.cls.find_field(name) or EXTERNAL
        if isinstance(obj, Module):
            found = self.module_member(obj, name)
            return EXTERNAL if found is None else found
        if obj is EXTERNAL:
            return EXTERNAL
        return None

    def ev_attribute(self, node: Any, env: dict, callee: bool) -> Any:
        obj_node = node.child_by_field_name("object")
        name = self.file.text(node.child_by_field_name("attribute"))
        obj = self.ev(obj_node, env, callee=not isinstance(self._peek(obj_node, env), ClassRef))
        value = self.member(obj, name)
        if isinstance(value, FuncRef) and any(f.is_property for f in value.funcs):
            getter = next(f for f in value.funcs if f.is_property)
            ref = FuncRef((getter,), value.confidence, value.receiver)
            self.record_call(ref, None, node)            # reading a property runs it
            return self.return_type(getter)
        if not callee:
            self.reference(value, node)
        return value

    def _peek(self, node: Any, env: dict) -> Any:
        return self.lookup(self.file.text(node), env) if node.type == "identifier" else None

    def ev_call(self, node: Any, env: dict) -> Any:
        fn_node = node.child_by_field_name("function")
        args = node.child_by_field_name("arguments")
        arg_nodes = [a for a in args.named_children if a.type != "comment"]
        argc: int | None = len(arg_nodes)
        if args.type == "generator_expression":
            argc = 1
        elif any(a.type in {"list_splat", "dictionary_splat"} for a in arg_nodes):
            argc = None

        # super().method()
        if (fn_node.type == "attribute" and self.cls
                and self.file.text(fn_node.child_by_field_name("object")).startswith("super(")):
            name = self.file.text(fn_node.child_by_field_name("attribute"))
            for a in arg_nodes:
                self.ev(a, env)
            for base in self.cls.ancestors()[1:]:
                if name in base.methods:
                    funcs = self.record_call(FuncRef(tuple(base.methods[name]), EXACT), argc, node)
                    return self.return_type(funcs[0])
            return None

        value = self.ev(fn_node, env, callee=True)
        arg_values = ([self.ev(args, env)] if args.type == "generator_expression"
                      else [self.ev(a, env) for a in arg_nodes])

        if isinstance(value, FuncRef):
            # Cart.total(cart) passes self explicitly
            funcs = self.record_call(value, argc, node)
            return self.return_type(funcs[0])
        if isinstance(value, ClassRef):
            return self.instantiate(value.cls, argc, node)
        if isinstance(value, Instance):                  # obj() runs __call__
            ref = self.method_ref(value.cls, "__call__", TYPED)
            if ref:
                return self.return_type(self.record_call(ref, argc, node)[0])
            return None
        if value is EXTERNAL and fn_node.type == "identifier":
            if self.file.text(fn_node) in {"sorted", "list", "tuple", "set", "reversed", "iter"} and arg_values:
                return arg_values[0] if isinstance(arg_values[0], Container) else None
            return None
        if value is None and fn_node.type == "attribute":
            obj = self._silently(fn_node.child_by_field_name("object"), env)
            name = self.file.text(fn_node.child_by_field_name("attribute"))
            if isinstance(obj, Container):
                if name in ELEMENT_METHODS:
                    return obj.element
                return obj if name in SAME_CONTAINER_METHODS else None
            self.call_by_name_only(name, argc, node)
        return None

    def _silently(self, node: Any, env: dict) -> Any:
        was, self.muted = self.muted, True
        try:
            return self.ev(node, dict(env))
        finally:
            self.muted = was

    def return_type(self, fn: Func) -> Any:
        annotation = fn.node.child_by_field_name("return_type")
        if annotation is None:
            return None
        current, muted = self.file, self.muted
        self.file, self.muted = fn.file, True            # names resolve where fn is defined
        try:
            return self.type_of(annotation, {})
        finally:
            self.file, self.muted = current, muted


# ── Java ─────────────────────────────────────────────────────────────────────

class JavaWalker(Walker):

    # -- names and types -----------------------------------------------------

    def by_qualified_name(self, name: str) -> Class | None:
        found = self.b.java_classes.get(name)
        return self.nearest(found, lambda c: c.file.path) if found else None

    def find_class(self, name: str) -> Class | None:
        """Resolve a class name the way javac does: nested, file, import, package, *."""
        if "." in name:
            exact = self.by_qualified_name(name)
            if exact:
                return exact
            head, rest = name.split(".", 1)
            c = self.find_class(head)
            for part in rest.split("."):
                c = next((a.inner[part] for a in c.ancestors() if part in a.inner), None) if c else None
            return c

        c = self.cls
        while c:
            if c.name == name:
                return c
            for a in c.ancestors():
                if name in a.inner:
                    return a.inner[name]
            c = c.outer
        if name in self.file.classes:
            return self.file.classes[name]
        if name in self.file.imports:
            return self.by_qualified_name(self.file.imports[name][0])
        package = self.file.package
        same_package = self.by_qualified_name(f"{package}.{name}" if package else name)
        if same_package:
            return same_package
        for star in self.file.star_imports:
            found = self.by_qualified_name(f"{star}.{name}")
            if found:
                return found
        return None

    def type_of(self, node: Any) -> Any:
        if node is None:
            return None
        if node.type == "annotated_type":
            return self.type_of(node.named_children[-1])
        if node.type in {"type_identifier", "scoped_type_identifier"}:
            name = self.file.text(node)
            c = self.find_class(name)
            if c:
                return Instance(c)
            if name == "var" or re.fullmatch(r"[A-Z][0-9]?", name):
                return None                              # inferred, or a type variable
            return EXTERNAL
        if node.type == "generic_type":
            base = self.type_of(node.named_children[0])
            if isinstance(base, Instance):
                return base
            args = node.named_children[-1].named_children
            return Container(self.type_of(args[-1]) if args else None)
        if node.type == "wildcard":
            return self.type_of(node.named_children[-1]) if node.named_children else None
        if node.type == "array_type":
            return Container(self.type_of(node.child_by_field_name("element")))
        return EXTERNAL

    def mention_type(self, node: Any) -> None:
        """Record REFERENCES to every project class named in a type."""
        if node is None:
            return
        if node.type in {"type_identifier", "scoped_type_identifier"}:
            c = self.find_class(self.file.text(node))
            if c:
                self.reference(ClassRef(c), node)
            return
        for child in node.named_children:
            self.mention_type(child)

    # -- linking -------------------------------------------------------------

    def link_bases(self, c: Class) -> None:
        self.enter(c.file, c.outer, c.entity)
        for node in c.base_nodes:
            t = self.type_of(node)
            if isinstance(t, Instance) and t.cls is not c:
                c.bases.append(t.cls)
                t.cls.subclasses.append(c)
                self.record(t.cls.entity, "INHERITS", EXACT, node, f"extends {t.cls.name}")

    def collect_fields(self, c: Class) -> None:
        self.enter(c.file, c, c.entity)
        for p in self._parameters(c.node):               # record components
            c.fields[self._param_name(p)] = self.type_of(p.child_by_field_name("type"))
        for node in self._members(c):
            if node.type in {"field_declaration", "constant_declaration"}:
                t = self.type_of(node.child_by_field_name("type"))
                for d in node.children_by_field_name("declarator"):
                    c.fields[self.file.text(d.child_by_field_name("name"))] = t
            elif node.type == "enum_constant":
                c.fields[self.file.text(node.child_by_field_name("name"))] = Instance(c)

    @staticmethod
    def _members(c: Class) -> list[Any]:
        body = c.node.child_by_field_name("body")
        out = []
        for child in (body.named_children if body else []):
            out.extend(child.named_children if child.type == "enum_body_declarations" else [child])
        return out

    @staticmethod
    def _parameters(node: Any) -> list[Any]:
        params = node.child_by_field_name("parameters")
        return [p for p in (params.named_children if params else [])
                if p.type in {"formal_parameter", "spread_parameter"}]

    def _param_name(self, p: Any) -> str:
        name = p.child_by_field_name("name")
        if name is None:                                 # String... args
            name = next(d for d in p.named_children if d.type == "variable_declarator")
            name = name.child_by_field_name("name")
        return self.file.text(name)

    def _bind_parameters(self, node: Any, env: dict) -> None:
        for p in self._parameters(node):
            if p.type == "spread_parameter":
                type_node = next(c for c in p.named_children
                                 if c.type not in {"modifiers", "variable_declarator"})
                env[self._param_name(p)] = Container(self.type_of(type_node))
            else:
                type_node = p.child_by_field_name("type")
                env[self._param_name(p)] = self.type_of(type_node)
            self.mention_type(type_node)

    def walk_imports(self, f: SourceFile) -> None:
        self.enter(f, None, f.entity)
        for _, (name, _, line) in f.imports.items():
            c = self.by_qualified_name(name)
            if c:
                self.b.add_edge(f.entity, c.entity, "IMPORTS", EXACT, line, f"imports {c.name}")
        for method, (owner, line) in f.static_imports.items():
            c = self.by_qualified_name(owner)
            for fn in (c.find_methods(method) if c else []):
                self.b.add_edge(f.entity, fn.entity, "IMPORTS", EXACT, line, f"imports {method}")

    def walk_file(self, f: SourceFile) -> None:
        pass        # Java has no code outside classes

    def walk_class(self, c: Class) -> None:
        """Field initialisers, static blocks and enum constants belong to the class."""
        self.enter(c.file, c, c.entity)
        self._bind_parameters(c.node, {})
        for node in self._members(c):
            if node.type in {"field_declaration", "constant_declaration", "static_initializer",
                             "block"}:
                self.ev(node, {})
            elif node.type == "enum_constant":
                args = node.child_by_field_name("arguments")
                if args is not None:
                    for a in args.named_children:
                        self.ev(a, {})
                    if c.constructors:
                        # Same class: creating the constants runs the constructor.
                        self.record_call(FuncRef(tuple(c.constructors), EXACT),
                                         len(args.named_children), node)

    def walk_function(self, fn: Func) -> None:
        self.enter(fn.file, fn.cls, fn.entity)
        self.mention_type(fn.node.child_by_field_name("type"))
        env: dict = {}
        self._bind_parameters(fn.node, env)
        body = fn.node.child_by_field_name("body")
        if body is not None:
            self.ev(body, env)

    # -- expressions ---------------------------------------------------------

    def args(self, node: Any, env: dict, lambda_type: Any = None) -> int:
        arguments = node.child_by_field_name("arguments")
        if arguments is None:
            return 0
        nodes = [a for a in arguments.named_children if "comment" not in a.type]
        for a in nodes:
            if a.type == "lambda_expression":
                self.ev_lambda(a, env, lambda_type)
            else:
                self.ev(a, env)
        return len(nodes)

    def ev(self, node: Any, env: dict) -> Any:
        kind = node.type

        if kind == "identifier":
            name = self.file.text(node)
            if name in env:
                return env[name]
            c = self.cls
            while c:
                if any(name in a.fields for a in c.ancestors()):
                    return c.find_field(name)
                c = c.outer
            found = self.find_class(name)
            if found:
                return ClassRef(found)
            return EXTERNAL if name[:1].isupper() else None
        if kind == "this":
            return Instance(self.cls) if self.cls else None
        if kind == "field_access":
            return self.ev_field_access(node, env)
        if kind == "method_invocation":
            return self.ev_invocation(node, env)

        if kind == "object_creation_expression":
            type_node = node.child_by_field_name("type")
            t = self.type_of(type_node)
            argc = self.args(node, env)
            body = next((c for c in node.named_children if c.type == "class_body"), None)
            if isinstance(t, Instance):
                self.instantiate(t.cls, argc, node)
            if body is not None:                         # anonymous class
                self.ev(body, dict(env))
            return t
        if kind == "explicit_constructor_invocation":    # this(...) / super(...)
            argc = self.args(node, env)
            which = node.child_by_field_name("constructor")
            if self.cls:
                owners = [self.cls] if which is not None and which.type == "this" else self.cls.bases
                for owner in owners:
                    if owner.constructors:
                        self.record_call(FuncRef(tuple(owner.constructors), EXACT), argc, node)
            return None
        if kind == "method_reference":
            return self.ev_method_reference(node, env)
        if kind == "lambda_expression":
            return self.ev_lambda(node, env, None)

        if kind in {"local_variable_declaration", "field_declaration", "constant_declaration"}:
            type_node = node.child_by_field_name("type")
            declared = self.type_of(type_node)
            self.mention_type(type_node)
            for d in node.children_by_field_name("declarator"):
                value = d.child_by_field_name("value")
                actual = self.ev(value, env) if value is not None else None
                if kind == "local_variable_declaration":
                    env[self.file.text(d.child_by_field_name("name"))] = (
                        actual if declared is None else declared)
            return None
        if kind == "enhanced_for_statement":
            type_node = node.child_by_field_name("type")
            self.mention_type(type_node)
            value = self.ev(node.child_by_field_name("value"), env)
            declared = self.type_of(type_node)
            if declared is None and isinstance(value, Container):
                declared = value.element
            env[self.file.text(node.child_by_field_name("name"))] = declared
            self.ev(node.child_by_field_name("body"), env)
            return None
        if kind == "resource" and node.child_by_field_name("name") is not None:
            type_node = node.child_by_field_name("type")
            self.mention_type(type_node)
            value = self.ev(node.child_by_field_name("value"), env)
            env[self.file.text(node.child_by_field_name("name"))] = self.type_of(type_node) or value
            return None
        if kind in {"instanceof_expression", "type_pattern"}:
            for child in node.named_children:
                if "type" in child.type:
                    self.mention_type(child)
                elif child.type != "identifier" or child == node.child_by_field_name("left"):
                    self.ev(child, env)
            name, right = node.child_by_field_name("name"), node.child_by_field_name("right")
            if name is not None and right is not None:   # if (x instanceof Cart c)
                env[self.file.text(name)] = self.type_of(right)
            elif kind == "type_pattern" and len(node.named_children) == 2:
                env[self.file.text(node.named_children[1])] = self.type_of(node.named_children[0])
            return None
        if kind == "catch_formal_parameter":
            name = node.child_by_field_name("name")
            types = next((c for c in node.named_children if c.type == "catch_type"), None)
            self.mention_type(types)
            if types is not None and len(types.named_children) == 1:
                env[self.file.text(name)] = self.type_of(types.named_children[0])
            else:
                env[self.file.text(name)] = None
            return None
        if kind == "method_declaration":                 # inside an anonymous class
            inner = dict(env)
            self._bind_parameters(node, inner)
            body = node.child_by_field_name("body")
            if body is not None:
                self.ev(body, inner)
            return None

        if kind == "cast_expression":
            type_node = node.child_by_field_name("type")
            self.mention_type(type_node)
            self.ev(node.child_by_field_name("value"), env)
            return self.type_of(type_node)
        if kind == "parenthesized_expression":
            value = None
            for child in node.named_children:
                value = self.ev(child, env)
            return value
        if kind == "ternary_expression":
            self.ev(node.child_by_field_name("condition"), env)
            a = self.ev(node.child_by_field_name("consequence"), env)
            b = self.ev(node.child_by_field_name("alternative"), env)
            return a if isinstance(a, (Instance, Container)) else b
        if kind == "array_access":
            value = self.ev(node.child_by_field_name("array"), env)
            self.ev(node.child_by_field_name("index"), env)
            return value.element if isinstance(value, Container) else None
        if kind == "assignment_expression":
            self.ev(node.child_by_field_name("left"), env)
            return self.ev(node.child_by_field_name("right"), env)
        if kind == "class_literal":                      # Cart.class
            self.mention_type(node)
            return EXTERNAL

        for child in node.named_children:
            self.ev(child, env)
        return EXTERNAL if kind.endswith("_literal") or kind in {"true", "false"} else None

    def ev_field_access(self, node: Any, env: dict) -> Any:
        obj_node, name = node.child_by_field_name("object"), self.file.text(node.child_by_field_name("field"))
        if obj_node.type == "super":
            return self.cls.find_field(name) if self.cls else None
        # com.shop.Cart written out in full
        full = self.find_class(self.file.text(node)) if re.fullmatch(r"[\w.]+", self.file.text(node)) else None
        if full and self.file.text(obj_node) not in env:
            return ClassRef(full)
        obj = self.ev(obj_node, env)
        if name == "this":
            return Instance(obj.cls) if isinstance(obj, ClassRef) else None
        if isinstance(obj, (Instance, ClassRef)):
            return obj.cls.find_field(name)
        return EXTERNAL if obj is EXTERNAL else None

    def ev_invocation(self, node: Any, env: dict) -> Any:
        name = self.file.text(node.child_by_field_name("name"))
        obj_node = node.child_by_field_name("object")

        if obj_node is None:                             # total()
            argc = self.args(node, env)
            c = self.cls
            while c:
                ref = self.method_ref(c, name, EXACT)
                if ref:
                    return self.finish_call(ref, argc, node)
                c = c.outer
            owners = [self.file.static_imports[name][0]] if name in self.file.static_imports else []
            for owner in owners + self.file.static_stars:
                found = self.by_qualified_name(owner)
                ref = self.method_ref(found, name, EXACT, dispatch=False) if found else None
                if ref:
                    return self.finish_call(ref, argc, node)
            return None

        if obj_node.type == "super":
            argc = self.args(node, env)
            for base in (self.cls.ancestors()[1:] if self.cls else []):
                if name in base.methods:
                    return self.finish_call(FuncRef(tuple(base.methods[name]), EXACT), argc, node)
            return None

        obj = self.ev(obj_node, env)
        argc = self.args(node, env, obj.element if isinstance(obj, Container) else None)
        if isinstance(obj, ClassRef):
            self.reference(obj, obj_node)
            ref = self.method_ref(obj.cls, name, EXACT, dispatch=False)
            return self.finish_call(ref, argc, node) if ref else None
        if isinstance(obj, Instance):
            ref = self.method_ref(obj.cls, name, EXACT if obj.cls is self.cls else TYPED)
            return self.finish_call(ref, argc, node) if ref else None
        if isinstance(obj, Container):
            if name in ELEMENT_METHODS:
                return obj.element
            return obj if name in SAME_CONTAINER_METHODS else None
        if obj is None:
            self.call_by_name_only(name, argc, node)
            return None
        return None

    def finish_call(self, ref: FuncRef, argc: int, node: Any) -> Any:
        fn = self.record_call(ref, argc, node)[0]
        file, cls = self.file, self.cls
        self.file, self.cls = fn.file, fn.cls            # names resolve where fn is defined
        try:
            return self.type_of(fn.node.child_by_field_name("type"))
        finally:
            self.file, self.cls = file, cls

    def ev_method_reference(self, node: Any, env: dict) -> Any:
        left, right = node.named_children[0], node.children[-1]
        name = self.file.text(right)
        if left.type == "super":
            owner, dispatch = (self.cls.bases[0] if self.cls and self.cls.bases else None), False
        else:
            value = self.type_of(left) if "type" in left.type else self.ev(left, env)
            owner, dispatch = getattr(value, "cls", None), True
        if owner is None:
            return EXTERNAL
        if name == "new":
            self.record(owner.entity, "INSTANTIATES", EXACT, node, f"creates {owner.name}")
            for ctor in owner.constructors:
                self.record(ctor.entity, "REFERENCES", REFERENCE, node, f"refers to {owner.name}::new")
            return EXTERNAL
        ref = self.method_ref(owner, name, EXACT, dispatch)
        if ref:
            self.reference(ref, node)
            for sub in owner.descendants() if dispatch else []:
                for f in sub.methods.get(name, []):
                    self.record(f.entity, "REFERENCES", DISPATCH, node,
                                f"may reach {f.entity.qualified_name} at runtime, through {owner.name}")
        return EXTERNAL

    def ev_lambda(self, node: Any, env: dict, param_type: Any) -> Any:
        inner = dict(env)
        params = node.child_by_field_name("parameters")
        if params.type == "identifier":
            inner[self.file.text(params)] = param_type
        elif params.type == "inferred_parameters":
            names = params.named_children
            for p in names:
                inner[self.file.text(p)] = param_type if len(names) == 1 else None
        else:
            self._bind_parameters(node, inner)
        self.ev(node.child_by_field_name("body"), inner)
        return EXTERNAL


def build_graph(project_dir: str | Path) -> CodeGraph:
    """Parse every supported file under project_dir and return its dependency graph."""
    return GraphBuilder().build(Path(project_dir))
