from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

import pytest

from dev_workflow_agent.deployment import analyze_deployment_text
from dev_workflow_agent.providers import (
    ProviderAPIError,
    _get_json,
    fetch_render_latest_deployment,
    fetch_vercel_failed_deployment,
)


def test_fetch_vercel_failed_deployment_normalizes_build_events():
    with patch(
        "dev_workflow_agent.providers._get_json",
        side_effect=[
            {
                "deployments": [
                    {
                        "id": "dpl_123",
                        "url": "example.vercel.app",
                        "state": "ERROR",
                        "meta": {
                            "githubCommitSha": "abc123",
                            "githubCommitMessage": "fix build",
                        },
                    }
                ]
            },
            {"events": [{"text": "Type error: Property 'data' does not exist on type 'AlertItem[]'."}]},
        ],
    ) as get_json:
        bundle = fetch_vercel_failed_deployment("fake-token", "prj_123", "team_123")

    assert bundle.provider == "vercel"
    assert bundle.deployment_id == "dpl_123"
    assert bundle.status == "ERROR"
    assert bundle.commit_sha == "abc123"
    assert "Property 'data' does not exist" in bundle.log_text
    assert get_json.call_count == 2
    assert analyze_deployment_text(bundle.log_text)[0].rule_id == "typescript-property-not-found"


def test_vercel_client_rejects_empty_failed_deployment_list():
    with patch(
        "dev_workflow_agent.providers._get_json",
        return_value={"deployments": []},
    ):
        with pytest.raises(ProviderAPIError, match="No failed Vercel deployments"):
            fetch_vercel_failed_deployment("fake-token", "prj_123", "team_123")


def test_render_correlates_failed_deploy_with_build_events_and_logs():
    deploys = [
        {
            "deploy": {
                "id": "dep_latest",
                "status": "live",
                "createdAt": "2026-12-06T10:00:00Z",
            }
        },
        {
            "deploy": {
                "id": "dep_failed",
                "status": "build_failed",
                "createdAt": "2026-12-06T09:00:00Z",
                "finishedAt": "2026-12-06T09:05:00Z",
                "commit": {"id": "deadbeef", "message": "broken deploy"},
            }
        },
    ]
    events = [
        {
            "event": {
                "type": "build_started",
                "details": {
                    "buildId": "build_failed",
                    "trigger": {"newCommit": "deadbeef"},
                },
            }
        },
        {
            "event": {
                "type": "deploy_ended",
                "details": {"deployId": "dep_failed", "deployStatus": "failed"},
            }
        },
    ]
    with patch(
        "dev_workflow_agent.providers._get_json",
        side_effect=[
            deploys,
            events,
            {"logs": [{"message": "Failed to install dependencies"}]},
        ],
    ) as get_json:
        bundle = fetch_render_latest_deployment("fake-token", "srv_123", "owner_123")

    assert bundle.provider == "render"
    assert bundle.deployment_id == "dep_failed"
    assert bundle.status == "build_failed"
    assert bundle.commit_sha == "deadbeef"
    assert "Failed to install dependencies" in bundle.log_text
    assert "Render event deploy_ended" in bundle.log_text
    assert analyze_deployment_text(bundle.log_text)[0].rule_id == "render-dependency-install"
    log_request = get_json.call_args_list[2]
    assert log_request.args[2]["ownerId"] == "owner_123"
    assert log_request.args[2]["resource"] == ["srv_123"]
    assert log_request.args[2]["build"] == ["build_failed"]
    assert "type" not in log_request.args[2]


def test_render_fetches_time_bounded_logs_even_when_build_id_is_missing():
    with patch(
        "dev_workflow_agent.providers._get_json",
        side_effect=[
            [{"id": "dep_123", "status": "live", "commit": {}}],
            [],
            {"logs": []},
        ],
    ) as get_json:
        bundle = fetch_render_latest_deployment("fake-token", "srv_123", "owner_123")

    assert bundle.deployment_id == "dep_123"
    assert bundle.log_text == ""
    log_request = get_json.call_args_list[2]
    assert log_request.args[2]["ownerId"] == "owner_123"
    assert log_request.args[2]["resource"] == ["srv_123"]
    assert "build" not in log_request.args[2]


