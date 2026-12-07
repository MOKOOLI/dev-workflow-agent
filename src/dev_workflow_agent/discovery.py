"""Provider-agnostic discovery and ranking for developer AI assistants."""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Assistant:
    """A discoverable developer assistant or coding workspace."""
    id: str
    name: str
    provider: str
    description: str
    url: str
    tasks: frozenset[str]
    languages: frozenset[str]
    frameworks: frozenset[str]
    strengths: tuple[str, ...]
    access: str = "web"
    pricing: str = "freemium"
    notes: str = ""


@dataclass(frozen=True, slots=True)
class Recommendation:
    assistant: Assistant
    score: int
    reasons: tuple[str, ...]


DEFAULT_CATALOG: tuple[Assistant, ...] = (
    Assistant("chatgpt", "ChatGPT", "OpenAI",
        "General-purpose coding partner for explanation, debugging, design, and code review.",
        "https://chatgpt.com/",
        frozenset({"debugging", "architecture", "code-generation", "review", "learning", "testing"}),
        frozenset({"python", "javascript", "typescript", "go", "rust", "java", "sql"}),
        frozenset({"nextjs", "react", "fastapi", "django", "node"}),
        ("broad reasoning", "debugging", "architecture", "explanations"),
        notes="Choose the model and tools available in your own ChatGPT plan."),
    Assistant("claude", "Claude", "Anthropic",
        "Strong option for long-context code analysis, refactoring plans, and careful reviews.",
        "https://claude.ai/",
        frozenset({"debugging", "architecture", "code-generation", "review", "refactoring", "learning"}),
        frozenset({"python", "javascript", "typescript", "go", "rust", "java"}),
        frozenset({"nextjs", "react", "fastapi", "django", "node"}),
        ("long-context analysis", "refactoring", "code review")),
    Assistant("github-copilot", "GitHub Copilot", "GitHub",
        "AI assistance integrated into supported IDEs and GitHub developer workflows.",
        "https://github.com/features/copilot",
        frozenset({"code-generation", "completion", "testing", "review", "debugging"}),
        frozenset({"python", "javascript", "typescript", "go", "rust", "java", "csharp", "sql"}),
        frozenset({"nextjs", "react", "fastapi", "django", "node"}),
        ("IDE integration", "inline completion", "repository workflows")),
    Assistant("cursor", "Cursor", "Cursor",
        "AI-first code editor for multi-file changes and repository-aware coding sessions.",
        "https://www.cursor.com/",
        frozenset({"code-generation", "refactoring", "debugging", "testing", "architecture"}),
        frozenset({"python", "javascript", "typescript", "go", "rust", "java"}),
        frozenset({"nextjs", "react", "fastapi", "django", "node"}),
        ("multi-file editing", "codebase context", "agentic coding")),
    Assistant("gemini", "Gemini", "Google",
        "General AI assistant for coding help, explanations, and multimodal technical questions.",
        "https://gemini.google.com/",
        frozenset({"debugging", "code-generation", "architecture", "learning", "review"}),
        frozenset({"python", "javascript", "typescript", "java", "go", "sql"}),
        frozenset({"react", "nextjs", "node", "django"}),
        ("general reasoning", "learning", "multimodal input")),
    Assistant("perplexity", "Perplexity", "Perplexity",
        "Research-oriented assistant useful for finding current documentation and comparing technical options.",
        "https://www.perplexity.ai/",
        frozenset({"research", "documentation", "architecture", "learning"}),
        frozenset({"python", "javascript", "typescript", "go", "rust", "java", "sql"}),
        frozenset({"nextjs", "react", "fastapi", "django", "node"}),
        ("web research", "source discovery", "technical comparisons")),
    Assistant("v0", "v0", "Vercel",
        "Prompt-driven UI and frontend generation for web application interfaces.",
        "https://v0.app/",
        frozenset({"ui-generation", "frontend", "code-generation", "prototyping"}),
        frozenset({"javascript", "typescript"}),
        frozenset({"nextjs", "react"}),
        ("UI generation", "frontend prototyping", "React components")),
    Assistant("stackoverflow", "Stack Overflow", "Stack Overflow",
        "Developer Q&A knowledge base for finding established solutions and edge cases.",
        "https://stackoverflow.com/",
        frozenset({"debugging", "research", "learning"}),
        frozenset({"python", "javascript", "typescript", "go", "rust", "java", "sql", "csharp"}),
        frozenset({"nextjs", "react", "fastapi", "django", "node"}),
        ("community answers", "real-world edge cases", "technical references"),
        access="community", pricing="free"),
)

