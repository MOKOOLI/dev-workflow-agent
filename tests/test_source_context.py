import base64
from unittest.mock import patch

import pytest

from dev_workflow_agent.source_context import (
    fetch_github_source_context,
    source_context_to_markdown,
)


def github_file(content):
    return {
        "type": "file",
        "size": len(content),
        "encoding": "base64",
        "content": base64.b64encode(content).decode("ascii"),
    }


def test_fetches_bounded_source_preview_and_redacts_secrets():
    source = b"API_TOKEN=ghp_abcdefghijklmnopqrstuvwxyz1234567890\nprint('hello')\n"
    with patch(
        "dev_workflow_agent.source_context._get_json",
        return_value=github_file(source),
    ) as request:
        result = fetch_github_source_context(
            "token", "owner/repo", "a" * 40, ["src/app.py"]
        )
    assert result[0]["status"] == "available"
    assert "[REDACTED]" in result[0]["preview"]
    assert "ghp_abcdefghijklmnopqrstuvwxyz1234567890" not in result[0]["preview"]
    assert result[0]["patch_generated"] is False
    assert request.call_args.args[1] == "/repos/owner/repo/contents/src/app.py"


@pytest.mark.parametrize("path", ["../secret", "/etc/passwd", "src\\..\\secret", "src//app.py"])
def test_rejects_unsafe_paths(path):
    with pytest.raises(ValueError):
        fetch_github_source_context("token", "owner/repo", "a" * 40, [path])


def test_oversized_file_is_unavailable_not_returned():
    payload = github_file(b"x" * (64 * 1024 + 1))
    with patch("dev_workflow_agent.source_context._get_json", return_value=payload):
        result = fetch_github_source_context("token", "owner/repo", "a" * 40, ["big.txt"])
    assert result[0]["status"] == "unavailable"
    assert "not eligible" in result[0]["reason"]


def test_markdown_states_context_is_not_a_patch():
    items = [{
        "path": "src/app.ts",
        "status": "available",
        "commit_sha": "a" * 40,
        "preview": "const value = 1;",
        "preview_lines": 1,
        "truncated": False,
        "patch_generated": False,
    }]
    report = source_context_to_markdown(items)
    assert "not proposed edits" in report
    assert "const value = 1;" in report
