"""Tests for the command runner (timeout, capture, whitelist)."""

import pytest

from yggdrasil.config import YggdrasilConfig
from yggdrasil.runner import CommandBlocked, Runner


@pytest.fixture
def cfg(tmp_path):
    return YggdrasilConfig(
        root_path=str(tmp_path),
        allowed_commands=["echo", "python", "sleep"],
        command_timeout_sec=3,
    )


@pytest.fixture
def runner(cfg):
    return Runner(cfg)


class TestRunnerCapture:
    def test_stdout_captured(self, runner):
        result = runner.run("echo hello")
        assert result.exit_code == 0
        assert "hello" in result.stdout

    def test_stderr_captured(self, runner):
        result = runner.run("python -c \"import sys; sys.stderr.write('oops')\"")
        assert "oops" in result.stderr

    def test_exit_code_nonzero(self, runner):
        result = runner.run("python -c \"raise SystemExit(42)\"")
        assert result.exit_code == 42

    def test_duration_recorded(self, runner):
        result = runner.run("echo fast")
        assert result.duration_ms >= 0


class TestRunnerTimeout:
    def test_timeout_kills_command(self, tmp_path):
        cfg = YggdrasilConfig(
            root_path=str(tmp_path),
            allowed_commands=["sleep"],
            command_timeout_sec=1,
        )
        runner = Runner(cfg)
        result = runner.run("sleep 30")
        assert result.exit_code == -1
        assert "timed out" in result.stderr.lower()


class TestRunnerWhitelist:
    def test_blocked_command_raises(self, runner):
        with pytest.raises(CommandBlocked):
            runner.run("rm -rf /")

    def test_allowed_command_runs(self, runner):
        result = runner.run("echo allowed")
        assert result.exit_code == 0
