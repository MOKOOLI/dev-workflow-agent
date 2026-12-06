from unittest.mock import patch

import pytest

from dev_workflow_agent.github_context import fetch_github_commit_context


def test_fetches_actions_runs_and_changed_files_for_commit():
    with patch(
        "dev_workflow_agent.github_context._get_json",
        side_effect=[
            {
                "workflow_runs": [
                    {
                        "name": "CI",
                        "status": "completed",
                        "conclusion": "failure",
                        "html_url": "https://github.com/acme/app/actions/runs/42",
                        "created_at": "2026-12-06T12:00:00Z",
                    }
                ]
            },
            {
                "files": [
                    {
                        "filename": "src/app.ts",
                        "status": "modified",
                        "additions": 12,
                        "deletions": 4,
                        "changes": 16,
                        "patch": "must not be copied",
                    }
                ]
            },
        ],
    ) as get_json:
        context = fetch_github_commit_context(
            "read-only-token", "acme/app", "abcdef1234567890"
        )

    assert context.repository == "acme/app"
    assert context.commit_sha == "abcdef1234567890"
    assert context.workflow_runs[0]["conclusion"] == "failure"
    assert context.changed_files[0]["filename"] == "src/app.ts"
    assert context.changed_files[0]["additions"] == 12
    assert "patch" not in context.changed_files[0]
    assert get_json.call_count == 2
    assert get_json.call_args_list[0].args[2] == {
        "head_sha": "abcdef1234567890",
        "per_page": 10,
    }


@pytest.mark.parametrize(
    "repository,sha,run_limit,file_limit",
    [
        ("bad-repository", "abcdef1234567", 10, 50),
        ("owner/..", "abcdef1234567", 10, 50),
        ("owner/repo", "not-a-sha", 10, 50),
        ("owner/repo", "abcdef1234567", 0, 50),
        ("owner/repo", "abcdef1234567", 10, 101),
    ],
)
def test_validates_github_context_inputs(repository, sha, run_limit, file_limit):
    with pytest.raises(ValueError):
        fetch_github_commit_context(
            "token",
            repository,
            sha,
            run_limit=run_limit,
            file_limit=file_limit,
        )


def test_rejects_unexpected_actions_response():
    with patch(
        "dev_workflow_agent.github_context._get_json",
        return_value={"runs": []},
    ):
        with pytest.raises(ValueError, match="Actions response"):
            fetch_github_commit_context("token", "owner/repo", "abcdef1234567")
