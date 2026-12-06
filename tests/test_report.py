import json

from dev_workflow_agent.analyzer import analyze_text
from dev_workflow_agent.report import to_json, to_markdown


def test_json_report_has_schema_and_findings():
    payload = json.loads(to_json(analyze_text("SyntaxError: invalid syntax")))
    assert payload["schema_version"] == "1"
    assert payload["finding_count"] == 1
    assert payload["findings"][0]["rule_id"] == "python-syntax-error"


def test_markdown_report_contains_evidence_and_disclaimer():
    report = to_markdown(analyze_text("error TS2322: nope"))
    assert "error TS2322: nope" in report
    assert "diagnostic hypotheses" in report


def test_markdown_explains_when_no_patterns_match():
    assert "No known failure patterns" in to_markdown([])
