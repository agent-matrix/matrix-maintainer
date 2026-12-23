from pathlib import Path

from matrix_codex.health_scanner import HealthScanner, ScannerConfig, full_repo_name

REPOS = (
    "organization: agent-matrix\n"
    "default_branch: main\n"
    "repositories:\n"
    "  - name: matrix-hub\n"
    "    profile: python-service\n"
    "    branch: master\n"
    "  - name: other-org/tool\n"
    "  - name: matrix-docs\n"
    "    run_tests: false\n"
)


def _write(tmp_path: Path) -> Path:
    path = tmp_path / "repositories.yml"
    path.write_text(REPOS, encoding="utf-8")
    return path


def test_full_repo_name() -> None:
    assert full_repo_name("matrix-hub", "agent-matrix") == "agent-matrix/matrix-hub"
    assert full_repo_name("other-org/tool", "agent-matrix") == "other-org/tool"
    assert full_repo_name("x", None) == "x"


def test_no_token_reports_nothing_instead_of_inventing_issues(tmp_path: Path) -> None:
    assert HealthScanner(ScannerConfig(repositories_file=_write(tmp_path))).scan() == []


def test_reports_only_failed_latest_runs_with_full_names(tmp_path: Path) -> None:
    seen = []
    runs = {
        ("agent-matrix/matrix-hub", "master"): {"conclusion": "failure", "html_url": "https://x/run/1", "name": "CI"},
        ("other-org/tool", "main"): {"conclusion": "success"},
    }

    def lookup(full_name, branch):
        seen.append((full_name, branch))
        return runs.get((full_name, branch))

    issues = HealthScanner(ScannerConfig(repositories_file=_write(tmp_path), ci_lookup=lookup)).scan()
    assert seen == [("agent-matrix/matrix-hub", "master"), ("other-org/tool", "main")]  # run_tests: false skipped
    assert [(i.repo, i.issue_type) for i in issues] == [("agent-matrix/matrix-hub", "ci_latest_run_failed")]
    assert issues[0].metadata["run_url"] == "https://x/run/1"


def test_unknown_state_is_not_a_finding(tmp_path: Path) -> None:
    issues = HealthScanner(ScannerConfig(repositories_file=_write(tmp_path), ci_lookup=lambda *a: None)).scan()
    assert issues == []
