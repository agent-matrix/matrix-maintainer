from __future__ import annotations

from dataclasses import dataclass
import json

import httpx

from matrix_codex.models import MaintenanceTask
from matrix_codex.settings import Settings


# Inputs each worker workflow declares under `workflow_dispatch`. GitHub
# rejects a dispatch that sends undeclared inputs (HTTP 422), so known
# workflows only receive their own inputs. Unknown files get the full set.
WORKFLOW_INPUTS: dict[str, set[str]] = {
    "matrix-maintainer.yml": {"run_id", "task_json"},
    "matrix-codex-worker.yml": {"operation", "controller_run_id", "base_branch"},
}


@dataclass
class DispatchResult:
    ok: bool
    worker_url: str | None = None
    error: str | None = None


def dispatch_worker_workflow(
    *,
    settings: Settings,
    repo_full_name: str,
    operation: str,
    base_branch: str | None = None,
    controller_run_id: str | None = None,
    task: MaintenanceTask | None = None,
) -> DispatchResult:
    if not settings.github_token:
        return DispatchResult(ok=False, error="missing_github_token")

    if "/" not in repo_full_name:  # bare names would produce repos/<name>/... URLs
        repo_full_name = f"{settings.github_org}/{repo_full_name}"
    workflow_file = settings.worker_workflow_file
    url = f"https://api.github.com/repos/{repo_full_name}/actions/workflows/{workflow_file}/dispatches"
    headers = {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    dispatch_ref = base_branch or settings.github_base_branch
    inputs = {
        "operation": operation,
        "controller_run_id": controller_run_id or "",
        "base_branch": dispatch_ref,
        "run_id": controller_run_id or "",
        "task_json": json.dumps(task.model_dump(mode="json") if task else {}),
    }
    declared = WORKFLOW_INPUTS.get(workflow_file)
    if declared is not None:
        inputs = {k: v for k, v in inputs.items() if k in declared}
    payload = {"ref": dispatch_ref, "inputs": inputs}
    resp = httpx.post(url, headers=headers, json=payload, timeout=30.0)
    if resp.status_code in {200, 201, 204}:
        return DispatchResult(ok=True, worker_url=f"https://github.com/{repo_full_name}/actions")
    return DispatchResult(ok=False, error=f"dispatch_failed:{resp.status_code}")
