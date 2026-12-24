# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Security
- Write endpoints (`POST /event` in the status backend and the control API, `POST /maintainer/event`, `POST /dispatch`, `POST /improvements/evaluate`) require `MATRIX_API_TOKEN` (32+ characters, `Authorization: Bearer` or `X-Matrix-Token`, constant-time compare). Without a configured token they answer 503.
- Raw internal records (`GET /maintainer/runs`, `/tasks`, `/events`, `/health_scans`) need the same token. The public dashboard feeds (`/status`, `/ws`) carry only repository, status and time, never event payloads or run details.
- The status backend's CORS no longer allows every origin with credentials: only `STATUS_CORS_ORIGINS` (empty by default), GET only, no credentials.

### Fixed
- The status backend failed at import: `matrix_codex/api/routes.py` imported a `repo_root` helper that did not exist. It now uses `STATE_DIR` like the rest of the service.

### Added
- **SelfRepair control-plane sender**: `matrix-codex submit-maintenance` + daily cron submit dry-run maintenance requests (`POST /v1/plans`) per inventory repo (pilot: `agent-matrix/network.matrixhub`); `GitPilotAgent` now calls GitPilot's bearer-gated coder API.

- Standardized repository governance files (SECURITY.md, CODE_OF_CONDUCT.md,
  CODEOWNERS, .editorconfig, .gitattributes) as part of the Agent-Matrix
  alive-system synchronization.
