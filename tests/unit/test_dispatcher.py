from types import SimpleNamespace

from matrix_codex.orchestration.dispatcher import dispatch_worker_workflow
from matrix_codex.settings import Settings


def test_dispatch_uses_repo_branch_and_worker_workflow(monkeypatch):
    captured = {}

    def fake_post(url, headers, json, timeout):
        captured["url"] = url
        captured["json"] = json
        return SimpleNamespace(status_code=204)

    monkeypatch.setattr("matrix_codex.orchestration.dispatcher.httpx.post", fake_post)
    settings = Settings(
        GITHUB_TOKEN="token",
        GITHUB_BASE_BRANCH="main",
        WORKER_WORKFLOW_FILE="repo-maintenance-worker.yml",
    )

    result = dispatch_worker_workflow(
        settings=settings,
        repo_full_name="acme/repo",
        operation="daily-maintenance",
        base_branch="develop",
        controller_run_id="123",
    )

    assert result.ok is True
    assert captured["url"].endswith("/actions/workflows/repo-maintenance-worker.yml/dispatches")
    assert captured["json"]["ref"] == "develop"
    assert captured["json"]["inputs"]["base_branch"] == "develop"


def _capture(monkeypatch):
    captured = {}

    def fake_post(url, headers, json, timeout):
        captured["url"] = url
        captured["json"] = json
        return SimpleNamespace(status_code=204)

    monkeypatch.setattr("matrix_codex.orchestration.dispatcher.httpx.post", fake_post)
    return captured


def test_known_worker_only_gets_declared_inputs_and_bare_names_get_the_org(monkeypatch):
    captured = _capture(monkeypatch)
    settings = Settings(GITHUB_TOKEN="token", GITHUB_ORG="agent-matrix",
                        WORKER_WORKFLOW_FILE="matrix-maintainer.yml")
    result = dispatch_worker_workflow(settings=settings, repo_full_name="matrix-hub",
                                      operation="repair_ci", controller_run_id="42")
    assert result.ok is True
    assert "/repos/agent-matrix/matrix-hub/actions/workflows/matrix-maintainer.yml/" in captured["url"]
    assert set(captured["json"]["inputs"]) == {"run_id", "task_json"}


def test_target_template_worker_gets_its_inputs(monkeypatch):
    captured = _capture(monkeypatch)
    settings = Settings(GITHUB_TOKEN="token", WORKER_WORKFLOW_FILE="matrix-codex-worker.yml")
    dispatch_worker_workflow(settings=settings, repo_full_name="acme/repo", operation="repair_ci")
    assert set(captured["json"]["inputs"]) == {"operation", "controller_run_id", "base_branch"}
