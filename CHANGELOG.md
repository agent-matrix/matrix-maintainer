# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Security
- Worker workflows (`repo-maintenance-worker.yml`, `target-repo-template/.../matrix-codex-worker.yml`, `matrix_codex/worker_templates/matrix-maintainer.yml`) no longer interpolate `${{ inputs.* }}` into shell scripts; inputs go through `env:` and `operation` is validated against `^[a-z0-9][a-z0-9_.-]{0,63}$` first.
- Write endpoints (`POST /event` in the status backend and the control API, `POST /maintainer/event`, `POST /dispatch`, `POST /improvements/evaluate`) require `MATRIX_API_TOKEN` (32+ characters, `Authorization: Bearer` or `X-Matrix-Token`, constant-time compare). Without a configured token they answer 503.
- Raw internal records (`GET /maintainer/runs`, `/tasks`, `/events`, `/health_scans`) need the same token. The public dashboard feeds (`/status`, `/ws`) carry only repository, status and time, never event payloads or run details.
- The status backend's CORS no longer allows every origin with credentials: only `STATUS_CORS_ORIGINS` (empty by default), GET only, no credentials.

### Fixed
- The `matrix-codex` CLI failed at import (`build_status` was missing from `reporting/status_builder.py`), so every CLI-based workflow failed immediately. `report-status` now keeps the existing repo reports.
- The health scanner no longer invents `ci_missing_recent_success` / `dependency_review_due` for every repo. It reports `ci_latest_run_failed` only when the latest completed GitHub Actions run on the repo's branch did not succeed, and nothing when that can't be read.
- Repo names from `config/repositories.yml` are qualified with the organization (`agent-matrix/matrix-hub`), so dispatch URLs and `config/tasks.yml` overrides match.
- Dispatches to known worker workflows send only the inputs those workflows declare (GitHub rejects undeclared inputs).
- `matrix-hub`'s branch in `config/repositories.yml` is `master`.
- The status backend failed at import: `matrix_codex/api/routes.py` imported a `repo_root` helper that did not exist. It now uses `STATE_DIR` like the rest of the service.
- `PullRequestManager` no longer force-pushes. The work branch is pushed with a normal push before the PR is opened (previously it was pushed only when `ALLOW_DIRECT_PUSH` was on, so with the defaults the PR pointed at a branch that was never pushed). A rejected push raises `PushRefused` instead of overwriting the remote branch, and committing to the base branch requires `ALLOW_DIRECT_PUSH`.
- The Hugging Face Space image could not start the status backend: it installed only fastapi and uvicorn and copied only `apps/backend`, but the backend imports `matrix_codex`. The image now installs the package, runs as uid 1000 with writable state under `/tmp/matrix-codex`, and points the frontend's `/status` proxy at the in-container backend. The Space sync workflow now ships `matrix_codex/` and `pyproject.toml`, and redeploys when they change.
- Status Space live updates: the dashboard opened `ws://localhost:8000/ws`, which a browser can't reach on a Space (only port 7860 is exposed). It now connects to `/ws` on its own origin, Next.js proxies `/ws` to the backend (`BACKEND_ORIGIN`, default `http://127.0.0.1:8000`, resolved at build), and when the socket drops the page polls `/api/status` every 15 s and reconnects with backoff. `NEXT_PUBLIC_WS_URL` still overrides the URL.
- The frontend build failed with current TypeScript (6.x, which Next.js installed on demand): TypeScript and the React/Node types are now pinned as devDependencies, and `tsconfig.json` / `next-env.d.ts` are committed.

### Added
- **SelfRepair control-plane sender**: `matrix-codex submit-maintenance` + daily cron submit dry-run maintenance requests (`POST /v1/plans`) per inventory repo (pilot: `agent-matrix/network.matrixhub`); `GitPilotAgent` now calls GitPilot's bearer-gated coder API.
- Standardized repository governance files (SECURITY.md, CODE_OF_CONDUCT.md,
  CODEOWNERS, .editorconfig, .gitattributes) as part of the Agent-Matrix
  alive-system synchronization.
