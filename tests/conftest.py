"""테스트 전역 픽스처.

Gemini 테스트들은 처리량 상한을 바꿔가며 검증하느라 `GEMINI_*` 환경변수를 직접
설정한다. 그 값이 다음 테스트로 새면 실행 순서에 따라 결과가 달라지므로
(예: 코드 기본값을 확인하는 테스트가 앞 테스트의 상한을 읽어버림),
매 테스트 전에 지우고 끝나면 원래 값을 되돌린다.

`git_history(revision)` 표지: 과거 커밋을 읽는 replay 테스트용. 얕은 클론
(`git rev-parse --is-shallow-repository`가 `true`)이고 그 커밋 객체가 없을 때만
skip한다. 전체 이력 클론에서 커밋이 없으면 지금처럼 실패한다 (실패를 숨기지 않는다).
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]

GEMINI_ENV_PREFIX = "GEMINI_"


@pytest.fixture(autouse=True)
def isolate_gemini_env():
    saved = {k: v for k, v in os.environ.items() if k.startswith(GEMINI_ENV_PREFIX)}
    for key in saved:
        del os.environ[key]
    try:
        yield
    finally:
        for key in [k for k in os.environ if k.startswith(GEMINI_ENV_PREFIX)]:
            del os.environ[key]
        os.environ.update(saved)


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def _is_shallow_clone() -> bool:
    try:
        result = _git("rev-parse", "--is-shallow-repository")
    except OSError:  # git 없음: 판단할 수 없으면 skip하지 않는다
        return False
    return result.returncode == 0 and result.stdout.strip() == "true"


def _has_commit(revision: str) -> bool:
    return _git("cat-file", "-e", f"{revision}^{{commit}}").returncode == 0


def shallow_skip_reason(revision: str) -> str | None:
    """얕은 클론에 `revision`이 없을 때만 skip 사유를 돌려준다."""
    if _is_shallow_clone() and not _has_commit(revision):
        return (f"shallow clone lacks commit {revision[:12]}; "
                "run `git fetch --unshallow` to execute this replay test")
    return None


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "git_history(revision): reads a historical commit; skipped only in a shallow clone that lacks it",
    )


def pytest_runtest_setup(item: pytest.Item) -> None:
    marker = item.get_closest_marker("git_history")
    if marker is None:
        return
    reason = shallow_skip_reason(marker.args[0])
    if reason:
        pytest.skip(reason)
