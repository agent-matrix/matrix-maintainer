from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable

import httpx
import yaml

from matrix_codex.models import HealthIssue

# (full_name, branch) -> latest completed run as {"conclusion", "html_url", "name"},
# or None when it can't be determined (no token, API error, no runs).
CiLookup = Callable[[str, str], "dict | None"]


@dataclass(slots=True)
class ScannerConfig:
    repositories_file: Path
    github_token: str | None = None
    organization: str | None = None
    ci_lookup: CiLookup | None = None


def full_repo_name(name: str, organization: str | None) -> str:
    """'matrix-hub' -> 'agent-matrix/matrix-hub'; 'owner/repo' is kept."""
    name = name.strip()
    if "/" in name or not organization:
        return name
    return f"{organization}/{name}"


def github_ci_lookup(token: str) -> CiLookup:
    def lookup(full_name: str, branch: str) -> dict | None:
        try:
            resp = httpx.get(
                f"https://api.github.com/repos/{full_name}/actions/runs",
                params={"branch": branch, "status": "completed", "per_page": 1},
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
                timeout=20.0,
            )
        except httpx.HTTPError:
            return None
        if resp.status_code != 200:
            return None
        try:
            data = resp.json()
        except ValueError:
            return None             # malformed body: state unknown, report nothing
        runs = data.get("workflow_runs") if isinstance(data, dict) else None
        if not isinstance(runs, list) or not runs or not isinstance(runs[0], dict):
            return None
        return runs[0]

    return lookup


FAILED_CONCLUSIONS = frozenset({"failure", "timed_out", "startup_failure"})


class HealthScanner:
    """Detection engine for repo-level maintenance signals.

    Reports only what it verified. Today that is one signal: the latest
    completed GitHub Actions run on the repo's branch did not succeed. When
    the state can't be read (no token, API error, no runs) nothing is
    reported, rather than assuming a problem; previously every configured
    repo got two unverified issues on every run.
    """

    def __init__(self, config: ScannerConfig) -> None:
        self.config = config

    def scan(self) -> list[HealthIssue]:
        payload = yaml.safe_load(self.config.repositories_file.read_text(encoding="utf-8")) or {}
        org = self.config.organization or payload.get("organization")
        default_branch = payload.get("default_branch", "main")
        lookup = self.config.ci_lookup
        if lookup is None and self.config.github_token:
            lookup = github_ci_lookup(self.config.github_token)

        issues: list[HealthIssue] = []
        for repo in payload.get("repositories", []):
            name = repo.get("name")
            if not name or not repo.get("run_tests", True) or lookup is None:
                continue
            full_name = full_repo_name(name, org)
            branch = repo.get("branch") or default_branch
            run = lookup(full_name, branch)
            # Only real failures count: a cancelled, stale or action_required
            # run says nothing about the code and must not trigger a repair.
            conclusion = run.get("conclusion") if isinstance(run, dict) else None
            if not isinstance(conclusion, str) or conclusion not in FAILED_CONCLUSIONS:
                continue
            issues.append(
                HealthIssue(
                    repo=full_name,
                    issue_type="ci_latest_run_failed",
                    details=f"Latest completed CI run on {branch} concluded '{run.get('conclusion')}'.",
                    severity="medium",
                    metadata={
                        "source": "github_actions",
                        "profile": repo.get("profile", "unknown"),
                        "branch": branch,
                        "run_url": run.get("html_url", ""),
                        "workflow": run.get("name", ""),
                    },
                )
            )
        return issues
