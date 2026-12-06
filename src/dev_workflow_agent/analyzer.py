"""Rule-based CI log analysis with evidence excerpts."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

_SECRET_PATTERNS = [
    re.compile(r"(?i)(authorization\s*:\s*bearer\s+)[^\s]+"),
    re.compile(r"(?i)((?:api[_-]?key|token|password|secret)\s*[=:]\s*)['\"]?[^\s'\"]+"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
]


@dataclass(frozen=True)
class Finding:
    """A diagnostic hypothesis tied to a specific log line."""

    rule_id: str
    title: str
    category: str
    severity: str
    confidence: str
    explanation: str
    evidence: str
    line_number: int

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


_RULES: list[tuple[str, str, str, str, str, re.Pattern[str]]] = [
    (
        "python-missing-module",
        "Python dependency or module is missing",
        "dependency",
        "high",
        "high",
        re.compile(r"No module named ['\"]?([\w.]+)|ModuleNotFoundError", re.I),
    ),
    (
        "python-package-resolution",
        "Python package could not be resolved",
        "dependency",
        "high",
        "medium",
        re.compile(r"Could not find a version that satisfies the requirement|No matching distribution found", re.I),
    ),
    (
        "python-import-error",
        "Python import failed",
        "dependency",
        "medium",
        "high",
        re.compile(r"ImportError:|cannot import name", re.I),
    ),
    (
        "python-syntax-error",
        "Python syntax error",
        "code",
        "high",
        "high",
        re.compile(r"SyntaxError:"),
    ),
    (
        "python-test-failure",
        "Python test failed",
        "test",
        "medium",
        "high",
        re.compile(r"\bFAILED\s+[^\s]+::|\b[0-9]+ failed\b"),
    ),
    (
        "python-no-tests",
        "Pytest did not collect any tests",
        "test",
        "medium",
        "high",
        re.compile(r"\bcollected 0 items\b|\bno tests ran\b", re.I),
    ),
    (
        "node-missing-package",
        "Node.js package or module is missing",
        "dependency",
        "high",
        "high",
        re.compile(r"Cannot find module|ERR_MODULE_NOT_FOUND|Module not found", re.I),
    ),
    (
        "npm-install-failure",
        "npm dependency installation failed",
        "dependency",
        "high",
        "medium",
        re.compile(r"npm ERR!"),
    ),
    (
        "npm-lockfile-mismatch",
        "npm lockfile does not match package.json",
        "dependency",
        "high",
        "high",
        re.compile(
            r"npm ci can only install packages when your package\.json and package-lock\.json are in sync|Missing: .+ from lock file",
            re.I,
        ),
    ),
    (
        "node-heap-out-of-memory",
        "Node.js ran out of JavaScript heap memory",
        "resource",
        "high",
        "high",
        re.compile(r"JavaScript heap out of memory|Reached heap limit|Ineffective mark-compacts near heap limit", re.I),
    ),
    (
        "typescript-error",
        "TypeScript compilation error",
        "code",
        "high",
        "high",
        re.compile(r"error TS\d{3,5}:"),
    ),
    (
        "command-not-found",
        "A required command is unavailable",
        "environment",
        "medium",
        "high",
        re.compile(r"(?:command not found|is not recognized as an internal or external command)", re.I),
    ),
    (
        "permission-denied",
        "Permission denied",
        "environment",
        "high",
        "high",
        re.compile(r"Permission denied(?! \(publickey\))|EACCES:", re.I),
    ),
    (
        "git-authentication",
        "Git could not authenticate to the remote",
        "authentication",
        "high",
        "high",
        re.compile(r"Host key verification failed|Permission denied \(publickey\)|fatal: Authentication failed", re.I),
    ),
    (
        "docker-image-pull",
        "Docker could not pull the requested image",
        "dependency",
        "high",
        "medium",
        re.compile(r"pull access denied for|manifest unknown|no matching manifest for .+ in the manifest list", re.I),
    ),
    (
        "disk-space",
        "The runner ran out of disk space",
        "resource",
        "high",
        "high",
        re.compile(r"No space left on device|ENOSPC: no space left", re.I),
    ),
    (
        "timeout",
        "A command or job timed out",
        "environment",
        "medium",
        "medium",
        re.compile(r"\b(timeout|timed out|ETIMEDOUT)\b", re.I),
    ),
    (
        "network-resolution",
        "Network or DNS request failed",
        "network",
        "medium",
        "medium",
        re.compile(r"\bENOTFOUND\b|\bECONNREFUSED\b|\bECONNRESET\b|\bEAI_AGAIN\b|Temporary failure in name resolution", re.I),
    ),
]


def redact_secrets(text: str) -> str:
    """Best-effort redaction for common credential formats."""
    redacted = text
    for pattern in _SECRET_PATTERNS:
        redacted = pattern.sub(
            lambda match: (match.group(1) + "[REDACTED]") if match.lastindex else "[REDACTED]",
            redacted,
        )
    return redacted


def analyze_text(log_text: str, *, max_findings: int = 50) -> list[Finding]:
    """Analyze a log and return unique rule/line findings with redacted evidence."""
    if max_findings < 1:
        raise ValueError("max_findings must be at least 1")
    safe_lines = [redact_secrets(line.rstrip()) for line in log_text.splitlines()]
    findings: list[Finding] = []
    for index, line in enumerate(safe_lines):
        for rule_id, title, category, severity, confidence, pattern in _RULES:
            if pattern.search(line):
                findings.append(
                    Finding(
                        rule_id,
                        title,
                        category,
                        severity,
                        confidence,
                        _explanation(rule_id),
                        line[:500],
                        index + 1,
                    )
                )
                if len(findings) >= max_findings:
                    return findings
    return findings


def analyze_file(path: str | Path, *, max_findings: int = 50) -> list[Finding]:
    """Read a UTF-8 log file and analyze it."""
    log_path = Path(path)
    if not log_path.is_file():
        raise FileNotFoundError(f"Log file not found: {log_path}")
    return analyze_text(log_path.read_text(encoding="utf-8", errors="replace"), max_findings=max_findings)


def _explanation(rule_id: str) -> str:
    explanations = {
        "python-missing-module": "Check the dependency declaration and the environment used by the failing job.",
        "python-package-resolution": "Check the package name, Python version, platform compatibility, and configured package index.",
        "python-import-error": "Check package versions, import paths, and whether the expected symbol exists.",
        "python-syntax-error": "Inspect the referenced file and line for invalid Python syntax.",
        "python-test-failure": "Open the failing test and inspect its assertion and traceback.",
        "python-no-tests": "Check pytest test paths, filename patterns, and the working directory used by CI.",
        "node-missing-package": "Check package.json, lockfile consistency, and the install step.",
        "npm-install-failure": "Inspect npm error details, registry access, and Node/npm versions.",
        "npm-lockfile-mismatch": "Regenerate and commit the lockfile using the same package manager and compatible version as CI.",
        "node-heap-out-of-memory": "Review bundle size and build memory use; increase the Node heap only after checking for unusually large inputs.",
        "typescript-error": "Inspect the file and line reported by the TypeScript compiler.",
        "command-not-found": "Check whether the tool is installed and available on PATH in this runner.",
        "permission-denied": "Check file permissions and the identity running the command.",
        "git-authentication": "Check the remote URL, deploy key or token scope, and known_hosts configuration without exposing credentials.",
        "docker-image-pull": "Verify the image name, tag, registry credentials, and runner architecture.",
        "disk-space": "Inspect runner disk usage and remove unnecessary build caches or artifacts.",
        "timeout": "Inspect job time limits, network waits, and commands that may be hanging.",
        "network-resolution": "Check DNS, service availability, and network restrictions for the runner.",
    }
    return explanations.get(rule_id, "Review the evidence and surrounding log context.")
