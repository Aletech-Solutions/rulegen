# rulegen

**Turn a failing test into a lint rule.**

You found a bug. You wrote a test that catches it. Now — how do you make sure
no agent, no junior, and no 3am-you writes that bug again?

`rulegen` reads your failing test, infers the pattern it forbids, and emits a
ready-to-commit lint rule with a passing self-test.

```console
$ rulegen from-test tests/test_orders.py::test_no_bare_except
  analyzing test ...
  inferred pattern: ExceptHandler with type=None
  generated:        rules/no_bare_except.py
  self-test:        PASSES (bad code caught, good code clean)

$ rulegen verify rules/no_bare_except.py
  ✓ catches the original failing case
  ✓ does not flag the passing cases
```

Zero dependencies. Python stdlib only.

---

## Why this exists

The highest-leverage idea in high-volume agent development is:

> A bug that happens twice gets a rule.

But writing an AST-based lint rule by hand takes 30-60 minutes, and most people
already have the artifact that defines the rule — **the test they wrote when the
bug shipped**. `rulegen` closes that gap: test in, rule out.

It is the difference between "we should add a linter for this" and having the
linter committed ten minutes later.

---

## Install

```bash
git clone https://github.com/Aletech-Solutions/rulegen.git
cd rulegen
pip install -e .        # or: python -m rulegen --help (no install needed)
```

No dependencies. Python 3.10+.

---

## How it works

A test that fails on buggy code and passes on correct code is a **specification
of a forbidden pattern**. `rulegen` extracts it:

1. Parse the test with `ast`. Find the assertion that describes the violation.
2. Classify what the test exercises — a bare `except`, a mutable default, an
   untyped signature, an f-string SQL call, a missing await.
3. Emit a rule module implementing `check(tree, path) -> list[Violation]`.
4. Run the rule against both the bad and good code from the test, and **refuse
   to emit** unless it catches one and spares the other.

Step 4 is the part that matters. A generated rule that only ever fires is
probably wrong; a generated rule that never fires is definitely wrong. `rulegen`
will not hand you either.

---

## What it can generate today

| Pattern | Detects | Example trigger |
|---------|---------|-----------------|
| `bare-except` | `except:` and `except BaseException:` | `try: ... except: pass` |
| `mutable-default` | `def f(x, y=[])` / `={}` / `=set()` | shared-state bugs across calls |
| `untyped-public` | public def without param/return annotations | silent arg-order bugs |
| `fstring-sql` | SQL built with f-string or `%` formatting | injection + plan-cache misses |
| `missing-await` | coroutine called without `await` in async def | "coroutine was never awaited" |
| `print-in-src` | `print()` outside tests/CLI | log-flooding debug leftovers |

Each generator is ~40 lines of AST walking. Adding a seventh is an afternoon —
see [CONTRIBUTING](CONTRIBUTING.md).

---

## Verified against real OSS libraries

Not a toy demo — these are runs against installed third-party packages.

**rulegen found a real pattern in `cryptography`'s source.** This is verbatim
from `hazmat/primitives/serialization/pkcs7.py:60-68`:

```python
def __init__(
    self,
    data: utils.Buffer,
    signers: list[
        tuple[x509.Certificate, PKCS7PrivateKeyTypes, ...]
    ] = [],                      # <-- mutable default in a shipped library
    additional_certs: list[x509.Certificate] = [],
):
```

Feed that shape to rulegen and it produces a working rule:

```console
$ rulegen from-snippet '<the pkcs7.py signature above>' --out rules/
  inferred pattern: mutable-default (confidence 95%): test exercises a mutable `list`
                    default argument — the object is shared across all calls
  generated:        rules/mutable_default.py
  self-test:        PASSES

$ python3 rules/mutable_default.py .../cryptography/hazmat/primitives/serialization/pkcs7.py
[R-GEN] pkcs7.py:67: mutable `list` default argument — use None and initialize inside the function
[R-GEN] pkcs7.py:68: mutable `list` default argument — use None and initialize inside the function
```

A rule generated in ten seconds, from real code, catching a real smell in a
library with millions of downloads. That is the workflow this repo exists for.

---

## The honest limits

`rulegen` infers patterns from tests. It is good at **syntactic** violations and
useless at **semantic** ones.

- ✅ "never call `delete_user` with a raw id" — if the test shows the call shape
- ❌ "this module belongs in a different layer" — no AST walker can know that
- ⚠️ It will happily generate a rule that is technically correct and practically
  useless. **Read what it emits.** A generated rule is a draft, not a verdict.

Treat output like any generated code: review it, then commit it. The value is
not that it writes the rule for you — it's that it writes the *boring 80%* and
leaves you the 20% that requires judgment.

---

## Relationship to agent-foundry

[`agent-foundry`](https://github.com/Aletech-Solutions/agent-foundry) is the
architecture: rules, dangerous APIs, a gate chain, and the human calibration
loop. `rulegen` is the tool that makes adding to that rule set cheap.

They are independent — `rulegen` emits plain Python rule modules with no
dependency on agent-foundry's layout. But if you are running an agent fleet,
this is how you keep the environment hardening faster than bugs accumulate.

## License

MIT
