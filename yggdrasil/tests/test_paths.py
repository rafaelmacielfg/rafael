"""Tests for path traversal and blocked-path policies."""

import pytest

from yggdrasil.config import YggdrasilConfig
from yggdrasil.policies import PolicyEngine


@pytest.fixture
def cfg(tmp_path):
    return YggdrasilConfig(
        root_path=str(tmp_path),
        blocked_paths=[".git/", "node_modules/", "__pycache__/"],
    )


@pytest.fixture
def engine(cfg):
    return PolicyEngine(cfg)


class TestPathTraversal:
    def test_traversal_with_dotdot(self, engine):
        v = engine.validate_path("../outside.txt")
        assert v is not None
        assert "traversal" in v.message.lower() or "outside" in v.message.lower()

    def test_traversal_with_absolute(self, engine):
        v = engine.validate_path("/etc/passwd")
        assert v is not None

    def test_traversal_nested_dotdot(self, engine):
        v = engine.validate_path("subdir/../../outside.txt")
        assert v is not None

    def test_valid_relative_path(self, engine):
        v = engine.validate_path("src/main.py")
        assert v is None

    def test_valid_nested_path(self, engine):
        v = engine.validate_path("src/deep/nested/file.py")
        assert v is None


class TestBlockedPaths:
    def test_git_directory(self, engine):
        v = engine.validate_path(".git/config")
        assert v is not None
        assert "blocked" in v.message.lower() or ".git" in v.message

    def test_node_modules(self, engine):
        v = engine.validate_path("node_modules/package/index.js")
        assert v is not None

    def test_pycache(self, engine):
        v = engine.validate_path("__pycache__/module.cpython-311.pyc")
        assert v is not None

    def test_non_blocked_path(self, engine):
        v = engine.validate_path("src/app.py")
        assert v is None
