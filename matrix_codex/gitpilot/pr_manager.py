from __future__ import annotations

from git import GitCommandError, Repo
from github import Github

from matrix_codex.constants import STANDARD_COMMIT_MESSAGE
from matrix_codex.settings import Settings


class PushRefused(RuntimeError):
    """A push was not allowed by settings or was rejected by the remote."""


class PullRequestManager:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = Github(settings.github_token) if settings.github_token else Github()

    def commit_push_and_open_pr(
        self,
        repo_full_name: str,
        repo_dir,
        branch_name: str,
        base_branch: str,
        title: str | None = None,
        body: str | None = None,
    ) -> str | None:
        to_base = branch_name == base_branch
        if to_base and not self.settings.allow_direct_push:
            raise PushRefused(f"refusing to commit to base branch {base_branch!r} (ALLOW_DIRECT_PUSH is off)")

        repo = Repo(repo_dir)
        repo.git.checkout("-B", branch_name)
        repo.git.add(A=True)
        if not repo.is_dirty(untracked_files=True):
            return None
        repo.index.commit(STANDARD_COMMIT_MESSAGE)

        if not to_base and not self.settings.allow_autofix_pr:
            return None

        # Never force: a rejected push (the branch moved on the remote) must
        # fail loudly instead of overwriting someone else's commits.
        origin = repo.remote(name="origin")
        try:
            results = origin.push(refspec=f"{branch_name}:{branch_name}")
        except GitCommandError as exc:
            raise PushRefused(f"push of {branch_name!r} failed: {exc.stderr.strip()[:200]}") from None
        for info in results:
            if info.flags & (info.ERROR | info.REJECTED | info.REMOTE_REJECTED | info.REMOTE_FAILURE):
                raise PushRefused(f"push of {branch_name!r} was rejected: {info.summary.strip()}")

        if to_base:
            return None

        gh_repo = self.client.get_repo(repo_full_name)
        pr = gh_repo.create_pull(
            title=title or STANDARD_COMMIT_MESSAGE,
            body=body or "Automated standards and health maintenance update.",
            head=branch_name,
            base=base_branch,
        )
        return pr.html_url
