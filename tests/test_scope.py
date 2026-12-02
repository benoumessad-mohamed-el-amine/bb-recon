import pytest

from bbrecon.core.scope import OutOfScope, Scope


@pytest.fixture
def scope():
    return Scope(
        in_scope=["*.example.com", "api.example.com", "203.0.113.0/24"],
        out_of_scope=["blog.example.com"],
        block_private=True,
    )


def test_wildcard_in_scope(scope):
    assert scope.check("https://app.example.com/login") == "app.example.com"


def test_exact_in_scope(scope):
    assert scope.allows("api.example.com")


def test_explicit_out_of_scope_wins(scope):
    # matches the wildcard but is explicitly excluded
    with pytest.raises(OutOfScope):
        scope.check("blog.example.com")


def test_not_in_scope(scope):
    with pytest.raises(OutOfScope):
        scope.check("example.org")


def test_private_blocked(scope):
    with pytest.raises(OutOfScope):
        scope.check("http://127.0.0.1:8080")
    with pytest.raises(OutOfScope):
        scope.check("192.168.1.10")


def test_cidr_match(scope):
    assert scope.allows("203.0.113.42")
    assert not scope.allows("203.0.114.1")
