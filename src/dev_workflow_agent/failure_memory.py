"""Local, privacy-preserving memory of cross-provider failure outcomes."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from dev_workflow_agent.analyzer import redact_secrets

_ALLOWED_PROVIDERS = {"github-actions", "vercel", "render", "generic"}
_ALLOWED_OUTCOMES = {"verified_fixed", "regressed", "unresolved", "unknown"}
_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9._-]{0,79}$")
_COMMIT = re.compile(r"^[0-9a-fA-F]{7,40}$")
_MAX_SUMMARY = 500
_MAX_CONTEXT = 256
_MAX_REFS = 10


def _clean_identifier(value: str, field: str, limit: int = 80) -> str:
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{field} must be a string of at most {limit} characters.")
    cleaned = value.strip().lower()
    if not _IDENTIFIER.fullmatch(cleaned):
        raise ValueError(f"{field} contains unsupported characters.")
    return cleaned


def _normalize_evidence_refs(refs: list[str] | None) -> list[str]:
    """Accept HTTPS evidence URLs while discarding query strings and fragments."""
    values = refs or []
    if not isinstance(values, list) or len(values) > _MAX_REFS:
        raise ValueError(f"evidence_refs must be a list with at most {_MAX_REFS} URLs.")
    normalized: list[str] = []
    for ref in values:
        if not isinstance(ref, str) or len(ref) > 500:
            raise ValueError("Each evidence reference must be an HTTPS URL of at most 500 characters.")
        parsed = urlsplit(ref)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Each evidence reference must be a credential-free HTTPS URL.")
        safe_url = urlunsplit(("https", parsed.netloc, parsed.path, "", ""))
        normalized.append(redact_secrets(safe_url))
    return normalized


def _failure_fingerprint(rule_id: str, category: str, context_fingerprint: str) -> str:
    """Create a stable signature without retaining raw logs or context values."""
    context_digest = hashlib.sha256(context_fingerprint.encode("utf-8")).hexdigest()
    canonical = json.dumps(
        {
            "schema": "devworkflow-failure-signature-v1",
            "rule_id": rule_id,
            "category": category,
            "context_sha256": context_digest,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class FailureMemory:
    """SQLite outcome ledger; stores signatures and user-confirmed outcomes, not logs."""

    def __init__(self, database_path: str | Path | None = None) -> None:
        configured = database_path or os.getenv("DEVWORKFLOW_MEMORY_DB")
        self.path = (
            Path(configured).expanduser()
            if configured
            else Path.home() / ".devworkflow" / "failure-memory.sqlite3"
        )
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            self.path.parent.chmod(0o700)
        except OSError:
            pass
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS failure_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fingerprint TEXT NOT NULL,
                    rule_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    repository TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    remediation_summary TEXT NOT NULL,
                    fix_commit TEXT NOT NULL,
                    evidence_refs TEXT NOT NULL,
                    recorded_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_failure_fingerprint "
                "ON failure_events(fingerprint, id DESC)"
            )
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def record(
        self,
        *,
        rule_id: str,
        category: str,
        provider: str,
        outcome: str,
        repository: str = "",
        context_fingerprint: str = "",
        remediation_summary: str = "",
        fix_commit: str = "",
        evidence_refs: list[str] | None = None,
    ) -> dict[str, Any]:
        rule = _clean_identifier(rule_id, "rule_id")
        kind = _clean_identifier(category, "category", 40)
        provider_name = provider.strip().lower() if isinstance(provider, str) else ""
        if provider_name not in _ALLOWED_PROVIDERS:
            raise ValueError(f"provider must be one of: {', '.join(sorted(_ALLOWED_PROVIDERS))}.")
        if outcome not in _ALLOWED_OUTCOMES:
            raise ValueError(f"outcome must be one of: {', '.join(sorted(_ALLOWED_OUTCOMES))}.")
        if not isinstance(repository, str) or len(repository) > 200 or "\n" in repository:
            raise ValueError("repository must be a single-line string of at most 200 characters.")
        if not isinstance(context_fingerprint, str) or len(context_fingerprint) > _MAX_CONTEXT:
            raise ValueError(f"context_fingerprint must be at most {_MAX_CONTEXT} characters.")
        if not isinstance(remediation_summary, str) or len(remediation_summary) > _MAX_SUMMARY:
            raise ValueError(f"remediation_summary must be at most {_MAX_SUMMARY} characters.")
        if not isinstance(fix_commit, str) or (fix_commit and not _COMMIT.fullmatch(fix_commit)):
            raise ValueError("fix_commit must be an abbreviated or full hexadecimal Git SHA.")
        refs = _normalize_evidence_refs(evidence_refs)
        if outcome == "verified_fixed" and not refs:
            raise ValueError("verified_fixed requires at least one evidence reference.")
        safe_summary = redact_secrets(remediation_summary).replace("\r", " ").replace("\n", " ")[:_MAX_SUMMARY]
        fingerprint = _failure_fingerprint(rule, kind, context_fingerprint)
        recorded_at = datetime.now(UTC).isoformat()
        with closing(self._connect()) as connection, connection:
            cursor = connection.execute(
                """
                INSERT INTO failure_events (
                    fingerprint, rule_id, category, provider, repository, outcome,
                    remediation_summary, fix_commit, evidence_refs, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fingerprint, rule, kind, provider_name, repository.strip(),
                    outcome, safe_summary, fix_commit.lower(),
                    json.dumps(refs, separators=(",", ":")), recorded_at,
                ),
            )
            event_id = cursor.lastrowid
        return {
            "event_id": event_id,
            "fingerprint": fingerprint,
            "recorded_at": recorded_at,
            "stored_raw_logs": False,
        }

    def lookup(
        self,
        *,
        rule_id: str,
        category: str,
        context_fingerprint: str = "",
        repository: str = "",
        limit: int = 10,
    ) -> dict[str, Any]:
        rule = _clean_identifier(rule_id, "rule_id")
        kind = _clean_identifier(category, "category", 40)
        if not isinstance(context_fingerprint, str) or len(context_fingerprint) > _MAX_CONTEXT:
            raise ValueError(f"context_fingerprint must be at most {_MAX_CONTEXT} characters.")
        if not isinstance(repository, str) or len(repository) > 200:
            raise ValueError("repository must be a string of at most 200 characters.")
        if not isinstance(limit, int) or not 1 <= limit <= 50:
            raise ValueError("limit must be between 1 and 50.")
        fingerprint = _failure_fingerprint(rule, kind, context_fingerprint)
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT id, provider, repository, outcome, remediation_summary,
                       fix_commit, evidence_refs, recorded_at
                FROM failure_events
                WHERE fingerprint = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (fingerprint, limit),
            ).fetchall()
            counts = connection.execute(
                """
                SELECT outcome, COUNT(*) AS count
                FROM failure_events WHERE fingerprint = ?
                GROUP BY outcome
                """,
                (fingerprint,),
            ).fetchall()
            provider_counts = connection.execute(
                """
                SELECT provider, COUNT(*) AS count
                FROM failure_events WHERE fingerprint = ?
                GROUP BY provider
                """,
                (fingerprint,),
            ).fetchall()
            repository_counts = connection.execute(
                """
                SELECT repository, COUNT(*) AS count
                FROM failure_events WHERE fingerprint = ?
                GROUP BY repository
                """,
                (fingerprint,),
            ).fetchall()
        events = [
            {
                "event_id": row["id"],
                "provider": row["provider"],
                "repository": row["repository"],
                "outcome": row["outcome"],
                "remediation_summary": row["remediation_summary"],
                "fix_commit": row["fix_commit"],
                "evidence_refs": json.loads(row["evidence_refs"]),
                "recorded_at": row["recorded_at"],
            }
            for row in rows
        ]
        outcome_counts = {row["outcome"]: row["count"] for row in counts}
        verified = [
            event for event in events
            if event["outcome"] == "verified_fixed" and event["evidence_refs"]
        ]
        return {
            "fingerprint": fingerprint,
            "match_type": "exact_rule_category_context_signature",
            "total_matches": sum(outcome_counts.values()),
            "outcome_counts": outcome_counts,
            "verified_fix_count": outcome_counts.get("verified_fixed", 0),
            "verified_fix_history": verified[:5],
            "recent_events": events,
            "provider_counts": {row["provider"]: row["count"] for row in provider_counts},
            "same_repository_match_count": sum(
                row["count"] for row in repository_counts if repository and row["repository"] == repository
            ),
            "other_repository_match_count": sum(
                row["count"] for row in repository_counts if repository and row["repository"] != repository
            ) if repository else None,
            "limitations": [
                "A matching rule signature is a recurring diagnostic pattern, not proof of the same root cause.",
                "Historical outcomes are user-recorded and are not independently re-verified by this lookup.",
                "A prior verified fix is a lead for investigation, never an instruction to apply it automatically.",
            ],
        }
