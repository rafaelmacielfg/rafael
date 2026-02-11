"""Tests for command and delete policies."""

import pytest

from yggdrasil.config import YggdrasilConfig
from yggdrasil.policies import PolicyEngine


@pytest.fixture
def cfg(tmp_path):
    return YggdrasilConfig(
        root_path=str(tmp_path),
        allowed_commands=["pytest", "python -m pytest", "echo"],
    )


@pytest.fixture
def engine(cfg):
    return PolicyEngine(cfg)


class TestCommandPolicy:
    def test_allowed_exact(self, engine):
        assert engine.validate_command("pytest") is None

    def test_allowed_with_args(self, engine):
        assert engine.validate_command("pytest -q") is None

    def test_allowed_python_m_pytest(self, engine):
        assert engine.validate_command("python -m pytest -q") is None

    def test_blocked_command(self, engine):
        v = engine.validate_command("rm -rf /")
        assert v is not None
        assert "not in allowed" in v.message.lower() or "whitelist" in v.message.lower()

    def test_blocked_similar_prefix(self, engine):
        v = engine.validate_command("pytestx")
        assert v is not None

    def test_empty_whitelist_blocks_all(self, tmp_path):
        cfg = YggdrasilConfig(root_path=str(tmp_path), allowed_commands=[])
        engine = PolicyEngine(cfg)
        v = engine.validate_command("ls")
        assert v is not None


class TestDeletePolicy:
    def test_delete_blocked_by_default(self, engine):
        v = engine.validate_delete()
        assert v is not None
        assert "not allowed" in v.message.lower() or "delete" in v.message.lower()

    def test_delete_allowed_when_enabled(self, tmp_path):
        cfg = YggdrasilConfig(root_path=str(tmp_path), allow_delete=True)
        engine = PolicyEngine(cfg)
        assert engine.validate_delete() is None
