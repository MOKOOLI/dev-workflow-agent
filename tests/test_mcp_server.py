import asyncio
from unittest.mock import patch

from mcp import Client

from dev_workflow_agent.mcp_server import main, server


def test_mcp_server_exposes_ci_deployment_and_patch_tools():
    async def scenario():
        async with Client(server, raise_exceptions=True) as client:
            tools = await client.list_tools()
            names = {tool.name for tool in tools.tools}
            assert names == {
                "analyze_ci_log",
                "analyze_deployment_log",
                "validate_patch_proposal",
                "lookup_failure_memory",
                "record_failure_outcome",
                "recommend_developer_ai",
            }

    asyncio.run(scenario())


def test_mcp_ci_tool_returns_structured_redacted_findings():
    async def scenario():
        async with Client(server, raise_exceptions=True) as client:
            result = await client.call_tool(
                "analyze_ci_log",
                {
                    "log_text": (
                        "ModuleNotFoundError: No module named 'requests' "
                        "API_KEY=super-secret-value"
                    )
                },
            )
            payload = result.structured_content
            assert payload["finding_count"] == 1
            assert payload["findings"][0]["rule_id"] == "python-missing-module"
            assert "super-secret-value" not in str(payload)

    asyncio.run(scenario())


def test_mcp_deployment_tool_returns_triage_and_review_only_proposals():
    async def scenario():
        async with Client(server, raise_exceptions=True) as client:
            result = await client.call_tool(
                "analyze_deployment_log",
                {
                    "log_text": (
                        "Error: ENOENT: no such file or directory, "
                        "open '.next/server/app.js'"
                    )
                },
            )
            payload = result.structured_content
            assert "findings" in payload
            assert "triage" in payload
            assert "proposals" in payload
            assert all(item["auto_apply"] is False for item in payload["proposals"])

    asyncio.run(scenario())


def test_mcp_patch_tool_never_returns_file_contents_or_applies_patch():
    patch_text = """--- a/src/app.py
+++ b/src/app.py
@@ -1 +1 @@
-value = 1
+value = 2
"""

    async def scenario():
        async with Client(server, raise_exceptions=True) as client:
            result = await client.call_tool(
                "validate_patch_proposal",
                {
                    "patch_text": patch_text,
                    "source_files": {"src/app.py": "value = 1\n"},
                    "evidence_linked_paths": ["src/app.py"],
                },
            )
            payload = result.structured_content
            assert payload["valid"] is True
            assert payload["validated_paths"] == ["src/app.py"]
            assert payload["applied"] is False
            assert payload["written_to_disk"] is False
            assert payload["requires_human_approval"] is True
            assert "new_content" not in str(payload)

    asyncio.run(scenario())


def test_mcp_tool_rejects_oversized_logs():
    async def scenario():
        async with Client(server, raise_exceptions=True) as client:
            result = await client.call_tool(
                "analyze_ci_log",
                {"log_text": "x" * (1024 * 1024 + 1)},
            )
            assert result.is_error is True

    asyncio.run(scenario())



def test_mcp_entrypoint_starts_stdio_transport():
    with patch.object(server, "run") as run_server:
        main()
    run_server.assert_called_once_with(transport="stdio")



def test_mcp_failure_memory_records_and_finds_cross_provider_outcomes(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVWORKFLOW_MEMORY_DB", str(tmp_path / "memory.sqlite3"))

    async def scenario():
        async with Client(server, raise_exceptions=True) as client:
            recorded = await client.call_tool(
                "record_failure_outcome",
                {
                    "rule_id": "typescript-property-not-found",
                    "category": "deployment",
                    "provider": "github-actions",
                    "outcome": "verified_fixed",
                    "repository": "acme/web",
                    "remediation_summary": "Corrected the API response type.",
                    "fix_commit": "a" * 40,
                    "evidence_refs": ["https://github.com/acme/web/actions/runs/123"],
                },
            )
            assert recorded.structured_content["stored_raw_logs"] is False
            looked_up = await client.call_tool(
                "lookup_failure_memory",
                {
                    "rule_id": "typescript-property-not-found",
                    "category": "deployment",
                    "repository": "acme/web",
                },
            )
            payload = looked_up.structured_content
            assert payload["total_matches"] == 1
            assert payload["verified_fix_count"] == 1
            assert payload["provider_counts"] == {"github-actions": 1}
            assert payload["verified_fix_history"][0]["fix_commit"] == "a" * 40

            analyzed = await client.call_tool(
                "analyze_deployment_log",
                {
                    "log_text": (
                        "Property 'items' does not exist on type 'AlertItem[]'."
                    ),
                    "include_memory": True,
                },
            )
            analysis_payload = analyzed.structured_content
            assert "typescript-property-not-found" in analysis_payload["failure_memory"]
            assert (
                analysis_payload["failure_memory"]["typescript-property-not-found"][
                    "verified_fix_count"
                ]
                == 1
            )

    asyncio.run(scenario())

 
def test_mcp_discovery_tool_returns_explainable_recommendations_without_api_calls():
    async def scenario():
        async with Client(server, raise_exceptions=True) as client:
            result = await client.call_tool(
                "recommend_developer_ai",
                {
                    "query": "fix a build error",
                    "task": "debugging",
                    "language": "typescript",
                    "framework": "nextjs",
                    "limit": 4,
                },
            )
            payload = result.structured_content
            assert payload["count"] > 0
            assert payload["method"] == "local_metadata_matching"
            assert payload["uses_external_api"] is False
            assert payload["provider_subscription_included"] is False
            assert all(item["url"].startswith("https://") for item in payload["recommendations"])
            assert all(item["reasons"] for item in payload["recommendations"])

    asyncio.run(scenario())


def test_mcp_discovery_tool_rejects_excessive_query_and_limit():
    async def scenario():
        async with Client(server, raise_exceptions=True) as client:
            too_long = await client.call_tool(
                "recommend_developer_ai", {"query": "x" * 2001}
            )
            bad_limit = await client.call_tool(
                "recommend_developer_ai", {"task": "debugging", "limit": 11}
            )
            assert too_long.is_error is True
            assert bad_limit.is_error is True

    asyncio.run(scenario())
