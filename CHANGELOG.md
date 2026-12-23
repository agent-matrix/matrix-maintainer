# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Security
- Worker workflows (`repo-maintenance-worker.yml`, `target-repo-template/.../matrix-codex-worker.yml`, `matrix_codex/worker_templates/matrix-maintainer.yml`) no longer interpolate `${{ inputs.* }}` into shell scripts; inputs go through `env:` and `operation` is validated against `^[a-z0-9][a-z0-9_.-]{0,63}$` first.

### Fixed
- The `matrix-codex` CLI failed at import (`build_status` was missing from `reporting/status_builder.py`), so every CLI-based workflow failed immediately. `report-status` now keeps the existing repo reports.
- The health scanner no longer invents `ci_missing_recent_success` / `dependency_review_due` for every repo. It reports `ci_latest_run_failed` only when the latest completed GitHub Actions run on the repo's branch did not succeed, and nothing when that can't be read.
- Repo names from `config/repositories.yml` are qualified with the organization (`agent-matrix/matrix-hub`), so dispatch URLs and `config/tasks.yml` overrides match.
- Dispatches to known worker workflows send only the inputs those workflows declare (GitHub rejects undeclared inputs).
- `matrix-hub`'s branch in `config/repositories.yml` is `master`.

### Added
- **SelfRepair control-plane sender**: `matrix-codex submit-maintenance` + daily cron submit dry-run maintenance requests (`POST /v1/plans`) per inventory repo (pilot: `agent-matrix/network.matrixhub`); `GitPilotAgent` now calls GitPilot's bearer-gated coder API.

- Standardized repository governance files (SECURITY.md, CODE_OF_CONDUCT.md,
  CODEOWNERS, .editorconfig, .gitattributes) as part of the Agent-Matrix
  alive-system synchronization.
