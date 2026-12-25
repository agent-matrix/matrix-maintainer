"""The tree the workflow pushes to the Space must hold everything its Dockerfile copies."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/sync-matrix-codex-status-to-hf-space.yml"


@pytest.mark.skipif(not shutil.which("bash"), reason="bash not available")
def test_deploy_tree_contains_every_dockerfile_source(tmp_path: Path) -> None:
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["sync-to-hub"]["steps"]
    script = next(s["run"] for s in steps if s.get("name") == "Build deploy tree")
    env_file = tmp_path / "env"
    env = {**os.environ, "GITHUB_ENV": str(env_file), "TMPDIR": str(tmp_path)}
    subprocess.run(["bash", "-e", "-c", script], cwd=ROOT, env=env, check=True)
    tree = Path(env_file.read_text(encoding="utf-8").strip().partition("=")[2])

    sources = []
    for line in (tree / "Dockerfile").read_text(encoding="utf-8").splitlines():
        if line.startswith("COPY ") and "--from=" not in line:
            sources += [a for a in line.split()[1:-1] if not re.match(r"--", a)]
    assert "deploy/huggingface/start.sh" in sources
    missing = [s for s in sources if not (tree / s).exists()]
    assert missing == []
    assert os.access(tree / "deploy/huggingface/start.sh", os.X_OK)
