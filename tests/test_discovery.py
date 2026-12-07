from dev_workflow_agent.discovery import DEFAULT_CATALOG, recommend_assistants


def test_debugging_typescript_nextjs_ranks_coding_assistants():
    results = recommend_assistants(
        "help me fix a build error",
        task="debugging",
        language="typescript",
        framework="nextjs",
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