@pytest.mark.parametrize(
    "provider_call",
    [
        lambda: fetch_vercel_failed_deployment("token", "bad/id", "team_123"),
        lambda: fetch_vercel_failed_deployment("token", "prj_123", "team_123", limit=0),
        lambda: fetch_render_latest_deployment("token", "srv_123", "bad/owner"),
        lambda: fetch_render_latest_deployment("token", "srv_123", "owner_123", limit=21),
    ],
)
def test_provider_clients_validate_identifiers_and_limits(provider_call):
    with pytest.raises(ValueError):
        provider_call()


def test_http_errors_never_include_credentials():
    redirect = HTTPError(
        "https://api.vercel.com/v7/deployments",
        302,
        "Found",
        {"Location": "https://attacker.example.test/collect"},
        BytesIO(),
    )

    class FakeOpener:
        def open(self, request, timeout):
            raise redirect

    with patch(
        "dev_workflow_agent.providers.urllib.request.build_opener",
        return_value=FakeOpener(),
    ):
        with pytest.raises(ProviderAPIError, match="redirect refused") as error:
            _get_json("https://api.vercel.com", "/v7/deployments", {}, "do-not-print-me")

    assert "do-not-print-me" not in str(error.value)



def test_verifies_vercel_deployment_commit_and_ready_state():
    from dev_workflow_agent.providers import verify_vercel_deployment

    with patch(
        "dev_workflow_agent.providers._get_json",
        return_value={
            "id": "dpl_123",
            "readyState": "READY",
            "meta": {"githubCommitSha": "a" * 40},
        },
    ) as get_json:
        evidence = verify_vercel_deployment("token", "dpl_123", "team_123", "a" * 40)

    assert evidence["verified"] is True
    assert evidence["verified_by"] == "vercel_api"
    assert evidence["commit_sha"] == "a" * 40
    assert get_json.call_args.args[1] == "/v13/deployments/dpl_123"


@pytest.mark.parametrize(
    "payload,expected",
    [
        ({"id": "dpl_123", "readyState": "READY", "meta": {"githubCommitSha": "b" * 40}}, "commit does not match"),
        ({"id": "dpl_123", "readyState": "BUILDING", "meta": {"githubCommitSha": "a" * 40}}, "not READY"),
    ],
)
def test_rejects_unverified_vercel_deployment(payload, expected):
    from dev_workflow_agent.providers import verify_vercel_deployment

    with patch("dev_workflow_agent.providers._get_json", return_value=payload):
        with pytest.raises(ProviderAPIError, match=expected):
            verify_vercel_deployment("token", "dpl_123", "team_123", "a" * 40)


def test_verifies_render_deployment_commit_and_live_state():
    from dev_workflow_agent.providers import verify_render_deployment

    with patch(
        "dev_workflow_agent.providers._get_json",
        return_value={
            "deploy": {
                "id": "dep_123",
                "status": "live",
                "commit": {"id": "a" * 40},
            }
        },
    ) as get_json:
        evidence = verify_render_deployment("token", "srv_123", "dep_123", "a" * 40)

    assert evidence["verified"] is True
    assert evidence["verified_by"] == "render_api"
    assert evidence["commit_sha"] == "a" * 40
    assert get_json.call_args.args[1] == "/v1/services/srv_123/deploys/dep_123"


@pytest.mark.parametrize(
    "payload,expected",
    [
        ({"id": "dep_123", "status": "live", "commit": {"id": "b" * 40}}, "commit does not match"),
        ({"id": "dep_123", "status": "build_failed", "commit": {"id": "a" * 40}}, "not live"),
    ],
)
def test_rejects_unverified_render_deployment(payload, expected):
    from dev_workflow_agent.providers import verify_render_deployment

    with patch("dev_workflow_agent.providers._get_json", return_value=payload):
        with pytest.raises(ProviderAPIError, match=expected):
            verify_render_deployment("token", "srv_123", "dep_123", "a" * 40)


def test_rejects_short_recovery_commit_for_provider_verification():
    from dev_workflow_agent.providers import verify_vercel_deployment

    with pytest.raises(ValueError, match="full 40- to 64-character"):
        verify_vercel_deployment("token", "dpl_123", "team_123", "abcdef123456")
