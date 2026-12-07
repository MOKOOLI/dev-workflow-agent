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
    Assistant("claude-code", "Claude Code", "Anthropic", "Terminal-first coding agent that can inspect a repository, edit files, and run development commands under your supervision.", "https://docs.anthropic.com/en/docs/claude-code/overview",
        frozenset(["debugging","code-generation","refactoring","testing","architecture","review"]),
        frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frozenset(["nextjs","react","fastapi","django","node"]),
        ["terminal workflow","repository context","multi-step tasks"],
        access="CLI / IDE integrations", pricing="paid / plan-dependent", notes="Review permissions and confirm proposed file or command changes."),
    Assistant("openai-codex", "OpenAI Codex", "OpenAI", "Coding agent for delegating software tasks, reviewing changes, and working across supported local or cloud environments.", "https://openai.com/codex/",
        frozenset(["code-generation","debugging","testing","review","refactoring","architecture"]),
        frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frozenset(["nextjs","react","fastapi","django","node"]),
        ["delegated coding tasks","code review","agent workflows"],
        access="Web / desktop / CLI options", pricing="plan-dependent", notes="Check the current product surface and account entitlements before use."),
    Assistant("cline", "Cline", "Cline", "Open-source IDE coding agent with explicit plan-and-act workflows and configurable model providers.", "https://cline.bot/",
        frozenset(["code-generation","debugging","testing","refactoring","architecture"]),
        frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frozenset(["nextjs","react","fastapi","django","node"]),
        ["plan and act","model choice","human approvals"],
        access="IDE extension", pricing="open source; model costs may apply", notes="Provider API keys and model usage are separate from the extension."),
    Assistant("aider", "Aider", "Aider", "Open-source terminal pair programmer designed to edit code in local Git repositories and work with version control.", "https://aider.chat/",
        frozenset(["code-generation","debugging","refactoring","testing","review"]),
        frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frozenset(["nextjs","react","fastapi","django","node"]),
        ["Git integration","terminal workflow","incremental edits"],
        access="CLI", pricing="open source; model costs may apply", notes="Review the Git diff and commit behavior before accepting changes."),
    Assistant("openhands", "OpenHands", "OpenHands", "Open-source platform for running software development agents in configurable environments.", "https://openhands.dev/",
        frozenset(["code-generation","debugging","testing","refactoring","architecture"]),
        frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frozenset(["nextjs","react","fastapi","django","node"]),
        ["agent environments","open-source platform","task automation"],
        access="Web / self-hosted options", pricing="open source; infrastructure/model costs may apply", notes="Deployment and sandbox configuration determine operational and security boundaries."),
    Assistant("junie", "Junie", "JetBrains", "JetBrains coding agent designed for multi-step development workflows inside supported JetBrains IDEs.", "https://www.jetbrains.com/junie/",
        frozenset(["code-generation","debugging","testing","refactoring","architecture"]),
        frozenset(["python","javascript","typescript","java","go","kotlin","sql"]),
        frozenset(["django","fastapi","react","node"]),
        ["JetBrains IDE integration","project context","agent workflows"],
        access="JetBrains IDEs", pricing="plan-dependent", notes="Check supported IDEs, plan entitlements, and current agent capabilities."),
    Assistant("kiro", "Kiro", "AWS", "Agentic development environment emphasizing specifications, steering files, and structured implementation workflows.", "https://kiro.dev/",
        frozenset(["architecture","code-generation","testing","documentation","refactoring"]),
        frozenset(["python","javascript","typescript","java","go"]),
        frozenset(["react","nextjs","node","django"]),
        ["spec-driven development","structured tasks","AWS ecosystem"],
        access="Desktop IDE", pricing="plan-dependent", notes="Validate current availability, regions, and usage model on the official site."),
    Assistant("gemini-cli", "Gemini CLI", "Google", "Open-source terminal AI agent for coding and development tasks, with configurable tools and workflows.", "https://github.com/google-gemini/gemini-cli",
        frozenset(["code-generation","debugging","testing","research","documentation"]),
        frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frozenset(["nextjs","react","fastapi","django","node"]),
        ["terminal agent","open-source CLI","tool extensibility"],
        access="CLI", pricing="open source; model quotas or API costs may apply", notes="Authentication route and quotas depend on how it is configured."),
    Assistant("replit-agent", "Replit Agent", "Replit", "Browser-based agent for building and iterating on applications within the Replit development environment.", "https://replit.com/ai",
        frozenset(["prototyping","code-generation","debugging","frontend","testing"]),
        frozenset(["python","javascript","typescript","sql"]),
        frozenset(["react","nextjs","node"]),
        ["browser workspace","app prototyping","integrated deployment"],
        access="Web workspace", pricing="freemium / usage-based", notes="Review compute, deployment, and agent usage limits before production use."),
    Assistant("bolt", "Bolt", "StackBlitz", "Browser-based prompt-to-app builder for creating and iterating on web application prototypes.", "https://bolt.new/",
        frozenset(["prototyping","ui-generation","frontend","code-generation"]),
        frozenset(["javascript","typescript"]),
        frozenset(["react","nextjs","node"]),
        ["browser prototyping","frontend generation","rapid iteration"],
        access="Web", pricing="freemium / usage-based", notes="Inspect generated dependencies, auth, and backend configuration before launch."),
    Assistant("lovable", "Lovable", "Lovable", "Prompt-driven full-stack app builder focused on turning product ideas into editable web applications.", "https://lovable.dev/",
        frozenset(["prototyping","ui-generation","frontend","code-generation"]),
        frozenset(["javascript","typescript","sql"]),
        frozenset(["react","node"]),
        ["full-stack prototyping","visual iteration","product scaffolding"],
        access="Web", pricing="freemium / usage-based", notes="Verify generated access controls, database rules, and deployment settings."),
    Assistant("devin", "Devin", "Cognition", "Cloud-based software engineering agent for delegated development tasks and reviewable work.", "https://devin.ai/",
        frozenset(["code-generation","debugging","testing","refactoring","review"]),
        frozenset(["python","javascript","typescript","go","java","sql"]),
        frozenset(["nextjs","react","fastapi","django","node"]),
        ["delegated tasks","cloud workspaces","engineering workflows"],
        access="Cloud platform", pricing="plan-dependent", notes="Confirm current product tiers, autonomy boundaries, and task limits."),
    Assistant("coderabbit", "CodeRabbit", "CodeRabbit", "AI code review assistant that analyzes pull requests and provides contextual review feedback.", "https://coderabbit.ai/",
        frozenset(["review","debugging","testing","documentation"]),
        frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frozenset(["nextjs","react","fastapi","django","node"]),
        ["pull-request review","repository context","review summaries"],
        access="GitHub / GitLab integrations", pricing="freemium / plan-dependent", notes="Treat automated findings as review suggestions, not proof of defects."),
    Assistant("qodo", "Qodo", "Qodo", "AI quality platform focused on code generation, test generation, and code review workflows.", "https://www.qodo.ai/",
        frozenset(["testing","review","code-generation","debugging"]),
        frozenset(["python","javascript","typescript","java","go"]),
        frozenset(["react","nextjs","fastapi","django","node"]),
        ["test generation","code quality","review workflows"],
        access="IDE / Git integrations", pricing="plan-dependent", notes="Check product-specific capabilities and supported integrations."),
    Assistant("greptile", "Greptile", "Greptile", "Repository-aware code review and codebase understanding for engineering teams.", "https://greptile.com/",
        frozenset(["review","debugging","architecture","research"]),
        frozenset(["python","javascript","typescript","go","rust","java"]),
        frozenset(["nextjs","react","fastapi","django","node"]),
        ["codebase understanding","pull-request analysis","repository context"],
        access="Cloud / Git integrations", pricing="plan-dependent", notes="Review repository indexing scope and access controls before connecting private code."),
    Assistant("tabnine", "Tabnine", "Tabnine", "AI coding assistant emphasizing enterprise controls and configurable deployment and privacy options.", "https://www.tabnine.com/",
        frozenset(["completion","code-generation","debugging","testing"]),
        frozenset(["python","javascript","typescript","java","go","rust","sql"]),
        frozenset(["react","nextjs","fastapi","django","node"]),
        ["code completion","enterprise controls","deployment options"],
        access="IDE / enterprise", pricing="plan-dependent", notes="Confirm current deployment, model, and governance options with the vendor."),
    Assistant("zed", "Zed", "Zed Industries", "High-performance code editor with integrated AI features and support for configurable assistant workflows.", "https://zed.dev/",
        frozenset(["code-generation","completion","debugging","review"]),
        frozenset(["python","javascript","typescript","go","rust","java"]),
        frozenset(["react","nextjs","node"]),
        ["fast editor","collaboration","configurable AI"],
        access="Desktop IDE", pricing="freemium / usage-dependent", notes="AI provider configuration and editor features evolve; check current documentation."),
    Assistant("phind", "Phind", "Phind", "Search-oriented technical assistant for developer questions, explanations, and source discovery.", "https://www.phind.com/",
        frozenset(["research","debugging","learning","documentation"]),
        frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frozenset(["nextjs","react","fastapi","django","node"]),
        ["developer-focused search","technical explanations","source discovery"],
        access="Web", pricing="freemium / plan-dependent", notes="Verify cited sources and documentation versions before applying answers."),
    Assistant("warp", "Warp", "Warp", "Terminal environment with AI-assisted command workflows and developer productivity features.", "https://www.warp.dev/",
        frozenset(["debugging","code-generation","learning","documentation"]),
        frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frozenset(["nextjs","react","fastapi","django","node"]),
        ["AI terminal","command workflows","developer environment"],
        access="Desktop terminal", pricing="freemium / plan-dependent", notes="Review generated shell commands before execution, especially destructive operations."),
    Assistant("opencode", "OpenCode", "OpenCode", "Open-source terminal coding agent with support for multiple model providers and development workflows.", "https://opencode.ai/",
        frozenset(["code-generation","debugging","testing","refactoring","review"]),
        frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frozenset(["nextjs","react","fastapi","django","node"]),
        ["terminal agent","provider flexibility","open source"],
        access="CLI / desktop options", pricing="open source; model costs may apply", notes="Check current supported providers and permission model."),
    Assistant("kilo-code", "Kilo Code", "Kilo", "Configurable AI coding agent for IDE workflows with multiple modes and model-provider choices.", "https://kilocode.ai/",
        frozenset(["code-generation","debugging","testing","refactoring","architecture"]),
        frozenset(["python","javascript","typescript","go","rust","java"]),
        frozenset(["nextjs","react","fastapi","django","node"]),
        ["multiple agent modes","provider choice","IDE workflow"],
        access="IDE extension", pricing="freemium / model costs may apply", notes="Check provider pricing and agent permission settings independently."),
    Assistant("amazon-q", "Amazon Q Developer", "AWS", "AWS-focused developer assistant for code help, cloud development, and supported IDE workflows.", "https://aws.amazon.com/q/developer/",
        frozenset(["code-generation","debugging","testing","learning","architecture"]),
        frozenset(["python","javascript","typescript","java","go","sql"]),
        frozenset(["node","react","django"]),
        ["AWS development","cloud troubleshooting","IDE integration"],
        access="IDE / AWS console", pricing="free and paid tiers may vary", notes="Check current product packaging and regional availability."),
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