_TASK_ALIASES = {
    "bug": "debugging", "error": "debugging", "fix": "debugging",
    "build": "code-generation", "generate": "code-generation", "implement": "code-generation",
    "design": "architecture", "system-design": "architecture",
    "tests": "testing", "unit-test": "testing", "refactor": "refactoring",
    "docs": "documentation", "ui": "ui-generation", "prototype": "prototyping",
    "learn": "learning", "search": "research",
}
_TOKEN_RE = re.compile(r"[a-z0-9+#.-]+")
_QUERY_INTENTS = {
    "debug": "debugging", "debugging": "debugging", "bug": "debugging",
    "bugs": "debugging", "fix": "debugging", "error": "debugging",
    "errors": "debugging", "failing": "debugging", "failure": "debugging",
    "crash": "debugging", "broken": "debugging", "troubleshoot": "debugging",
    "build": "code-generation", "implement": "code-generation",
    "implementation": "code-generation", "create": "code-generation",
    "generate": "code-generation", "write": "code-generation",
    "scaffold": "code-generation", "coding": "code-generation",
    "test": "testing", "tests": "testing", "testing": "testing",
    "pytest": "testing", "unit": "testing", "integration": "testing",
    "coverage": "testing", "review": "review", "audit": "review",
    "inspect": "review", "feedback": "review", "architecture": "architecture",
    "architect": "architecture", "refactor": "refactoring",
    "refactoring": "refactoring", "cleanup": "refactoring",
    "research": "research", "compare": "research", "comparison": "research",
    "find": "research", "search": "research", "latest": "research",
    "docs": "documentation", "document": "documentation",
    "documentation": "documentation", "readme": "documentation",
    "ui": "ui-generation", "frontend": "frontend", "interface": "ui-generation",
    "component": "ui-generation", "prototype": "prototyping",
    "learn": "learning", "explain": "learning", "explanation": "learning",
    "understand": "learning", "tutorial": "learning",
}


def _normalise(value: str) -> str:
    """Normalise case and common JS suffixes without changing task separators."""
    return value.strip().lower().replace(".js", "js")


def _tokens(value: str) -> set[str]:
    return {_normalise(token) for token in _TOKEN_RE.findall(value.lower())}


def recommend_assistants(
    query: str = "",
    *,
    task: str | None = None,
    language: str | None = None,
    framework: str | None = None,
    limit: int = 5,
    catalog: Iterable[Assistant] = DEFAULT_CATALOG,
) -> list[Recommendation]:
    """Rank assistants using transparent metadata matching; no external API calls."""
    if not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20.")

    task_value = _normalise(task or "")
    task_value = _TASK_ALIASES.get(task_value, task_value)
    language_value = _normalise(language or "")
    framework_value = _normalise(framework or "")
    query_tokens = _tokens(query)
    query_intents = {_QUERY_INTENTS[token] for token in query_tokens if token in _QUERY_INTENTS}
    results: list[Recommendation] = []

    for assistant in catalog:
        score = 0
        reasons: list[str] = []
        if task_value and task_value in assistant.tasks:
            score += 5
            reasons.append(f"matches {task_value}")
        if language_value and language_value in assistant.languages:
            score += 3
            reasons.append(f"supports {language_value}")
        if framework_value and framework_value in assistant.frameworks:
            score += 3
            reasons.append(f"relevant to {framework_value}")

        metadata = _tokens(" ".join((
            assistant.name, assistant.provider, assistant.description,
            " ".join(assistant.tasks), " ".join(assistant.languages),
            " ".join(assistant.frameworks), " ".join(assistant.strengths),
        )))
        matched_intents = sorted(query_intents & assistant.tasks)
        if matched_intents:
            score += min(8, len(matched_intents) * 4)
            reasons.extend(f"matches intent: {intent}" for intent in matched_intents)
        overlap = query_tokens & metadata
        if overlap:
            score += min(4, len(overlap))
            reasons.append("query match: " + ", ".join(sorted(overlap)[:4]))
        if score:
            results.append(Recommendation(assistant, score, tuple(reasons)))

    results.sort(key=lambda item: (-item.score, item.assistant.name.lower()))
    return results[:limit]
