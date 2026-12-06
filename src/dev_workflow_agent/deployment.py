"""Deployment log diagnostics for common Vercel and Render failure signatures."""

from __future__ import annotations

import re

from dev_workflow_agent.analyzer import Finding, redact_secrets

_DEPLOYMENT_RULES: list[tuple[str, str, str, str, re.Pattern[str]]] = [
    (
        "typescript-property-not-found",
        "TypeScript references a property missing from the declared type",
        "high",
        "Compare the value's declared TypeScript type with the property access. Check whether the value is already an array or whether an API response wrapper is being assumed incorrectly.",
        re.compile(r"Property ['\"][^'\"]+['\"] does not exist on type .+", re.I),
    ),
    (
        "typescript-unknown-identifier",
        "TypeScript cannot resolve an identifier",
        "high",
        "Check spelling, imports, lexical scope, and whether a callback or map index variable is declared in the current expression.",
        re.compile(r"Cannot find name ['\"]?[A-Za-z_$][\w$]*['\"]?", re.I),
    ),
    (
        "typescript-arithmetic-type",
        "TypeScript found a non-numeric value in an arithmetic expression",
        "high",
        "Inspect both operands and their inferred types. Convert or validate values explicitly rather than relying on implicit coercion.",
        re.compile(r"The left-hand side of an arithmetic operation must be of type", re.I),
    ),
    (
        "typescript-always-truthy",
        "TypeScript detected an expression that is always truthy",
        "medium",
        "Review the condition for a misplaced operator or missing comparison. Check whether an expression was intended to compare values instead of returning a truthy object or string.",
        re.compile(r"This kind of expression is always truthy", re.I),
    ),
    (
        "nextjs-typecheck-failed",
        "Next.js deployment failed during TypeScript validation",
        "high",
        "Find the preceding TypeScript diagnostic with its file and line number. Fix the source type error; the final build-exit message is only a summary.",
        re.compile(r"Failed to type check\.|Type error:", re.I),
    ),
    (
        "vercel-missing-output-directory",
        "Vercel output directory was not found",
        "high",
        "Check the framework preset, build output directory, and build command. Confirm that the configured directory is created by the build.",
        re.compile(r"No Output Directory named .+ found|Output directory ['\\"].+['\\"] does not exist", re.I),
    ),
    (
        "vercel-function-invocation",
        "Vercel function invocation failed",
        "high",
        "Inspect the function runtime logs and the original exception. Check environment variables, runtime compatibility, and downstream dependencies.",
        re.compile(r"FUNCTION_INVOCATION_FAILED|Function invocation failed", re.I),
    ),
    (
        "vercel-function-size",
        "Vercel function exceeded a size limit",
        "high",
        "Inspect the function bundle and included dependencies. Move large assets out of the function bundle or split the workload where appropriate.",
        re.compile(r"Function size limit exceeded|exceeds the maximum allowed size.*function", re.I),
    ),
    (
        "vercel-build-command",
        "Vercel build command failed",
        "medium",
        "Review the configured build command and the first compiler or package-manager error above this summary line.",
        re.compile(r"Error: Command ['\\"].+['\\"] exited with [1-9]\\d*|Build failed with exit code [1-9]\\d*", re.I),
    ),
    (
        "vercel-edge-runtime",
        "Vercel Edge Runtime compatibility error",
        "high",
        "Check whether the dependency uses Node.js APIs unavailable in the Edge Runtime, or move the route to a Node.js runtime if supported.",
        re.compile(r"The Edge Runtime does not support Node\\.js ['\\"]?([^'\\\"\\s]+)?|Edge Function.*not supported", re.I),
    ),
    (
        "render-health-check",
        "Render service failed its health check",
        "high",
        "Verify the health-check path, startup time, application bind address, and required environment variables. Confirm the service listens on the expected port.",
        re.compile(r"Health check failed|health check.*timed out|did not respond to the health check", re.I),
    ),
    (
        "render-no-open-port",
        "Render could not detect an open service port",
        "high",
        "Bind the web server to 0.0.0.0 and the port provided by the PORT environment variable. Confirm the process starts as a web service.",
        re.compile(r"No open ports detected|Port scan timeout reached|did not bind to the expected port", re.I),
    ),
    (
        "render-process-exit",
        "Render service process exited unsuccessfully",
        "medium",
        "Inspect the first application exception before the exit summary. Check the start command, runtime version, and required environment variables.",
        re.compile(r"Exited with status [1-9]\\d*|Process exited with code [1-9]\\d*", re.I),
    ),
    (
        "render-dependency-install",
        "Render dependency installation failed",
        "high",
        "Check the package manifest and lockfile, runtime version, and package registry availability. Reproduce the install command locally.",
        re.compile(r"Failed to install dependencies|npm ci can only install packages when your package\\.json and package-lock\\.json are in sync|Could not find a version that satisfies the requirement", re.I),
    ),
    (
        "deployment-database-connection",
        "Application could not connect to its database during deployment",
        "high",
        "Check database availability, network allowlists, TLS settings, and whether the correct environment-specific connection variable is present. Never include the connection string in a report.",
        re.compile(r"ECONNREFUSED.*(?:5432|3306)|could not connect to server|connection to server .* failed|database connection.*refused", re.I),
    ),
    (
        "deployment-missing-environment",
        "A required environment variable appears to be missing",
        "medium",
        "Compare required variable names with the deployment environment configuration. Do not copy secret values into logs or reports.",
        re.compile(r"(?:Missing required environment variable|Environment variable .+ is not defined|process\\.env\\.[A-Z0-9_]+ is undefined)", re.I),
    ),
]

_PROVIDER_MARKERS = {
    "vercel": re.compile(r"vercel|vc build|@vercel/|next build", re.I),
    "render": re.compile(r"render(?:\\.com)?|rendering service|render deploy", re.I),
}


def detect_deployment_provider(log_text: str) -> str:
    """Infer a provider only when its logs contain a recognizable marker."""
    matches = [
        provider for provider, pattern in _PROVIDER_MARKERS.items() if pattern.search(log_text)
    ]
    return matches[0] if len(matches) == 1 else ("multiple" if len(matches) > 1 else "unknown")


def analyze_deployment_text(log_text: str, *, max_findings: int = 50) -> list[Finding]:
    """Analyze deployment logs and return bounded, redacted diagnostic hypotheses."""
    if max_findings < 1:
        raise ValueError("max_findings must be at least 1")

    findings: list[Finding] = []
    safe_lines = [redact_secrets(line.rstrip()) for line in log_text.splitlines()]
    for index, line in enumerate(safe_lines):
        for rule_id, title, severity, explanation, pattern in _DEPLOYMENT_RULES:
            if pattern.search(line):
                findings.append(
                    Finding(
                        rule_id=rule_id,
                        title=title,
                        category="deployment",
                        severity=severity,
                        confidence="medium",
                        explanation=explanation,
                        evidence=line[:500],
                        line_number=index + 1,
                    )
                )
                if len(findings) >= max_findings:
                    return findings
    return findings
