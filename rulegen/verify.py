"""Verify a generated rule actually discriminates: catches bad, spares good.

This is the gate that keeps rulegen honest. A rule that fires on everything or
nothing is worse than no rule — it either trains people to ignore it or hides
bugs while looking green.
"""

from __future__ import annotations

import ast
import tempfile
from pathlib import Path


def _load_check(rule_source: str):
    """Load a rule module's check() from source in an isolated namespace."""
    ns: dict = {"__name__": "generated_rule"}
    exec(compile(rule_source, "<generated_rule>", "exec"), ns)  # noqa: S102
    return ns["check"]


def verify(rule_source: str, bad_source: str, good_source: str) -> tuple[bool, list[str]]:
    """Run the rule against both snippets.

    Returns (ok, problems). ok is True only when the rule catches `bad_source`
    AND leaves `good_source` clean.
    """
    problems: list[str] = []
    try:
        check = _load_check(rule_source)
    except Exception as e:
        return False, [f"generated rule does not load: {type(e).__name__}: {e}"]

    for label, src, should_fire in (("bad", bad_source, True), ("good", good_source, False)):
        try:
            tree = ast.parse(src)
        except SyntaxError as e:
            problems.append(f"{label} snippet does not parse: {e.msg} at line {e.lineno}")
            continue
        try:
            found = check(tree, f"<{label}>")
        except Exception as e:
            problems.append(f"rule raised on {label} code: {type(e).__name__}: {e}")
            continue

        if should_fire and not found:
            problems.append(
                f"rule did NOT catch the bad case — it would let this bug through:\n{src}")
        elif not should_fire and found:
            msgs = "; ".join(str(v) for v in found)
            problems.append(
                f"rule FALSELY flags the good case ({len(found)} violation(s)): {msgs}\n{src}")

    return (not problems), problems


def verify_file(rule_path: str | Path, bad_source: str, good_source: str) -> tuple[bool, list[str]]:
    return verify(Path(rule_path).read_text(encoding="utf-8"), bad_source, good_source)
