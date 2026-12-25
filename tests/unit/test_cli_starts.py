"""The matrix-codex CLI must import and run report-status (it used to fail
at import: cli.py imported a build_status function that did not exist)."""
import json

from typer.testing import CliRunner


def test_cli_imports_and_shows_help():
    from matrix_codex.cli import app

    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0, result.output
    assert "run-daily" in result.output


def test_report_status_keeps_existing_items(temp_settings, monkeypatch):
    from matrix_codex import cli
    from matrix_codex.models import RepoHealthReport

    report = RepoHealthReport(repo={"name": "demo", "full_name": "agent-matrix/demo",
                                    "clone_url": "https://x", "default_branch": "main"}, status="healthy")
    latest = temp_settings.state_dir / "latest_status.json"
    latest.write_text(json.dumps({"items": [report.model_dump(mode="json")]}), encoding="utf-8")
    monkeypatch.setattr(cli, "get_settings", lambda: temp_settings)

    result = CliRunner().invoke(cli.app, ["report-status"])
    assert result.exit_code == 0, result.output
    data = json.loads(latest.read_text(encoding="utf-8"))
    assert [i["repo"]["full_name"] for i in data["items"]] == ["agent-matrix/demo"]
    assert "maintainer" in data
    assert (temp_settings.status_site_dir / "data" / "summary.json").exists()
