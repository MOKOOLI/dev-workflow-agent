import json
from pathlib import Path

from dev_workflow_agent.discovery import DEFAULT_CATALOG, recommend_assistants


def test_debugging_typescript_nextjs_ranks_coding_assistants():
    results = recommend_assistants(
        "help me fix a build error",
        task="debugging",
        language="typescript",
        framework="nextjs",
        limit=10,
    )
    assert results
    assert results[0].score >= results[-1].score
    ids = {item.assistant.id for item in results}
    assert "chatgpt" in ids
    assert "cursor" in ids


def test_ui_generation_prefers_v0():
    results = recommend_assistants(task="ui-generation", framework="react")
    assert results[0].assistant.id == "v0"


def test_research_prefers_research_tools():
    results = recommend_assistants(task="research")
    assert results[0].assistant.id == "perplexity"


def test_catalog_is_link_first_and_has_unique_ids():
    ids = [item.id for item in DEFAULT_CATALOG]
    assert len(ids) == len(set(ids))
    assert len(ids) == 30
    assert all(item.url.startswith("https://") for item in DEFAULT_CATALOG)


def test_empty_query_returns_no_unjustified_recommendations():
    assert recommend_assistants() == []


def test_limit_is_validated():
    try:
        recommend_assistants(task="debugging", limit=0)
    except ValueError as exc:
        assert "limit" in str(exc)
    else:
        raise AssertionError("Expected invalid limit to fail")


def test_web_catalog_stays_in_sync_with_python_discovery_catalog():
    web_catalog = json.loads(
        (Path(__file__).parents[1] / "web" / "catalog.json").read_text(encoding="utf-8")
    )
    python_by_id = {item.id: item for item in DEFAULT_CATALOG}
    web_by_id = {item["id"]: item for item in web_catalog}
    assert web_by_id.keys() == python_by_id.keys()
    for assistant_id, assistant in python_by_id.items():
        web_item = web_by_id[assistant_id]
        assert web_item["url"] == assistant.url
        assert set(web_item["tasks"]) == assistant.tasks
        assert set(web_item["languages"]) == assistant.languages
        assert set(web_item["frameworks"]) == assistant.frameworks
        assert web_item["strengths"] == list(assistant.strengths)
        assert web_item["provider"] == assistant.provider
        assert web_item["description"] == assistant.description
        assert web_item["access"] == assistant.access
        assert web_item["pricing"] == assistant.pricing
        assert web_item["category"]
        assert web_item["best_for"]
        assert web_item["limitations"]
        assert web_item["category"] == assistant.category
        assert web_item["best_for"] == list(assistant.best_for)
        assert web_item["limitations"] == list(assistant.limitations)
        assert web_item["interfaces"] == list(assistant.interfaces)
        assert web_item["privacy"] == assistant.privacy
        assert web_item["model_control"] == assistant.model_control
        assert web_item["open_source"] == assistant.open_source
        assert web_item["privacy"]


def test_playbook_library_has_unique_ids_and_actionable_prompts():
    playbooks = json.loads(
        (Path(__file__).parents[1] / "web" / "playbooks.json").read_text(encoding="utf-8")
    )
    ids = [item["id"] for item in playbooks]
    assert len(ids) == len(set(ids))
    assert len(playbooks) >= 5
    assert all(len(item["prompt"]) > 100 for item in playbooks)
    assert all(item["title"] and item["category"] and item["description"] for item in playbooks)


def test_plain_language_query_maps_common_developer_intents():
    debugging = recommend_assistants("fix a broken build error")
    assert debugging
    assert any("matches intent: debugging" in reason for item in debugging for reason in item.reasons)
    testing = recommend_assistants("write unit tests")
    assert testing
    assert any("matches intent: testing" in reason for item in testing for reason in item.reasons)
    assert recommend_assistants("unrelated pineapple question") == []


def test_catalog_has_complete_detail_metadata_and_official_https_urls():
    catalog = json.loads(
        (Path(__file__).parents[1] / "web" / "catalog.json").read_text(encoding="utf-8")
    )
    required = {"category", "best_for", "limitations", "interfaces", "privacy", "model_control", "open_source", "last_reviewed"}
    assert len(catalog) == 30
    for item in catalog:
        assert required <= item.keys()
        assert item["url"].startswith("https://")
        assert item["best_for"] and item["limitations"] and item["interfaces"]
        assert item["privacy"] and item["model_control"]
        assert item["last_reviewed"] == "2026-12-07"


def test_profile_metadata_improves_surface_and_workflow_discovery():
    terminal = recommend_assistants("terminal coding agent")
    assert terminal
    assert any(item.assistant.id in {"claude-code", "aider", "opencode"} for item in terminal)
    reviews = recommend_assistants("pull request review")
    assert reviews
    assert any(item.assistant.id in {"coderabbit", "greptile", "qodo"} for item in reviews)
    assert all(item.reasons for item in terminal + reviews)
