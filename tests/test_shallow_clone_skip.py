"""git_history 표지의 skip 조건: 얕은 클론이면서 커밋이 없을 때만."""
from __future__ import annotations

import subprocess

import pytest

import conftest


def fake_git(shallow: str, has_commit: bool, shallow_rc: int = 0):
    def run(*args: str) -> subprocess.CompletedProcess[str]:
        if args[:2] == ("rev-parse", "--is-shallow-repository"):
            return subprocess.CompletedProcess(args, shallow_rc, stdout=f"{shallow}\n", stderr="")
        if args[0] == "cat-file":
            return subprocess.CompletedProcess(args, 0 if has_commit else 1, stdout="", stderr="")
        raise AssertionError(args)
    return run


REV = "e67e3a740b0004e56a0087aa34edfeaffc6264ae"


def test_shallow_clone_without_commit_is_skipped_with_unshallow_hint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conftest, "_git", fake_git("true", has_commit=False))
    reason = conftest.shallow_skip_reason(REV)
    assert reason is not None
    assert "git fetch --unshallow" in reason
    assert REV[:12] in reason


@pytest.mark.parametrize("shallow,has_commit", [("false", False), ("false", True), ("true", True)])
def test_full_history_or_present_commit_is_never_skipped(
        monkeypatch: pytest.MonkeyPatch, shallow: str, has_commit: bool) -> None:
    # 전체 이력에서 커밋이 없으면 skip하지 않고 테스트가 그대로 실패해야 한다.
    monkeypatch.setattr(conftest, "_git", fake_git(shallow, has_commit))
    assert conftest.shallow_skip_reason(REV) is None


def test_git_error_is_not_treated_as_shallow(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conftest, "_git", fake_git("", has_commit=False, shallow_rc=128))
    assert conftest.shallow_skip_reason(REV) is None


def test_missing_git_binary_is_not_treated_as_shallow(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: str):
        raise FileNotFoundError("git")
    monkeypatch.setattr(conftest, "_git", boom)
    assert conftest.shallow_skip_reason(REV) is None
