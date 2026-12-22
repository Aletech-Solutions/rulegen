#!/usr/bin/env python3
"""rulegen CLI — test in, lint rule out.

Usage:
    rulegen from-test <test_file.py>            infer + generate + verify
    rulegen from-snippet "<bad code>"           same, from a literal snippet
    rulegen verify <rule_file.py>               re-verify an existing rule
    rulegen list                                show supported patterns
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rulegen.generate import generate
from rulegen.infer import infer
from rulegen.verify import verify


def _extract_snippet_from_test(test_source: str) -> str | None:
    """Best-effort: pull the code a test exercises out of string literals."""
    import ast

    try:
        tree = ast.parse(test_source)
    except SyntaxError:
        return None
    candidates = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            val = node.value.strip()
            if "\n" in val or any(k in val for k in ("def ", "try:", "except", "print(", "execute(")):
                candidates.append(val)
    # Prefer the longest multi-line snippet — that is usually the code under test.
    return max(candidates, key=len) if candidates else None


def cmd_from_test(args: argparse.Namespace) -> int:
    path = Path(args.test_file)
    if not path.exists():
        print(f"error: no such file: {path}", file=sys.stderr)
        return 2

    source = path.read_text(encoding="utf-8")
    pattern = infer(source)

    if pattern is None:
        snippet = _extract_snippet_from_test(source)
        if snippet:
            pattern = infer(snippet)
    if pattern is None:
        print(f"could not infer a pattern from {path.name}.")
        print("rulegen handles syntactic violations only. Supported patterns:")
        for kind in sorted(_BODIES_KEYS()):
            print(f"  - {kind}")
        return 1

    print(f"  inferred pattern: {pattern}")
    filename, rule_source = generate(pattern)

    ok, problems = verify(rule_source, pattern.trigger_source, pattern.clean_source)
    if not ok:
        print("\n  generated rule FAILED verification:")
        for p in problems:
            print(f"    - {p}")
        return 1

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / filename
    out_path.write_text(rule_source, encoding="utf-8")

    print(f"  generated:        {out_path}")
    print("  self-test:        PASSES (bad code caught, good code clean)")
    print("\nNext: read the rule, rename RULE_ID to your scheme, commit it.")
    return 0


def cmd_from_snippet(args: argparse.Namespace) -> int:
    pattern = infer(args.snippet)
    if pattern is None:
        print("could not infer a pattern from that snippet.", file=sys.stderr)
        return 1
    print(f"  inferred pattern: {pattern}")
    filename, rule_source = generate(pattern)
    ok, problems = verify(rule_source, pattern.trigger_source, pattern.clean_source)
    if not ok:
        for p in problems:
            print(f"    - {p}", file=sys.stderr)
        return 1
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / filename).write_text(rule_source, encoding="utf-8")
    print(f"  generated:        {out_dir / filename}")
    print("  self-test:        PASSES")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    path = Path(args.rule_file)
    source = path.read_text(encoding="utf-8")
    # Recover the trigger/clean pairs from the rule's own docstring.
    import ast

    tree = ast.parse(source)
    doc = ast.get_docstring(tree) or ""
    trigger = _block_after(doc, "Trigger (must be caught):")
    clean = _block_after(doc, "Clean (must NOT be caught):")
    if not trigger or not clean:
        print("rule docstring is missing its Trigger/Clean blocks — cannot verify.",
              file=sys.stderr)
        return 2

    ok, problems = verify(source, trigger, clean)
    for p in problems:
        print(f"  - {p}")
    print("  VERIFIED" if ok else "  NOT VERIFIED")
    return 0 if ok else 1


def _block_after(doc: str, header: str) -> str:
    if header not in doc:
        return ""
    tail = doc.split(header, 1)[1]
    lines = []
    for line in tail.splitlines():
        if lines and not line.startswith("    "):
            break
        lines.append(line[4:] if line.startswith("    ") else line)
    return "\n".join(lines).strip()


def _BODIES_KEYS() -> list[str]:
    from rulegen.generate import _BODIES

    return list(_BODIES)


def cmd_list(_: argparse.Namespace) -> int:
    print("supported patterns:")
    for kind in sorted(_BODIES_KEYS()):
        print(f"  - {kind}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="rulegen", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("from-test", help="infer a rule from a test file")
    p1.add_argument("test_file")
    p1.add_argument("--out", default="rules", help="output directory (default: rules/)")
    p1.set_defaults(func=cmd_from_test)

    p2 = sub.add_parser("from-snippet", help="infer a rule from a code snippet")
    p2.add_argument("snippet")
    p2.add_argument("--out", default="rules")
    p2.set_defaults(func=cmd_from_snippet)

    p3 = sub.add_parser("verify", help="re-verify an existing generated rule")
    p3.add_argument("rule_file")
    p3.set_defaults(func=cmd_verify)

    p4 = sub.add_parser("list", help="list supported patterns")
    p4.set_defaults(func=cmd_list)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
