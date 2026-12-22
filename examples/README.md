# Examples

## The workflow this repo is for

```bash
# 1. You have a failing test from a bug that shipped
cat examples/test_real_bug.py

# 2. Turn it into a rule
python3 -m rulegen.cli from-test examples/test_real_bug.py --out rules/

# 3. Read what it generated, then commit it
cat examples/mutable_default.py
```

Output:

```
  inferred pattern: mutable-default (confidence 95%): test exercises a mutable `dict`
                    default argument — the object is shared across all calls
  generated:        rules/mutable_default.py
  self-test:        PASSES (bad code caught, good code clean)
```

The generated rule is a **draft**. Read it before committing — that is the whole
deal. `rulegen` writes the AST walking and the Violation plumbing; you decide
whether the pattern is the right one to forbid.
