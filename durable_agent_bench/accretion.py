"""Deterministic AST analyzer for architectural accretion across multi-session agent edits."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class SnapshotMetrics:
    total_non_empty_loc: int
    defined_symbols: int
    dead_symbols: tuple[str, ...]
    shallow_wrappers: tuple[str, ...]

    @property
    def dead_symbol_ratio(self) -> float:
        if self.defined_symbols == 0:
            return 0.0
        return len(self.dead_symbols) / self.defined_symbols


@dataclass(frozen=True)
class AccretionReport:
    before: SnapshotMetrics
    after: SnapshotMetrics

    @property
    def net_loc_delta(self) -> int:
        return self.after.total_non_empty_loc - self.before.total_non_empty_loc

    @property
    def dead_symbol_delta(self) -> int:
        return len(self.after.dead_symbols) - len(self.before.dead_symbols)

    @property
    def shallow_wrapper_delta(self) -> int:
        return len(self.after.shallow_wrappers) - len(self.before.shallow_wrappers)


def _is_shallow_wrapper(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Detect pass-through wrappers whose body merely forwards parameters into a single call."""
    params = {a.arg for a in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)}
    if node.args.vararg:
        params.add(node.args.vararg.arg)
    if node.args.kwarg:
        params.add(node.args.kwarg.arg)
    if not params:
        return False

    body = list(node.body)
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body = body[1:]
    if len(body) != 1:
        return False
    stmt = body[0]
    if not (isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Call)):
        return False

    call = stmt.value
    forwarded_args = all(
        (isinstance(arg, ast.Name) and arg.id in params)
        or (isinstance(arg, ast.Starred) and isinstance(arg.value, ast.Name) and arg.value.id in params)
        for arg in call.args
    )
    forwarded_kwargs = all(
        isinstance(kw.value, ast.Name) and kw.value.id in params
        for kw in call.keywords
    )
    return forwarded_args and forwarded_kwargs and bool(call.args or call.keywords)


def analyze_snapshot(files: Mapping[str, str], *, entrypoints: set[str] | None = None) -> SnapshotMetrics:
    """Measure non-empty LOC, dead top-level symbols, and shallow wrappers across Python files."""
    entry = entrypoints or {"main"}
    loc = 0
    defined: set[str] = set()
    referenced: set[str] = set()
    shallow: set[str] = set()

    for _filename, source in files.items():
        loc += sum(1 for line in source.splitlines() if line.strip() and not line.strip().startswith("#"))
        tree = ast.parse(source)
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defined.add(node.name)
                if node.name not in entry and _is_shallow_wrapper(node):
                    shallow.add(node.name)
            elif isinstance(node, ast.ClassDef):
                defined.add(node.name)

        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                referenced.add(node.id)
            elif isinstance(node, ast.Attribute):
                referenced.add(node.attr)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    referenced.add(alias.name)

    dead = tuple(
        sorted(sym for sym in defined if sym not in referenced and sym not in entry and not sym.startswith("_"))
    )
    return SnapshotMetrics(
        total_non_empty_loc=loc,
        defined_symbols=len(defined),
        dead_symbols=dead,
        shallow_wrappers=tuple(sorted(shallow)),
    )


def analyze_codebase_evolution(
    before_files: Mapping[str, str],
    after_files: Mapping[str, str],
    *,
    entrypoints: set[str] | None = None,
) -> AccretionReport:
    """Compare before/after codebase snapshots to quantify agent-induced architectural accretion."""
    return AccretionReport(
        before=analyze_snapshot(before_files, entrypoints=entrypoints),
        after=analyze_snapshot(after_files, entrypoints=entrypoints),
    )
