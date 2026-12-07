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
    category: str = "General AI assistant"
    best_for: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    interfaces: tuple[str, ...] = ()
    privacy: str = ""
    model_control: str = ""
    open_source: bool = False


@dataclass(frozen=True, slots=True)
class Recommendation:
    assistant: Assistant
    score: int
    reasons: tuple[str, ...]


DEFAULT_CATALOG: tuple[Assistant, ...] = (
    Assistant(
        id="chatgpt", name="ChatGPT", provider="OpenAI",
        description="General-purpose coding partner for explanation, debugging, design, and code review.", url="https://chatgpt.com/",
        tasks=frozenset(["debugging","architecture","code-generation","review","learning","testing"]), languages=frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["broad reasoning","debugging","architecture","explanations"]),
        access="web", pricing="freemium", notes="Choose the model and tools available in your own ChatGPT plan.",
        category="General AI assistant", best_for=tuple(["Explaining unfamiliar code","Debugging with supplied logs and snippets","Architecture discussions and test planning"]),
        limitations=tuple(["Quality and available tools depend on the selected model and plan","Does not automatically have repository access unless a supported integration or files are provided"]), interfaces=tuple(["Web","Desktop","Mobile","API (separate developer billing)"]),
        privacy="Review workspace data controls before sharing proprietary code.", model_control="OpenAI models; model availability depends on product and plan.",
        open_source=False,
    ),
    Assistant(
        id="claude", name="Claude", provider="Anthropic",
        description="Strong option for long-context code analysis, refactoring plans, and careful reviews.", url="https://claude.ai/",
        tasks=frozenset(["debugging","architecture","code-generation","review","refactoring","learning"]), languages=frozenset(["python","javascript","typescript","go","rust","java"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["long-context analysis","refactoring","code review"]),
        access="web", pricing="freemium", notes="",
        category="General AI assistant", best_for=tuple(["Long-context code and document analysis","Refactoring plans","Code review and technical explanations"]),
        limitations=tuple(["Repository access depends on the interface and enabled integrations","Model and usage limits vary by plan"]), interfaces=tuple(["Web","Desktop","Mobile","API (separate developer billing)"]),
        privacy="Review Anthropic's data-use and retention settings for your plan.", model_control="Anthropic models.",
        open_source=False,
    ),
    Assistant(
        id="github-copilot", name="GitHub Copilot", provider="GitHub",
        description="AI assistance integrated into supported IDEs and GitHub developer workflows.", url="https://github.com/features/copilot",
        tasks=frozenset(["code-generation","completion","testing","review","debugging"]), languages=frozenset(["python","javascript","typescript","go","rust","java","csharp","sql"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["IDE integration","inline completion","repository workflows"]),
        access="IDE / web", pricing="freemium", notes="Availability and features vary by plan and supported editor.",
        category="IDE assistant", best_for=tuple(["Inline code completion","IDE-based chat and code edits","GitHub-centric pull-request workflows"]),
        limitations=tuple(["Capabilities vary by editor, organization policy, and plan","Suggestions require developer review and tests"]), interfaces=tuple(["VS Code","Visual Studio","JetBrains IDEs","GitHub"]),
        privacy="Check organization policies and content-exclusion settings before enabling on private repositories.", model_control="GitHub-supported model options vary by plan.",
        open_source=False,
    ),
    Assistant(
        id="cursor", name="Cursor", provider="Cursor",
        description="AI-first code editor for multi-file changes and repository-aware coding sessions.", url="https://www.cursor.com/",
        tasks=frozenset(["code-generation","refactoring","debugging","testing","architecture"]), languages=frozenset(["python","javascript","typescript","go","rust","java"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["multi-file editing","codebase context","agentic coding"]),
        access="Desktop app", pricing="freemium", notes="",
        category="AI-first IDE", best_for=tuple(["Repository-aware editing","Multi-file changes","Agent-assisted implementation"]),
        limitations=tuple(["Requires adopting a separate editor","Generated changes must be reviewed and tested"]), interfaces=tuple(["Desktop IDE","Web/cloud features vary"]),
        privacy="Review privacy mode and indexing controls for sensitive repositories.", model_control="Multiple model options; availability and limits vary by plan.",
        open_source=False,
    ),
    Assistant(
        id="gemini", name="Gemini", provider="Google",
        description="General AI assistant for coding help, explanations, and multimodal technical questions.", url="https://gemini.google.com/",
        tasks=frozenset(["debugging","code-generation","architecture","learning","review"]), languages=frozenset(["python","javascript","typescript","java","go","sql"]),
        frameworks=frozenset(["react","nextjs","node","django"]), strengths=tuple(["general reasoning","learning","multimodal input"]),
        access="web", pricing="freemium", notes="",
        category="General AI assistant", best_for=tuple(["Code explanations","Multimodal technical questions","Learning and technical brainstorming"]),
        limitations=tuple(["General assistant rather than a dedicated repository IDE","Feature availability differs by account and region"]), interfaces=tuple(["Web","Mobile","API (separate developer billing)"]),
        privacy="Check Google account and Workspace data controls before sharing source code.", model_control="Google models; model options vary by product.",
        open_source=False,
    ),
    Assistant(
        id="perplexity", name="Perplexity", provider="Perplexity",
        description="Research-oriented assistant useful for finding current documentation and comparing technical options.", url="https://www.perplexity.ai/",
        tasks=frozenset(["research","documentation","architecture","learning"]), languages=frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["web research","source discovery","technical comparisons"]),
        access="web", pricing="freemium", notes="",
        category="Technical research", best_for=tuple(["Finding current documentation","Comparing libraries and services","Source-led technical research"]),
        limitations=tuple(["Not a replacement for running tests or inspecting a local repository","Verify primary sources and version compatibility"]), interfaces=tuple(["Web","Mobile"]),
        privacy="Avoid submitting secrets or private code; review enterprise data controls if applicable.", model_control="Provider-selected models and search systems.",
        open_source=False,
    ),
    Assistant(
        id="v0", name="v0", provider="Vercel",
        description="Prompt-driven UI and frontend generation for web application interfaces.", url="https://v0.app/",
        tasks=frozenset(["ui-generation","frontend","code-generation","prototyping"]), languages=frozenset(["javascript","typescript"]),
        frameworks=frozenset(["nextjs","react"]), strengths=tuple(["UI generation","frontend prototyping","React components"]),
        access="web", pricing="freemium", notes="",
        category="UI and app builder", best_for=tuple(["Generating React interfaces","Exploring UI layouts","Prototyping web application screens"]),
        limitations=tuple(["Generated output may need integration and accessibility work","Review dependencies, responsiveness, and production security"]), interfaces=tuple(["Web"]),
        privacy="Review project visibility and connected integration permissions.", model_control="Provider-selected models; product-specific controls.",
        open_source=False,
    ),
    Assistant(
        id="stackoverflow", name="Stack Overflow", provider="Stack Overflow",
        description="Developer Q&A knowledge base for finding established solutions and edge cases.", url="https://stackoverflow.com/",
        tasks=frozenset(["debugging","research","learning"]), languages=frozenset(["python","javascript","typescript","go","rust","java","sql","csharp"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["community answers","real-world edge cases","technical references"]),
        access="community", pricing="free", notes="",
        category="Developer knowledge community", best_for=tuple(["Finding established answers","Understanding edge cases","Checking community discussions"]),
        limitations=tuple(["Answers can be outdated or context-specific","Validate accepted answers against current official documentation"]), interfaces=tuple(["Web"]),
        privacy="Do not post credentials, private code, or sensitive logs publicly.", model_control="Community knowledge; no model control.",
        open_source=False,
    ),
    Assistant(
        id="claude-code", name="Claude Code", provider="Anthropic",
        description="Terminal-first coding agent that can inspect a repository, edit files, and run development commands under your supervision.", url="https://docs.anthropic.com/en/docs/claude-code/overview",
        tasks=frozenset(["debugging","code-generation","refactoring","testing","architecture","review"]), languages=frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["terminal workflow","repository context","multi-step tasks"]),
        access="CLI / IDE integrations", pricing="paid / plan-dependent", notes="Review permissions and confirm proposed file or command changes.",
        category="Terminal coding agent", best_for=tuple(["Multi-file repository tasks","Refactoring with test runs","Terminal-native development"]),
        limitations=tuple(["Requires comfort reviewing terminal actions and diffs","Model usage and plan limits apply"]), interfaces=tuple(["CLI","IDE integrations"]),
        privacy="Runs with local repository permissions; inspect allowed tools and approval settings.", model_control="Anthropic models.",
        open_source=False,
    ),
    Assistant(
        id="openai-codex", name="OpenAI Codex", provider="OpenAI",
        description="Coding agent for delegating software tasks, reviewing changes, and working across supported local or cloud environments.", url="https://openai.com/codex/",
        tasks=frozenset(["code-generation","debugging","testing","review","refactoring","architecture"]), languages=frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["delegated coding tasks","code review","agent workflows"]),
        access="Web / desktop / CLI options", pricing="plan-dependent", notes="Check the current product surface and account entitlements before use.",
        category="Coding agent", best_for=tuple(["Delegating implementation tasks","Reviewing proposed code changes","Working through multi-step engineering tasks"]),
        limitations=tuple(["Capabilities depend on product surface and account plan","Always inspect diffs, command execution, and test evidence"]), interfaces=tuple(["Web","Desktop","CLI"]),
        privacy="Use repository-scoped permissions and review data-sharing controls for cloud tasks.", model_control="OpenAI models; available models and usage depend on plan.",
        open_source=False,
    ),
    Assistant(
        id="cline", name="Cline", provider="Cline",
        description="Open-source IDE coding agent with explicit plan-and-act workflows and configurable model providers.", url="https://cline.bot/",
        tasks=frozenset(["code-generation","debugging","testing","refactoring","architecture"]), languages=frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["plan and act","model choice","human approvals"]),
        access="IDE extension", pricing="open source; model costs may apply", notes="Provider API keys and model usage are separate from the extension.",
        category="IDE coding agent", best_for=tuple(["Approval-driven agentic coding","Choosing among supported model providers","Working inside an existing editor"]),
        limitations=tuple(["Model API usage can create separate costs","Review terminal and file-edit approvals carefully"]), interfaces=tuple(["VS Code-compatible editors"]),
        privacy="Can connect to different providers; data handling depends on the selected model provider.", model_control="Bring-your-own provider configuration.",
        open_source=True,
    ),
    Assistant(
        id="aider", name="Aider", provider="Aider",
        description="Open-source terminal pair programmer designed to edit code in local Git repositories and work with version control.", url="https://aider.chat/",
        tasks=frozenset(["code-generation","debugging","refactoring","testing","review"]), languages=frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["Git integration","terminal workflow","incremental edits"]),
        access="CLI", pricing="open source; model costs may apply", notes="Review the Git diff and commit behavior before accepting changes.",
        category="Terminal coding assistant", best_for=tuple(["Small-to-medium code changes","Git-aware pair programming","Iterative terminal workflows"]),
        limitations=tuple(["Model API costs are separate","Not a hosted end-to-end development platform"]), interfaces=tuple(["CLI"]),
        privacy="Code is processed by the model provider you configure; check its terms and retention.", model_control="Bring-your-own model/API key.",
        open_source=True,
    ),
    Assistant(
        id="openhands", name="OpenHands", provider="OpenHands",
        description="Open-source platform for running software development agents in configurable environments.", url="https://openhands.dev/",
        tasks=frozenset(["code-generation","debugging","testing","refactoring","architecture"]), languages=frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["agent environments","open-source platform","task automation"]),
        access="Web / self-hosted options", pricing="open source; infrastructure/model costs may apply", notes="Deployment and sandbox configuration determine operational and security boundaries.",
        category="Agent platform", best_for=tuple(["Experimenting with autonomous development agents","Self-hosted or configurable agent environments","Automating scoped engineering tasks"]),
        limitations=tuple(["Requires careful sandbox, credential, and network configuration","Infrastructure and model costs are separate"]), interfaces=tuple(["Web","Self-hosted"]),
        privacy="Self-hosting offers deployment control but requires secure isolation and secret management.", model_control="Configurable model providers.",
        open_source=True,
    ),
    Assistant(
        id="junie", name="Junie", provider="JetBrains",
        description="JetBrains coding agent designed for multi-step development workflows inside supported JetBrains IDEs.", url="https://www.jetbrains.com/junie/",
        tasks=frozenset(["code-generation","debugging","testing","refactoring","architecture"]), languages=frozenset(["python","javascript","typescript","java","go","kotlin","sql"]),
        frameworks=frozenset(["django","fastapi","react","node"]), strengths=tuple(["JetBrains IDE integration","project context","agent workflows"]),
        access="JetBrains IDEs", pricing="plan-dependent", notes="Check supported IDEs, plan entitlements, and current agent capabilities.",
        category="IDE coding agent", best_for=tuple(["Developers working in JetBrains IDEs","Project-aware edits and refactoring","IDE-native development workflows"]),
        limitations=tuple(["Best fit depends on JetBrains IDE usage","Features and usage limits depend on subscription"]), interfaces=tuple(["IntelliJ-based IDEs"]),
        privacy="Review JetBrains AI data handling and organization settings.", model_control="JetBrains-supported model options.",
        open_source=False,
    ),
    Assistant(
        id="kiro", name="Kiro", provider="AWS",
        description="Agentic development environment emphasizing specifications, steering files, and structured implementation workflows.", url="https://kiro.dev/",
        tasks=frozenset(["architecture","code-generation","testing","documentation","refactoring"]), languages=frozenset(["python","javascript","typescript","java","go"]),
        frameworks=frozenset(["react","nextjs","node","django"]), strengths=tuple(["spec-driven development","structured tasks","AWS ecosystem"]),
        access="Desktop IDE", pricing="plan-dependent", notes="Validate current availability, regions, and usage model on the official site.",
        category="Spec-driven IDE", best_for=tuple(["Turning requirements into implementation plans","Structured feature development","Developers using AWS-oriented workflows"]),
        limitations=tuple(["Adds a specification workflow that may be heavier for tiny changes","Availability and model access can change"]), interfaces=tuple(["Desktop IDE"]),
        privacy="Review AWS account permissions and data handling before connecting repositories.", model_control="Provider and plan-dependent model options.",
        open_source=False,
    ),
    Assistant(
        id="gemini-cli", name="Gemini CLI", provider="Google",
        description="Open-source terminal AI agent for coding and development tasks, with configurable tools and workflows.", url="https://github.com/google-gemini/gemini-cli",
        tasks=frozenset(["code-generation","debugging","testing","research","documentation"]), languages=frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["terminal agent","open-source CLI","tool extensibility"]),
        access="CLI", pricing="open source; model quotas or API costs may apply", notes="Authentication route and quotas depend on how it is configured.",
        category="Terminal coding agent", best_for=tuple(["Terminal-based coding assistance","Scriptable developer workflows","Exploring an open-source agent"]),
        limitations=tuple(["Quota and model availability depend on authentication method","Terminal tools should be permission-scoped"]), interfaces=tuple(["CLI"]),
        privacy="Data handling depends on Google account or API configuration.", model_control="Google Gemini models.",
        open_source=True,
    ),
    Assistant(
        id="replit-agent", name="Replit Agent", provider="Replit",
        description="Browser-based agent for building and iterating on applications within the Replit development environment.", url="https://replit.com/ai",
        tasks=frozenset(["prototyping","code-generation","debugging","frontend","testing"]), languages=frozenset(["python","javascript","typescript","sql"]),
        frameworks=frozenset(["react","nextjs","node"]), strengths=tuple(["browser workspace","app prototyping","integrated deployment"]),
        access="Web workspace", pricing="freemium / usage-based", notes="Review compute, deployment, and agent usage limits before production use.",
        category="App builder", best_for=tuple(["Rapid application prototypes","Browser-based development","Integrated build and deployment experiments"]),
        limitations=tuple(["Generated applications need security and production review","Usage and hosting costs may be separate"]), interfaces=tuple(["Web workspace"]),
        privacy="Review project visibility, connected secrets, and deployment permissions.", model_control="Platform-provided models.",
        open_source=False,
    ),
    Assistant(
        id="bolt", name="Bolt", provider="StackBlitz",
        description="Browser-based prompt-to-app builder for creating and iterating on web application prototypes.", url="https://bolt.new/",
        tasks=frozenset(["prototyping","ui-generation","frontend","code-generation"]), languages=frozenset(["javascript","typescript"]),
        frameworks=frozenset(["react","nextjs","node"]), strengths=tuple(["browser prototyping","frontend generation","rapid iteration"]),
        access="Web", pricing="freemium / usage-based", notes="Inspect generated dependencies, auth, and backend configuration before launch.",
        category="Web app builder", best_for=tuple(["Quickly exploring web app ideas","Generating frontend prototypes","Iterating on browser-based projects"]),
        limitations=tuple(["Generated code may need substantial hardening","Usage is credit/token-based and can change"]), interfaces=tuple(["Web"]),
        privacy="Review project sharing and connected service permissions.", model_control="Platform-provided models.",
        open_source=False,
    ),
    Assistant(
        id="lovable", name="Lovable", provider="Lovable",
        description="Prompt-driven full-stack app builder focused on turning product ideas into editable web applications.", url="https://lovable.dev/",
        tasks=frozenset(["prototyping","ui-generation","frontend","code-generation"]), languages=frozenset(["javascript","typescript","sql"]),
        frameworks=frozenset(["react","node"]), strengths=tuple(["full-stack prototyping","visual iteration","product scaffolding"]),
        access="Web", pricing="freemium / usage-based", notes="Verify generated access controls, database rules, and deployment settings.",
        category="Full-stack app builder", best_for=tuple(["Validating product concepts","Generating UI and application scaffolding","Rapid full-stack prototypes"]),
        limitations=tuple(["Generated backend and authorization require independent review","Usage and integration capabilities depend on plan"]), interfaces=tuple(["Web"]),
        privacy="Review workspace access, connected repository permissions, and backend policies.", model_control="Platform-provided models.",
        open_source=False,
    ),
    Assistant(
        id="devin", name="Devin", provider="Cognition",
        description="Cloud-based software engineering agent for delegated development tasks and reviewable work.", url="https://devin.ai/",
        tasks=frozenset(["code-generation","debugging","testing","refactoring","review"]), languages=frozenset(["python","javascript","typescript","go","java","sql"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["delegated tasks","cloud workspaces","engineering workflows"]),
        access="Cloud platform", pricing="plan-dependent", notes="Confirm current product tiers, autonomy boundaries, and task limits.",
        category="Cloud coding agent", best_for=tuple(["Delegating bounded engineering tasks","Parallelizing selected development work","Reviewing agent-produced changes"]),
        limitations=tuple(["Requires clear task boundaries and careful review","Cloud execution needs repository and credential governance"]), interfaces=tuple(["Web / cloud workspace"]),
        privacy="Assess repository access scopes, secret handling, and auditability before organization-wide use.", model_control="Provider-managed models.",
        open_source=False,
    ),
    Assistant(
        id="coderabbit", name="CodeRabbit", provider="CodeRabbit",
        description="AI code review assistant that analyzes pull requests and provides contextual review feedback.", url="https://coderabbit.ai/",
        tasks=frozenset(["review","debugging","testing","documentation"]), languages=frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["pull-request review","repository context","review summaries"]),
        access="GitHub / GitLab integrations", pricing="freemium / plan-dependent", notes="Treat automated findings as review suggestions, not proof of defects.",
        category="Code review", best_for=tuple(["Pull-request review assistance","Surfacing potential bugs and maintainability issues","Summarizing code changes"]),
        limitations=tuple(["Can produce false positives or miss defects","Requires repository integration permissions"]), interfaces=tuple(["GitHub","GitLab"]),
        privacy="Review installation scope, repository permissions, and data retention terms.", model_control="Provider-managed models.",
        open_source=False,
    ),
    Assistant(
        id="qodo", name="Qodo", provider="Qodo",
        description="AI quality platform focused on code generation, test generation, and code review workflows.", url="https://www.qodo.ai/",
        tasks=frozenset(["testing","review","code-generation","debugging"]), languages=frozenset(["python","javascript","typescript","java","go"]),
        frameworks=frozenset(["react","nextjs","fastapi","django","node"]), strengths=tuple(["test generation","code quality","review workflows"]),
        access="IDE / Git integrations", pricing="plan-dependent", notes="Check product-specific capabilities and supported integrations.",
        category="Code quality and testing", best_for=tuple(["Generating tests","Reviewing code quality risks","Supporting quality-focused engineering workflows"]),
        limitations=tuple(["Generated tests need assertion-quality review","Integration and model capabilities vary by product tier"]), interfaces=tuple(["IDE","Git integrations"]),
        privacy="Review repository permissions and data handling for connected code.", model_control="Provider-managed models.",
        open_source=False,
    ),
    Assistant(
        id="greptile", name="Greptile", provider="Greptile",
        description="Repository-aware code review and codebase understanding for engineering teams.", url="https://greptile.com/",
        tasks=frozenset(["review","debugging","architecture","research"]), languages=frozenset(["python","javascript","typescript","go","rust","java"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["codebase understanding","pull-request analysis","repository context"]),
        access="Cloud / Git integrations", pricing="plan-dependent", notes="Review repository indexing scope and access controls before connecting private code.",
        category="Codebase analysis and review", best_for=tuple(["Understanding unfamiliar repositories","Reviewing pull requests with broader code context","Investigating cross-file changes"]),
        limitations=tuple(["Quality depends on repository indexing and context","Requires trust in a third-party repository integration"]), interfaces=tuple(["Cloud","Git integrations"]),
        privacy="Inspect repository scope, indexing controls, and retention policies.", model_control="Provider-managed models.",
        open_source=False,
    ),
    Assistant(
        id="tabnine", name="Tabnine", provider="Tabnine",
        description="AI coding assistant emphasizing enterprise controls and configurable deployment and privacy options.", url="https://www.tabnine.com/",
        tasks=frozenset(["completion","code-generation","debugging","testing"]), languages=frozenset(["python","javascript","typescript","java","go","rust","sql"]),
        frameworks=frozenset(["react","nextjs","fastapi","django","node"]), strengths=tuple(["code completion","enterprise controls","deployment options"]),
        access="IDE / enterprise", pricing="plan-dependent", notes="Confirm current deployment, model, and governance options with the vendor.",
        category="IDE assistant", best_for=tuple(["Code completion in supported IDEs","Organizations evaluating governed AI coding tools","Teams with deployment and privacy requirements"]),
        limitations=tuple(["Exact deployment controls vary by contract and product tier","Evaluate output quality on your own codebase"]), interfaces=tuple(["IDE extensions","Enterprise deployment options"]),
        privacy="Review contractual data controls and deployment architecture for your environment.", model_control="Model options depend on product and deployment.",
        open_source=False,
    ),
    Assistant(
        id="zed", name="Zed", provider="Zed Industries",
        description="High-performance code editor with integrated AI features and support for configurable assistant workflows.", url="https://zed.dev/",
        tasks=frozenset(["code-generation","completion","debugging","review"]), languages=frozenset(["python","javascript","typescript","go","rust","java"]),
        frameworks=frozenset(["react","nextjs","node"]), strengths=tuple(["fast editor","collaboration","configurable AI"]),
        access="Desktop IDE", pricing="freemium / usage-dependent", notes="AI provider configuration and editor features evolve; check current documentation.",
        category="AI-enabled code editor", best_for=tuple(["Developers seeking a fast editor","Inline AI assistance and code exploration","Configurable model workflows"]),
        limitations=tuple(["Not a drop-in replacement for every IDE extension","Provider configuration can require setup"]), interfaces=tuple(["Desktop IDE"]),
        privacy="Data handling depends on selected AI provider and Zed account features.", model_control="Configurable provider options.",
        open_source=False,
    ),
    Assistant(
        id="phind", name="Phind", provider="Phind",
        description="Search-oriented technical assistant for developer questions, explanations, and source discovery.", url="https://www.phind.com/",
        tasks=frozenset(["research","debugging","learning","documentation"]), languages=frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["developer-focused search","technical explanations","source discovery"]),
        access="Web", pricing="freemium / plan-dependent", notes="Verify cited sources and documentation versions before applying answers.",
        category="Developer research", best_for=tuple(["Investigating technical questions","Finding documentation and examples","Learning unfamiliar frameworks"]),
        limitations=tuple(["Search results may not reflect the exact version in your project","Validate code against official docs and tests"]), interfaces=tuple(["Web"]),
        privacy="Avoid entering secrets or private source code into search prompts.", model_control="Provider-selected models.",
        open_source=False,
    ),
    Assistant(
        id="warp", name="Warp", provider="Warp",
        description="Terminal environment with AI-assisted command workflows and developer productivity features.", url="https://www.warp.dev/",
        tasks=frozenset(["debugging","code-generation","learning","documentation"]), languages=frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["AI terminal","command workflows","developer environment"]),
        access="Desktop terminal", pricing="freemium / plan-dependent", notes="Review generated shell commands before execution, especially destructive operations.",
        category="AI terminal", best_for=tuple(["Explaining and composing shell commands","Terminal-centric debugging","Reusable command workflows"]),
        limitations=tuple(["AI-generated commands can be unsafe if run without inspection","Feature and usage availability depends on plan"]), interfaces=tuple(["Desktop terminal"]),
        privacy="Review command history sync and account data settings.", model_control="Provider-managed and configurable model features.",
        open_source=False,
    ),
    Assistant(
        id="opencode", name="OpenCode", provider="OpenCode",
        description="Open-source terminal coding agent with support for multiple model providers and development workflows.", url="https://opencode.ai/",
        tasks=frozenset(["code-generation","debugging","testing","refactoring","review"]), languages=frozenset(["python","javascript","typescript","go","rust","java","sql"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["terminal agent","provider flexibility","open source"]),
        access="CLI / desktop options", pricing="open source; model costs may apply", notes="Check current supported providers and permission model.",
        category="Open-source coding agent", best_for=tuple(["Terminal-based coding tasks","Switching between supported model providers","Developers who prefer configurable tools"]),
        limitations=tuple(["Model costs are separate","Inspect filesystem and shell permissions before use"]), interfaces=tuple(["CLI","Desktop options"]),
        privacy="Data handling follows the model provider and configuration you select.", model_control="Multiple provider integrations.",
        open_source=True,
    ),
    Assistant(
        id="kilo-code", name="Kilo Code", provider="Kilo",
        description="Configurable AI coding agent for IDE workflows with multiple modes and model-provider choices.", url="https://kilocode.ai/",
        tasks=frozenset(["code-generation","debugging","testing","refactoring","architecture"]), languages=frozenset(["python","javascript","typescript","go","rust","java"]),
        frameworks=frozenset(["nextjs","react","fastapi","django","node"]), strengths=tuple(["multiple agent modes","provider choice","IDE workflow"]),
        access="IDE extension", pricing="freemium / model costs may apply", notes="Check provider pricing and agent permission settings independently.",
        category="IDE coding agent", best_for=tuple(["Configurable coding workflows","Choosing among supported models","Agent-assisted edits in an IDE"]),
        limitations=tuple(["Model API costs may be separate","Permission and mode configuration affects behavior"]), interfaces=tuple(["IDE extension"]),
        privacy="Data handling depends on the configured model provider and extension settings.", model_control="Multiple provider integrations.",
        open_source=False,
    ),
    Assistant(
        id="amazon-q", name="Amazon Q Developer", provider="AWS",
        description="AWS-focused developer assistant for code help, cloud development, and supported IDE workflows.", url="https://aws.amazon.com/q/developer/",
        tasks=frozenset(["code-generation","debugging","testing","learning","architecture"]), languages=frozenset(["python","javascript","typescript","java","go","sql"]),
        frameworks=frozenset(["node","react","django"]), strengths=tuple(["AWS development","cloud troubleshooting","IDE integration"]),
        access="IDE / AWS console", pricing="free and paid tiers may vary", notes="Check current product packaging and regional availability.",
        category="Cloud development assistant", best_for=tuple(["AWS application development","Cloud configuration and troubleshooting","Developers working in supported IDEs"]),
        limitations=tuple(["Best fit is strongest in AWS-centric environments","Feature availability and pricing may vary by region and account"]), interfaces=tuple(["IDE","AWS console"]),
        privacy="Review IAM permissions, organizational controls, and AWS data policies.", model_control="AWS-supported model options.",
        open_source=False,
    ),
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
    "terminal": "code-generation", "cli": "code-generation", "ide": "code-generation",
    "editor": "code-generation", "agent": "code-generation", "cloud": "code-generation",
    "pull": "review", "request": "review", "pr": "review", "security": "review",
    "website": "ui-generation", "app": "prototyping",
    "privacy": "research", "local": "code-generation", "opensource": "code-generation",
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
        task_tokens = _tokens(task_value.replace("-", " "))
        focus_tokens = _tokens(" ".join((
            assistant.category, " ".join(assistant.best_for), " ".join(assistant.strengths),
        )))
        focus_overlap = task_tokens & focus_tokens
        if focus_overlap:
            score += min(3, len(focus_overlap) * 2)
            reasons.append("strong task focus: " + ", ".join(sorted(focus_overlap)))

        metadata = _tokens(" ".join((
            assistant.name, assistant.provider, assistant.description,
            " ".join(assistant.tasks), " ".join(assistant.languages),
            " ".join(assistant.frameworks), " ".join(assistant.strengths),
            assistant.category, " ".join(assistant.best_for), " ".join(assistant.interfaces),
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
