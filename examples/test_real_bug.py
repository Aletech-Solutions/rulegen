"""A realistic regression test: the bug this repo exists to prevent from recurring.

An agent wrote `def load_config(path, cache={})` and two features silently
shared one cache in production. This test failed. rulegen turns it into a rule.
"""


def test_mutable_default_is_not_shared():
    def load_config(path, cache={}):          # THE BUG
        cache[path] = True
        return cache

    a = load_config("a.yaml")
    b = load_config("b.yaml")
    assert "a.yaml" not in b, "cache leaked across calls — mutable default argument"
