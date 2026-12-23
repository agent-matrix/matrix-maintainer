# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed
- Status Space live updates: the dashboard opened `ws://localhost:8000/ws`, which a browser can't reach on a Space (only port 7860 is exposed). It now connects to `/ws` on its own origin, Next.js proxies `/ws` to the backend (`BACKEND_ORIGIN`, default `http://127.0.0.1:8000`, resolved at build), and when the socket drops the page polls `/api/status` every 15 s and reconnects with backoff. `NEXT_PUBLIC_WS_URL` still overrides the URL.
- The frontend build failed with current TypeScript (6.x, which Next.js installed on demand): TypeScript and the React/Node types are now pinned as devDependencies, and `tsconfig.json` / `next-env.d.ts` are committed.

### Added
- **SelfRepair control-plane sender**: `matrix-codex submit-maintenance` + daily cron submit dry-run maintenance requests (`POST /v1/plans`) per inventory repo (pilot: `agent-matrix/network.matrixhub`); `GitPilotAgent` now calls GitPilot's bearer-gated coder API.

- Standardized repository governance files (SECURITY.md, CODE_OF_CONDUCT.md,
  CODEOWNERS, .editorconfig, .gitattributes) as part of the Agent-Matrix
  alive-system synchronization.
