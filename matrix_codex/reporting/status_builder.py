from __future__ import annotations

import json

from matrix_codex.models import RepoHealthReport, SiteSummary
from matrix_codex.reporting.repo_status import to_repo_item


def build_summary(title: str, description: str, reports: list[RepoHealthReport]) -> SiteSummary:
    summary = SiteSummary(title=title, description=description)
    for report in reports:
        summary.__dict__[report.status] = summary.__dict__.get(report.status, 0) + 1
    return summary


def export_summary_json(path, summary: SiteSummary) -> None:
    path.write_text(summary.model_dump_json(indent=2), encoding="utf-8")


def export_repos_json(path, reports: list[RepoHealthReport]) -> None:
    payload = {"items": [to_repo_item(report) for report in reports]}
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def build_status(settings) -> dict:
    """Current status payload for `report-status`.

    Keeps the repo reports written by the last `run-daily` (`items` in
    state/latest_status.json), so refreshing the status never wipes them.
    The CLI imported this function but it did not exist, so the whole
    `matrix-codex` command failed to start.
    """
    path = settings.state_dir / "latest_status.json"
    try:
        current = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, ValueError):
        current = {}
    items = current.get("items") if isinstance(current, dict) else None
    return {"items": items if isinstance(items, list) else []}
