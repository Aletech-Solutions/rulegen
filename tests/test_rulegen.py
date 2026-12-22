"""Tests for rulegen: inference, generation, and the verification gate."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rulegen.generate import generate  # noqa: E402
from rulegen.infer import infer  # noqa: E402
from rulegen.verify import verify  # noqa: E402


CASES = [
    ("try:\n    risky()\nexcept:\n    pass\n", "bare-except"),
    ("def f(x, y=[]):\n    return x\n", "mutable-default"),
    ("def f(a):\n    return a\n", "untyped-public"),
    ('cursor.execute(f"SELECT * FROM t WHERE id={i}")\n', "fstring-sql"),
    ("async def h() -> None:\n    obj.fetch_data(1)\n", "missing-await"),
    ('def f() -> None:\n    print("x")\n', "print-in-src"),
]


@pytest.mark.parametrize("source,expected", CASES)
def test_infer_known_patterns(source, expected):
    pattern = infer(source)
    assert pattern is not None, f"failed to infer {expected}"
    assert pattern.kind == expected


def test_infer_returns_none_on_unrecognised():
    assert infer("x = 1 + 2\n") is None


def test_infer_returns_none_on_syntax_error():
    assert infer("def f(:\n") is None


@pytest.mark.parametrize("source,expected", CASES)
def test_generate_then_verify(source, expected):
    """The full loop: infer -> generate -> the rule must discriminate."""
    pattern = infer(source)
    filename, rule_source = generate(pattern)
    assert filename.endswith(".py")

    ok, problems = verify(rule_source, pattern.trigger_source, pattern.clean_source)
    assert ok, f"verification failed for {expected}: {problems}"


def test_generated_rule_is_importable_and_runnable():
    pattern = infer("try:\n    pass\nexcept:\n    pass\n")
    _, rule_source = generate(pattern)
    ns = {}
    exec(compile(rule_source, "<rule>", "exec"), ns)
    assert "check" in ns and "Violation" in ns

    import ast
    tree = ast.parse("try:\n    pass\nexcept:\n    pass\n")
    violations = ns["check"](tree, "x.py")
    assert len(violations) == 1
    assert "bare `except:`" in str(violations[0])


def test_verify_rejects_rule_that_catches_nothing():
    bad_rule = '''
class Violation:
    def __init__(self, *a): pass

def check(tree, path="<string>"):
    return []
'''
    ok, problems = verify(bad_rule, "try:\n    pass\nexcept:\n    pass\n", "x = 1\n")
    assert not ok
    assert any("did NOT catch" in p for p in problems)


def test_verify_rejects_rule_that_flags_everything():
    bad_rule = '''
class Violation:
    def __init__(self, *a): pass

def check(tree, path="<string>"):
    return [Violation("R", path, 1, "always fires")]
'''
    ok, problems = verify(bad_rule, "try:\n    pass\nexcept:\n    pass\n", "x = 1\n")
    assert not ok
    assert any("FALSELY flags" in p for p in problems)


def test_verify_rejects_broken_rule_source():
    ok, problems = verify("this is not python((((", "x", "y")
    assert not ok
    assert any("does not load" in p for p in problems)


def test_generate_rejects_unknown_kind():
    class FakePattern:
        kind = "not-a-real-pattern"
        rationale = "x"
        trigger_source = "x"
        clean_source = "y"

    with pytest.raises(ValueError, match="no generator"):
        generate(FakePattern())


def test_cli_end_to_end(tmp_path):
    from rulegen.cli import main

    test_file = tmp_path / "test_x.py"
    test_file.write_text("try:\n    risky()\nexcept:\n    pass\n")
    out = tmp_path / "rules"
    code = main(["from-test", str(test_file), "--out", str(out)])
    assert code == 0
    assert (out / "bare_except.py").exists()


def test_cli_verify_roundtrip(tmp_path):
    from rulegen.cli import main

    pattern = infer("try:\n    pass\nexcept:\n    pass\n")
    filename, source = generate(pattern)
    rule_path = tmp_path / filename
    rule_path.write_text(source)
    assert main(["verify", str(rule_path)]) == 0


def test_cli_list(capsys):
    from rulegen.cli import main

    assert main(["list"]) == 0
    assert "bare-except" in capsys.readouterr().out
