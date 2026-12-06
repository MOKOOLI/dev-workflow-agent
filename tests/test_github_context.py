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



def test_verifies_live_github_actions_run_metadata():
    with patch(
        "dev_workflow_agent.github_context._get_json",
        return_value={
            "repository": {"full_name": "acme/app"},
            "head_sha": "a" * 40,
            "status": "completed",
            "conclusion": "success",
            "html_url": "https://github.com/acme/app/actions/runs/42",
        },
    ) as get_json:
        from dev_workflow_agent.github_context import verify_github_actions_run

        evidence = verify_github_actions_run("token", "acme/app", "42", "a" * 40)

    assert evidence["verified"] is True
    assert evidence["verified_by"] == "github_api"
    assert evidence["commit_sha"] == "a" * 40
    assert get_json.call_args.args[1] == "/repos/acme/app/actions/runs/42"


@pytest.mark.parametrize(
    "payload,expected",
    [
        ({"repository": {"full_name": "other/repo"}, "head_sha": "a" * 40, "status": "completed", "conclusion": "success", "html_url": "https://github.com/other/repo/actions/runs/42"}, "different repository"),
        ({"repository": {"full_name": "acme/app"}, "head_sha": "b" * 40, "status": "completed", "conclusion": "success", "html_url": "https://github.com/acme/app/actions/runs/42"}, "does not match"),
        ({"repository": {"full_name": "acme/app"}, "head_sha": "a" * 40, "status": "in_progress", "conclusion": None, "html_url": "https://github.com/acme/app/actions/runs/42"}, "not completed successfully"),
    ],
)
def test_rejects_untrusted_github_actions_run_metadata(payload, expected):
    from dev_workflow_agent.github_context import verify_github_actions_run

    with patch("dev_workflow_agent.github_context._get_json", return_value=payload):
        with pytest.raises(ValueError, match=expected):
            verify_github_actions_run("token", "acme/app", "42", "a" * 40)


def test_rejects_invalid_github_run_id_before_network_call():
    from dev_workflow_agent.github_context import verify_github_actions_run

    with pytest.raises(ValueError, match="run ID"):
        verify_github_actions_run("token", "acme/app", "42?access_token=x", "a" * 40)
