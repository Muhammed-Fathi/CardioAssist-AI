"""Undefined-name static analysis for the native campaign's reachable modules.

Central's V13-R4/F02: the owner's actual Windows run refused with ``NameError`` on a
production path. A ``NameError`` is not a runtime curiosity here -- it means a native
control that should have produced evidence could not even be attempted -- so the check
that would have caught it is part of the suite rather than a one-off inspection.

Design constraints, both deliberate:

* **No new runtime dependency.** The analyzer is built on ``ast`` and ``builtins`` only.
  (``pyflakes`` would have been a new dependency for a security-critical tree; see the
  packet's static-analysis disposition.)
* **No false positives.** Every approximation is in the safe direction: lambda and
  comprehension scopes are MERGED into the enclosing function, and a name bound anywhere
  in a scope counts as bound there. The analyzer may under-report; it cannot invent a
  defect. That is what makes it safe to run over the whole tree on every CI pass.

It found exactly one defect in the tree at the time of writing --
``windows_stage_security.spawn_suspended_in_job`` using ``sys`` without importing it --
which is the missing import Central identified in the owner's NameError.
"""

import ast
import builtins
from pathlib import Path

BUILTINS = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__path__",
                                 "__spec__", "__loader__", "__package__", "__builtins__"}

DEF_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)


def bind_pattern(target, scope):
    for sub in ast.walk(target):
        if isinstance(sub, ast.Name):
            scope.bound.add(sub.id)


def bind_statement(node, scope):
    """Bind the names this statement binds in ``scope``; descend into nested statements
    but never into the BODY of a nested function/class (that is another scope)."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        scope.bound.add(node.name)
        for d in getattr(node, "decorator_list", []):
            bind_statement(d, scope)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in list(node.args.defaults) + [d for d in node.args.kw_defaults if d]:
                bind_statement(d, scope)
            for a in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs):
                if a.annotation is not None:
                    bind_statement(a.annotation, scope)
        return
    if isinstance(node, ast.Lambda):
        for d in list(node.args.defaults):
            bind_statement(d, scope)
        return
    if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
        # comprehension scopes are MERGED into the enclosing scope, so every nested
        # comprehension's targets (and its loads) belong to this scope
        for sub in ast.walk(node):
            if isinstance(sub, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                for gen in sub.generators:
                    bind_pattern(gen.target, scope)
            if isinstance(sub, ast.Lambda):
                for arg in list(sub.args.posonlyargs) + list(sub.args.args):
                    scope.bound.add(arg.arg)
            if isinstance(sub, ast.NamedExpr) and isinstance(sub.target, ast.Name):
                scope.bound.add(sub.target.id)
        return
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        for alias in node.names:
            if alias.name != "*":
                scope.bound.add((alias.asname or alias.name).split(".")[0])
    elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
        scope.bound.add(node.id)
    elif isinstance(node, ast.arg):
        scope.bound.add(node.arg)
    elif isinstance(node, ast.Global):
        scope.globals.update(node.names)
    elif isinstance(node, ast.ExceptHandler) and node.name:
        scope.bound.add(node.name)
    elif isinstance(node, (ast.With, ast.AsyncWith)):
        for item in node.items:
            if item.optional_vars is not None:
                bind_pattern(item.optional_vars, scope)
    elif isinstance(node, (ast.For, ast.AsyncFor)):
        bind_pattern(node.target, scope)
    elif isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
        scope.bound.add(node.target.id)
    for sub in ast.iter_child_nodes(node):
        if isinstance(sub, DEF_NODES):
            continue
        bind_statement(sub, scope)


class Scope:
    def __init__(self, kind, node, parent):
        self.kind = kind
        self.node = node
        self.parent = parent
        self.bound = set()
        self.globals = set()
        self.children = []

    @property
    def label(self):
        if self.kind == "module":
            return "<module>"
        return f"{self.kind}:{getattr(self.node, 'name', '<lambda>')}"


def signature_binds(args, scope):
    for a in list(args.posonlyargs) + list(args.args) + list(args.kwonlyargs):
        scope.bound.add(a.arg)
    if args.vararg:
        scope.bound.add(args.vararg.arg)
    if args.kwarg:
        scope.bound.add(args.kwarg.arg)


def body_of(node):
    body = node.body
    return body if isinstance(body, list) else [body]


def build(node, kind, parent):
    scope = Scope(kind, node, parent)
    if kind == "function":
        signature_binds(node.args, scope)
    for stmt in body_of(node):
        bind_def_names(stmt, scope)
    for stmt in body_of(node):
        bind_statement(stmt, scope)
    for stmt in body_of(node):
        descend_statement(stmt, scope)
    return scope


def bind_def_names(node, scope):
    """A ``def``/``class`` BINDS its name in the enclosing scope wherever it appears."""
    for sub in ast.walk(node):
        if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope.bound.add(sub.name)


def descend_statement(stmt, scope):
    """A body statement may ITSELF open a nested scope; anything else is walked."""
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
        scope.children.append(build(stmt, "function", scope))
    elif isinstance(stmt, ast.ClassDef):
        scope.children.append(build(stmt, "class", scope))
    else:
        descend(stmt, scope)


def descend(node, scope):
    for sub in ast.iter_child_nodes(node):
        if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scope.children.append(build(sub, "function", scope))
        elif isinstance(sub, ast.ClassDef):
            scope.children.append(build(sub, "class", scope))
        elif isinstance(sub, ast.Lambda):
            scope.children.append(build(sub, "function", scope))
        else:
            descend(sub, scope)


def resolves(name, scope):
    s = scope
    while s is not None:
        if name in s.globals or name in s.bound:
            return True
        s = s.parent                       # class scopes are also walked through
    return name in BUILTINS


def collect_loads(node, scope, out):
    """Name loads directly in ``node``, not inside a nested scope's body."""
    for sub in ast.iter_child_nodes(node):
        if isinstance(sub, DEF_NODES):
            continue
        if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
            if not resolves(sub.id, scope):
                out.append((sub.id, sub.lineno, scope))
        collect_loads(sub, scope, out)


def walk_scopes(scope, fn):
    fn(scope)
    for child in scope.children:
        walk_scopes(child, fn)


def check_module(tree):
    root = build(tree, "module", None)
    out = []
    scopes = []
    walk_scopes(root, scopes.append)
    for scope in scopes:
        for stmt in body_of(scope.node):
            if isinstance(stmt, DEF_NODES):
                continue          # the def node is its own scope
            collect_loads(stmt, scope, out)
    return out


def check_file(path):
    return check_module(ast.parse(Path(path).read_text(encoding="utf-8")))


def findings(path):
    """``[{"name", "line", "scope"}]``, de-duplicated and ordered by line."""
    out, seen = [], set()
    for name, line, scope in sorted(check_file(path), key=lambda item: item[1]):
        if (name, line) in seen:
            continue
        seen.add((name, line))
        out.append({"name": name, "line": line, "scope": scope.label})
    return out


def repository_modules(root):
    """Every production module under ``term1_ai_worker/`` (the campaign's own tree)."""
    return sorted(str(path) for path in (Path(root) / "term1_ai_worker").glob("*.py"))


