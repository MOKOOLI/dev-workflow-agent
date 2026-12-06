"""Read-only GitHub commit and workflow context for deployment correlation."""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from dev_workflow_agent.providers import _get_json

_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_COMMIT_PATTERN = re.compile(r"^[0-9a-fA-F]{7,64}$")


@dataclass(frozen=True)
class GitHubCommitContext:
    """CI workflow outcomes and changed-file summary for one commit."""

    repository: str
    commit_sha: str
    workflow_runs: list[dict[str, Any]]
    changed_files: list[dict[str, Any]]
    total_changed_files: int


def fetch_github_commit_context(
    token: str,
    repository: str,
    commit_sha: str,
    *,
    run_limit: int = 10,
    file_limit: int = 50,
) -> GitHubCommitContext:
    """Fetch read-only workflow and changed-file context for a deployment commit."""
    if (
        not _REPOSITORY_PATTERN.fullmatch(repository)
        or any(part in {".", ".."} for part in repository.split("/"))
    ):
        raise ValueError("Repository must use the owner/repository format.")
    if not _COMMIT_PATTERN.fullmatch(commit_sha):
        raise ValueError("Invalid Git commit SHA.")
    if not 1 <= run_limit <= 50:
        raise ValueError("run_limit must be between 1 and 50")
    if not 1 <= file_limit <= 100:
        raise ValueError("file_limit must be between 1 and 100")

    encoded_repo = urllib.parse.quote(repository, safe="/")
    encoded_sha = urllib.parse.quote(commit_sha, safe="")
    runs_payload = _get_json(
        "https://api.github.com",
        f"/repos/{encoded_repo}/actions/runs",
        {"head_sha": commit_sha, "per_page": run_limit},
        token,
    )
    if not isinstance(runs_payload, dict) or not isinstance(runs_payload.get("workflow_runs"), list):
        raise ValueError("GitHub Actions response had an unexpected format.")

    workflow_runs: list[dict[str, Any]] = []
    for run in runs_payload["workflow_runs"]:
        if not isinstance(run, dict):
            continue
        workflow_runs.append(
            {
                "name": run.get("name") if isinstance(run.get("name"), str) else "Workflow",
                "status": run.get("status") if isinstance(run.get("status"), str) else "unknown",
                "conclusion": (
                    run.get("conclusion") if isinstance(run.get("conclusion"), str) else None
                ),
                "html_url": run.get("html_url") if isinstance(run.get("html_url"), str) else None,
                "created_at": run.get("created_at") if isinstance(run.get("created_at"), str) else None,
            }
        )

    commit_payload = _get_json(
        "https://api.github.com",
        f"/repos/{encoded_repo}/commits/{encoded_sha}",
        {},
        token,
    )
    raw_files = commit_payload.get("files", []) if isinstance(commit_payload, dict) else []
    if not isinstance(raw_files, list):
        raise ValueError("GitHub commit response had an unexpected file list.")

    changed_files: list[dict[str, Any]] = []
    for item in raw_files[:file_limit]:
        if not isinstance(item, dict):
            continue
        filename = item.get("filename")
        if not isinstance(filename, str):
            continue
        changed_files.append(
            {
                "filename": filename[:500],
                "status": item.get("status") if isinstance(item.get("status"), str) else "modified",
                "additions": item.get("additions") if isinstance(item.get("additions"), int) else 0,
                "deletions": item.get("deletions") if isinstance(item.get("deletions"), int) else 0,
                "changes": item.get("changes") if isinstance(item.get("changes"), int) else 0,
            }
        )

    return GitHubCommitContext(
        repository=repository,
        commit_sha=commit_sha,
        workflow_runs=workflow_runs,
        changed_files=changed_files,
        total_changed_files=len(raw_files),
    )



def verify_github_actions_run(
    token: str,
    repository: str,
    run_id: str,
    expected_commit_sha: str,
) -> dict[str, Any]:
    """Fetch one GitHub Actions run and verify its repository, commit and success state.

    This checks live GitHub API metadata. It does not prove that a deployment
    succeeded or that a validated patch is present in the commit.
    """
    if (
        not _REPOSITORY_PATTERN.fullmatch(repository)
        or any(part in {".", ".."} for part in repository.split("/"))
    ):
        raise ValueError("Repository must use the owner/repository format.")
    if not isinstance(run_id, str) or not re.fullmatch(r"[0-9]{1,20}", run_id):
        raise ValueError("GitHub Actions run ID must contain 1 to 20 digits.")
    if not re.fullmatch(r"[0-9a-fA-F]{40,64}", expected_commit_sha):
        raise ValueError("Expected commit must be a full 40- to 64-character Git SHA.")

    encoded_repo = urllib.parse.quote(repository, safe="/")
    payload = _get_json(
        "https://api.github.com",
        f"/repos/{encoded_repo}/actions/runs/{run_id}",
        {},
        token,
    )
    if not isinstance(payload, dict):
        raise ValueError("GitHub Actions run response had an unexpected format.")

    actual_repository = payload.get("repository")
    actual_repository = (
        actual_repository.get("full_name") if isinstance(actual_repository, dict) else None
    )
    actual_commit = payload.get("head_sha")
    status = payload.get("status")
    conclusion = payload.get("conclusion")
    html_url = payload.get("html_url")

    if actual_repository != repository:
        raise ValueError("GitHub Actions run belongs to a different repository.")
    if not isinstance(actual_commit, str) or actual_commit.lower() != expected_commit_sha.lower():
        raise ValueError("GitHub Actions run commit does not match the recovery commit.")
    if status != "completed" or conclusion != "success":
        raise ValueError(
            "GitHub Actions run is not completed successfully; "
            f"observed status={status!r}, conclusion={conclusion!r}."
        )
    expected_path = f"/{repository}/actions/runs/{run_id}"
    try:
        parsed_url = urllib.parse.urlsplit(html_url) if isinstance(html_url, str) else None
    except ValueError:
        parsed_url = None
    if (
        parsed_url is None
        or parsed_url.scheme != "https"
        or parsed_url.netloc != "github.com"
        or parsed_url.path != expected_path
        or parsed_url.username is not None
        or parsed_url.password is not None
    ):
        raise ValueError("GitHub Actions run URL did not match the requested run.")

    return {
        "provider": "github-actions",
        "repository": repository,
        "run_id": run_id,
        "url": html_url,
        "commit_sha": actual_commit.lower(),
        "status": status,
        "conclusion": conclusion,
        "verified_by": "github_api",
        "verified": True,
        "observed_at": datetime.now(UTC).isoformat(),
    }
