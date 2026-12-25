"""PullRequestManager never force-pushes, pushes the work branch before
opening a PR, and refuses the base branch unless ALLOW_DIRECT_PUSH is on."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from git import Repo

from matrix_codex.gitpilot.pr_manager import PullRequestManager, PushRefused


class FakeGithub:
    def __init__(self):
        self.pulls = []

    def get_repo(self, name):
        def create_pull(**kw):
            self.pulls.append(kw)
            return SimpleNamespace(html_url=f"https://github.com/{name}/pull/1")
        return SimpleNamespace(create_pull=create_pull)


def _setup(tmp_path):
    remote = Repo.init(tmp_path / "remote.git", bare=True, initial_branch="main")
    work = Repo.init(tmp_path / "work", initial_branch="main")
    with work.config_writer() as cw:
        cw.set_value("user", "name", "t")
        cw.set_value("user", "email", "t@example.com")
    (tmp_path / "work" / "README.md").write_text("hi\n")
    work.git.add(A=True)
    work.index.commit("init")
    work.create_remote("origin", str(tmp_path / "remote.git"))
    work.git.push("origin", "main")
    return remote, work


def _manager(direct=False, autofix=True):
    settings = SimpleNamespace(github_token=None, allow_direct_push=direct, allow_autofix_pr=autofix)
    m = PullRequestManager.__new__(PullRequestManager)
    m.settings, m.client = settings, FakeGithub()
    return m


def test_branch_is_pushed_before_the_pr_by_default(tmp_path):
    remote, _work = _setup(tmp_path)
    (tmp_path / "work" / "fix.txt").write_text("fix\n")
    m = _manager()
    url = m.commit_push_and_open_pr("acme/repo", tmp_path / "work", "matrix-codex/fix-1", "main")
    assert url == "https://github.com/acme/repo/pull/1"
    assert "matrix-codex/fix-1" in [h.name for h in remote.heads]  # was never pushed before
    assert m.client.pulls[0]["head"] == "matrix-codex/fix-1"


def test_never_overwrites_a_branch_that_moved_on_the_remote(tmp_path):
    remote, _work = _setup(tmp_path)
    other = Repo.clone_from(str(tmp_path / "remote.git"), tmp_path / "other")
    with other.config_writer() as cw:
        cw.set_value("user", "name", "o")
        cw.set_value("user", "email", "o@example.com")
    other.git.checkout("-b", "matrix-codex/fix-1")
    (tmp_path / "other" / "theirs.txt").write_text("someone else's work\n")
    other.git.add(A=True)
    other.index.commit("theirs")
    other.git.push("origin", "matrix-codex/fix-1")
    theirs = remote.heads["matrix-codex/fix-1"].commit.hexsha

    (tmp_path / "work" / "fix.txt").write_text("fix\n")
    m = _manager()
    with pytest.raises(PushRefused):
        m.commit_push_and_open_pr("acme/repo", tmp_path / "work", "matrix-codex/fix-1", "main")
    assert remote.heads["matrix-codex/fix-1"].commit.hexsha == theirs
    assert m.client.pulls == []


def test_base_branch_refused_without_direct_push(tmp_path):
    remote, work = _setup(tmp_path)
    before = remote.heads["main"].commit.hexsha
    (tmp_path / "work" / "fix.txt").write_text("fix\n")
    with pytest.raises(PushRefused):
        _manager(direct=False).commit_push_and_open_pr("acme/repo", tmp_path / "work", "main", "main")
    assert remote.heads["main"].commit.hexsha == before
    assert work.head.commit.message == "init"  # nothing committed locally either


def test_direct_push_to_base_is_a_normal_push_and_opens_no_pr(tmp_path):
    remote, work = _setup(tmp_path)
    (tmp_path / "work" / "fix.txt").write_text("fix\n")
    m = _manager(direct=True)
    assert m.commit_push_and_open_pr("acme/repo", tmp_path / "work", "main", "main") is None
    assert remote.heads["main"].commit.hexsha == work.head.commit.hexsha
    assert m.client.pulls == []


def test_no_push_when_prs_are_disabled(tmp_path):
    remote, _work = _setup(tmp_path)
    (tmp_path / "work" / "fix.txt").write_text("fix\n")
    assert _manager(autofix=False).commit_push_and_open_pr("acme/repo", tmp_path / "work", "x/fix", "main") is None
    assert "x/fix" not in [h.name for h in remote.heads]
