# Contributing: adding a pattern generator

`rulegen` supports six patterns. Adding a seventh takes about an hour, and the
structure is deliberately repetitive so you can copy the nearest example.

## The three files you touch

| File | What goes there |
|------|-----------------|
| `rulegen/infer.py` | A `_detect_<kind>(tree) -> Pattern \| None` function, added to `_DETECTORS` |
| `rulegen/generate.py` | A `_BODIES["<kind>"]` entry: the AST-walking code the emitted rule runs |
| `tests/test_rulegen.py` | One line in `CASES`, plus a test if the pattern has tricky edges |

## Step 1 — write the detector

Open `rulegen/infer.py`. Copy the nearest detector and change what it looks for:

```python
def _detect_my_pattern(tree: ast.AST) -> Pattern | None:
    for node in ast.walk(tree):
        if <the shape you forbid>:
            return Pattern(
                kind="my-pattern",           # kebab-case, matches _BODIES key
                confidence=0.85,             # how sure are you? be honest
                rationale="one sentence a human can act on",
                trigger_source="<code that MUST be caught>",
                clean_source="<code that MUST NOT be caught>",
            )
    return None
```

Then add `_detect_my_pattern` to the `_DETECTORS` list. **Order matters**: the
list is tried top to bottom and the first hit wins. Put narrow patterns before
broad ones — `fstring-sql` before `untyped-public`, or SQL calls inside
untyped functions get mislabelled.

## Step 2 — write the rule body

Open `rulegen/generate.py` and add to `_BODIES`:

```python
"my-pattern": '''    for node in ast.walk(tree):
        if <same condition>:
            violations.append(Violation(
                RULE_ID, path, node.lineno,
                "message that tells the agent what to do instead"))''',
```

The message is an API — it gets fed back into an agent prompt on a failed gate.
Name the fix, not just the problem.

## Step 3 — test both directions

Add one line to `CASES` in `tests/test_rulegen.py`:

```python
("<snippet that violates>", "my-pattern"),
```

The parametrized tests then check inference, generation, and verification in
one shot. Add an explicit test if your pattern has a case that should *not*
fire — those are where false positives hide.

## The bar for merging a pattern

1. **It catches a real bug class.** "No `assert` in src" is a rule. "No variable
   named `x`" is not.
2. **The trigger/clean pair is minimal.** Each should be 1-3 lines. If your
   clean snippet needs setup code, the pattern is too broad.
3. **Verification passes.** `rulegen verify` must catch the trigger and spare
   the clean source. A pattern that cannot pass its own verification is not
   ready.
4. **It is syntactic.** If detecting it requires knowing types, data flow, or
   project intent, it belongs in a type checker or a human review — not here.

## What rulegen will never do

- **Semantic analysis.** No type inference, no data-flow, no cross-file reasoning.
- **Auto-fixing.** It emits rules, not fixers. A mechanical fix belongs in a
  formatter or a codemod.
- **Judging whether a rule is worth having.** It generates; you decide. The
  confidence score is a hint about inference certainty, not about value.
