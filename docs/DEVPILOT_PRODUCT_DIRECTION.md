# DevPilot — AI discovery and workflow hub for developers

## Product direction

DevPilot helps developers decide which AI assistant, coding tool, or workflow is a good fit for the task in front of them. It is not another model wrapper by default. Its first experience is a transparent discovery and recommendation layer that can send a developer to the official product or workflow.

The existing CI/deployment diagnostics engine remains a differentiated capability inside the wider product. It should not be removed or diluted.

## Core user journey

1. A developer describes a task, pastes a sanitized error, or selects a language/framework.
2. DevPilot ranks relevant assistants and workflows.
3. Each recommendation explains the match (task, language, framework, and known strengths).
4. The developer opens the official destination, or runs a compatible local workflow where an integration exists.
5. Optional feedback improves catalog quality; it must not silently train on private source code or logs.

## Release sequence

### Phase 1 — discovery foundation (implemented)

- Curated, provider-agnostic assistant catalog with official links.
- Deterministic, explainable metadata ranking; no model API call required.
- Explicit access and pricing labels; never imply that DevPilot includes another provider's subscription.
- Keep CI/deployment analyzer, local failure memory, and MCP tools intact.

### Phase 2 — web product (first static release implemented)

- Search-first interface with task, language, framework, and category filters.\n- Deterministic recommendations now use best-fit scenarios, tool categories, and interfaces in addition to tasks, languages, and frameworks.
- 30 curated tool profiles with strengths, best-fit scenarios, limitations, interfaces, privacy notes, model-control notes, official links, and review date.\n- Responsive profile dialogs and category filtering.\n- Community feedback and ongoing human verification remain future work.
- Reusable task playbooks (debugging, code review, tests, architecture, UI generation).
- User accounts and saved collections only after the anonymous discovery experience works.

### Phase 3 — workflow execution

- Bring-your-own-key or user-owned provider connections first.
- Clear confirmation before sending code, logs, or repository context to an external provider.
- Provider adapters with per-request cost and latency accounting.
- Preserve read-only defaults; code changes require explicit review and approval.

### Phase 4 — team and ecosystem

- Team collections, shared playbooks, policy controls, and audit history.
- GitHub App and IDE integrations after the core web experience demonstrates retention.
- MCP remains a distribution interface, not the product's only interface.

## Monetization principles

The directory and outbound official links have near-zero marginal inference cost and should remain useful on the free tier. Charge for DevPilot-owned value rather than for access to third-party products.

Potential paid features:
- Pro: saved workspaces, advanced task matching, private collections, workflow history, higher limits on DevPilot-hosted execution.
- Team: shared playbooks, team catalog curation, access controls, usage analytics, and audit history.

Do not launch a paid AI execution quota until authentication, metering, provider-cost tracking, and a real payment provider are implemented. Keep plan limits configurable; do not hardcode a promise such as a fixed number of free prompts before validating costs and user demand.

## Trust, safety, and privacy

- Clearly distinguish a recommendation from an endorsement or benchmark.
- Display provider pricing/access as "check provider" unless verified and dated.
- Link to official destinations; no fabricated GPT IDs or deep links.
- Never send pasted logs, code, or repository data to a provider without clear user action.
- Recommendations are metadata matches, not objective claims that one model is universally best.
- Record catalog source and review date as the catalog grows.

## First implementation boundary

The Python discovery module and static web catalog now share 30 entries and the full editorial profile schema. Ranking is offline, deterministic, and explainable; it makes no network requests and does not invoke an LLM. Automated parity tests prevent the MCP and web catalog from silently drifting apart.
