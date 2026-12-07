# MCP server

Dev Workflow Agent includes an optional local Model Context Protocol (MCP) server so coding assistants can call the deterministic diagnostics directly.

## Install

From a local clone:

\`\`\`bash
python -m pip install -e ".[mcp]"
devworkflow-mcp
\`\`\`

The server uses the official MCP Python SDK 2.x and the standard input/output transport. It runs locally and makes no network requests. The base CLI and GitHub Action do not require the MCP extra.

## Available tools

### recommend_developer_ai

Input:
- `query`: optional natural-language task description, maximum 2,000 characters
- `task`: optional task category such as debugging, code-generation, testing, architecture, research, or UI generation
- `language`: optional programming language
- `framework`: optional framework or runtime
- `limit`: optional result count from 1 to 10

Returns ranked assistants, official provider URLs, transparent match reasons, and catalog metadata. Matching runs locally without a model or network API call. It does not include third-party subscriptions or imply endorsement.


### analyze_ci_log

Input:
- \`log_text\`: CI log text, maximum 1 MiB
- \`max_findings\`: optional integer from 1 to 50

Returns redacted findings with rule IDs, severity, confidence, line numbers, evidence, and limitations.

### analyze_deployment_log

Input:
- \`log_text\`: deployment log text, maximum 1 MiB
- \`max_findings\`: optional integer from 1 to 50

Returns deployment findings, evidence-ranked triage, and review-only remediation plans. It does not connect to Vercel or Render accounts; pass the relevant log text from the host.

### validate_patch_proposal

Input:
- \`patch_text\`: unified diff, bounded by the validator
- \`source_files\`: exact source text keyed by repository-relative path
- \`evidence_linked_paths\`: allowlist of paths already linked to diagnostic evidence

Returns validation status, verified paths, and errors. It never returns reconstructed file contents, writes files, executes commands, creates commits, opens pull requests, or deploys.

## Claude Desktop configuration

After installing the package into the Python environment used by the desktop app, add:

\`\`\`json
{
  "mcpServers": {
    "dev-workflow-agent": {
      "command": "devworkflow-mcp",
      "args": []
    }
  }
}
\`\`\`

If the executable is not on the desktop app's PATH, use the absolute path to the executable or configure the command through the Python environment manager you use.

## Security and privacy

- This server uses local stdio; it does not expose an HTTP listener.
- It does not need GitHub, Vercel, Render, or AI-provider credentials.
- Logs are limited to 1 MiB per tool call and are processed by the existing best-effort secret redaction layer.
- Treat log text and source text as untrusted input. Never paste secrets into an agent conversation.
- Patch validation is in-memory and fail-closed. A valid diff still requires human review.
- Findings are heuristic signals, not confirmed root causes.
