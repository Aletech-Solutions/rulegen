"""Infer the forbidden pattern from a test's source.

A test that fails on buggy code and passes on correct code encodes a claim:
"this shape of code is wrong." We recover that claim by inspecting what the
test asserts about, and by parsing the code snippets inside it.

The inference is deliberately conservative: when uncertain we return None
rather than guessing, because a wrong rule is worse than no rule.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass


@dataclass
class Pattern:
    """An inferred forbidden pattern."""

    kind: str                 # e.g. "bare-except"
    confidence: float         # 0..1
    rationale: str            # why we think this is the pattern
    trigger_source: str       # a minimal snippet that MUST violate the rule
    clean_source: str         # a minimal snippet that MUST NOT violate it

    def __str__(self) -> str:
        return f"{self.kind} (confidence {self.confidence:.0%}): {self.rationale}"


# Detectors are ordered most-specific first. Each returns a Pattern or None.
def _detect_bare_except(tree: ast.AST) -> Pattern | None:
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            return Pattern(
                kind="bare-except",
                confidence=0.95,
                rationale="test exercises a bare `except:` clause — it swallows "
                          "every exception including KeyboardInterrupt",
                trigger_source="try:\n    risky()\nexcept:\n    pass\n",
                clean_source="try:\n    risky()\nexcept ValueError:\n    pass\n",
            )
    return None


def _detect_mutable_default(tree: ast.AST) -> Pattern | None:
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for default in [*node.args.defaults, *[d for d in node.args.kw_defaults if d]]:
            if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                return Pattern(
                    kind="mutable-default",
                    confidence=0.95,
                    rationale=f"test exercises a mutable `{type(default).__name__.lower()}` "
                              "default argument — the object is shared across all calls",
                    trigger_source=f"def f(x, y={_literal(default)}):\n    return x\n",
                    clean_source="def f(x, y=None):\n    return x\n",
                )
    return None


def _detect_untyped_public(tree: ast.AST) -> Pattern | None:
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name.startswith("_"):
            continue
        if node.returns is None or any(a.annotation is None for a in node.args.args):
            return Pattern(
                kind="untyped-public",
                confidence=0.85,
                rationale=f"test exercises public function `{node.name}` without full "
                          "type annotations — type checkers cannot guard its callers",
                trigger_source=f"def {node.name}(a):\n    return a\n",
                clean_source=f"def {node.name}(a: int) -> int:\n    return a\n",
            )
    return None


def _detect_fstring_sql(tree: ast.AST) -> Pattern | None:
    import re

    sql_re = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE)\b", re.IGNORECASE)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        first = node.args[0]
        if isinstance(first, ast.JoinedStr):
            text = "".join(
                v.value for v in first.values if isinstance(v, ast.Constant) and isinstance(v.value, str)
            )
            if sql_re.search(text):
                return Pattern(
                    kind="fstring-sql",
                    confidence=0.9,
                    rationale="test builds SQL with an f-string — interpolated values "
                              "bypass parameter binding and defeat the plan cache",
                    trigger_source=f'cursor.execute(f"{text}")\n',
                    clean_source='cursor.execute("SELECT * FROM t WHERE id = ?", (uid,))\n',
                )
    return None


def _detect_missing_await(tree: ast.AST) -> Pattern | None:
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.AsyncFunctionDef):
            continue
        for node in ast.walk(fn):
            # A bare Call whose result is discarded and which is not awaited.
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                call = node.value
                attr = getattr(call.func, "attr", None)
                if attr and attr.startswith(("fetch", "get_", "load_")):
                    return Pattern(
                        kind="missing-await",
                        confidence=0.7,
                        rationale=f"test calls `{attr}(...)` without await inside "
                                  "an async function — the coroutine is never awaited",
                        trigger_source=(
                            "async def h() -> None:\n"
                            f"    obj.{attr}(1)\n"
                        ),
                        clean_source=(
                            "async def h() -> None:\n"
                            f"    await obj.{attr}(1)\n"
                        ),
                    )
    return None


def _detect_print_in_src(tree: ast.AST) -> Pattern | None:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
            return Pattern(
                kind="print-in-src",
                confidence=0.8,
                rationale="test exercises a print() call in library code — stdout bypasses "
                          "log levels, formatting, and aggregation",
                trigger_source='def f():\n    print("debug")\n',
                clean_source='import logging\nlog = logging.getLogger(__name__)\n\n\ndef f() -> None:\n    log.info("ok")\n',
            )
    return None


_DETECTORS = [
    _detect_bare_except,
    _detect_mutable_default,
    _detect_fstring_sql,
    _detect_untyped_public,
    _detect_missing_await,
    _detect_print_in_src,
]


def _literal(node: ast.AST) -> str:
    """Render an AST literal back to source for use in a generated snippet."""
    try:
        return ast.unparse(node)
    except Exception:
        return "[]"


def infer(test_source: str) -> Pattern | None:
    """Infer the forbidden pattern from test source. Returns None if unsure."""
    try:
        tree = ast.parse(test_source)
    except SyntaxError:
        return None
    for detector in _DETECTORS:
        pattern = detector(tree)
        if pattern is not None:
            return pattern
    return None
