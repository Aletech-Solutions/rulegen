"""rulegen — turn a failing test into a lint rule.

Public API:
    infer(test_source) -> Pattern        # what does this test forbid?
    generate(pattern) -> str             # emit a rule module
    verify(rule_source, bad, good) -> bool  # does the rule discriminate?
"""

from rulegen.infer import Pattern, infer
from rulegen.generate import generate
from rulegen.verify import verify

__all__ = ["Pattern", "infer", "generate", "verify"]
__version__ = "0.1.0"
