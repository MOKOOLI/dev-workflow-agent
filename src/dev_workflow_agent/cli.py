"""Command-line interface."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from dev_workflow_agent import __version__
from dev_workflow_agent.analyzer import analyze_file
from dev_workflow_agent.deployment import analyze_deployment_text, detect_deployment_provider
from dev_workflow_agent.github_context import (
    GitHubCommitContext,
    fetch_github_commit_context,
    verify_github_actions_run,
)
from dev_workflow_agent.patch_validation import validate_unified_diff
from dev_workflow_agent.proposals import build_patch_proposals, proposals_to_markdown
from dev_workflow_agent.providers import (
    ProviderAPIError,
    fetch_render_latest_deployment,
    fetch_vercel_failed_deployment,
    verify_render_deployment,
    verify_vercel_deployment,
)
from dev_workflow_agent.recovery_passport import create_passport, verify_passport
from dev_workflow_agent.passport_signing import (
    generate_keypair,
    sign_passport,
    verify_passport_signature,
)
from dev_workflow_agent.report import to_json, to_markdown
from dev_workflow_agent.source_context import (
    fetch_github_source_context,
    fetch_github_source_files,
    source_context_to_markdown,
)
from dev_workflow_agent.triage import build_triage, triage_to_markdown


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="devworkflow",
        description="Analyze CI and deployment logs and produce evidence-backed reports.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser("analyze", help="Analyze a local CI log file.")
    analyze.add_argument("log_file", type=Path)
    analyze.add_argument("--format", choices=("markdown", "json"), default="markdown")
    analyze.add_argument("--output", type=Path, help="Write the report to this path.")
    analyze.add_argument("--max-findings", type=int, default=50)

    deploy = subparsers.add_parser(
        "analyze-deploy", help="Analyze a Vercel, Render, or generic deployment log."
    )
    deploy.add_argument("log_file", type=Path)
    deploy.add_argument("--format", choices=("markdown", "json"), default="markdown")
    deploy.add_argument("--output", type=Path, help="Write the report to this path.")
    deploy.add_argument("--max-findings", type=int, default=50)

    vercel = subparsers.add_parser(
        "analyze-vercel", help="Fetch and analyze the latest failed Vercel deployment."
    )
    vercel.add_argument("--project-id", default=os.getenv("VERCEL_PROJECT_ID"))
    vercel.add_argument("--team-id", default=os.getenv("VERCEL_TEAM_ID"))
    vercel.add_argument("--limit", type=int, default=5)
    vercel.add_argument("--format", choices=("markdown", "json"), default="markdown")
    vercel.add_argument("--output", type=Path)
    vercel.add_argument("--max-findings", type=int, default=50)
    vercel.add_argument("--github-repo", default=os.getenv("DEVWORKFLOW_GITHUB_REPO"))
    vercel.add_argument("--github-run-limit", type=int, default=10)
    vercel.add_argument("--github-file-limit", type=int, default=50)
    vercel.add_argument("--include-source-context", action="store_true", help="Opt in to bounded, read-only previews of evidence-linked changed files.")
    vercel.add_argument("--patch-file", type=Path, help="Validate a proposed unified diff against exact source at the deployment commit.")

    render = subparsers.add_parser(
        "analyze-render", help="Fetch and analyze a Render service deployment."
    )
    render.add_argument("--service-id", default=os.getenv("RENDER_SERVICE_ID"))
    render.add_argument("--owner-id", default=os.getenv("RENDER_OWNER_ID"))
    render.add_argument("--limit", type=int, default=5)
    render.add_argument("--format", choices=("markdown", "json"), default="markdown")
    render.add_argument("--output", type=Path)
    render.add_argument("--max-findings", type=int, default=50)
    render.add_argument("--github-repo", default=os.getenv("DEVWORKFLOW_GITHUB_REPO"))
    render.add_argument("--github-run-limit", type=int, default=10)
    render.add_argument("--github-file-limit", type=int, default=50)
    render.add_argument("--include-source-context", action="store_true", help="Opt in to bounded, read-only previews of evidence-linked changed files.")
    render.add_argument("--patch-file", type=Path, help="Validate a proposed unified diff against exact source at the deployment commit.")

    passport = subparsers.add_parser("passport", help="Create or verify a portable recovery evidence passport.")
    passport_actions = passport.add_subparsers(dest="passport_action", required=True)
    passport_create = passport_actions.add_parser("create", help="Create a recovery passport from a JSON evidence input.")
    passport_create.add_argument("input", type=Path)
    passport_create.add_argument("--output", type=Path)
    passport_live = passport_actions.add_parser("create-live", help="Fetch GitHub and deployment evidence live, then build a Recovery Passport.")
    passport_live.add_argument("input", type=Path, help="JSON with failure, source, patch_validation and recovery objects.")
    passport_live.add_argument("--ci-run-id", required=True)
    passport_live.add_argument("--deployment-provider", choices=("vercel", "render"), required=True)
    passport_live.add_argument("--deployment-id", required=True)
    passport_live.add_argument("--team-id", help="Required for Vercel.")
    passport_live.add_argument("--service-id", help="Required for Render.")
    passport_live.add_argument("--output", type=Path)
    passport_verify = passport_actions.add_parser("verify", help="Verify a recovery passport offline.")
    passport_verify.add_argument("input", type=Path)
    passport_verify.add_argument("--output", type=Path)
    passport_verify.add_argument("--public-key", type=Path, help="Trusted Ed25519 public key for signature verification.")
    passport_keygen = passport_actions.add_parser("keygen", help="Generate an encrypted Ed25519 signing key pair.")
    passport_keygen.add_argument("--private-key-path", type=Path, required=True)
    passport_keygen.add_argument("--public-key-path", type=Path, required=True)
    passport_sign = passport_actions.add_parser("sign", help="Sign a Recovery Passport with an Ed25519 private key.")
    passport_sign.add_argument("input", type=Path)
    passport_sign.add_argument("--private-key-path", type=Path, required=True)
    passport_sign.add_argument("--key-id", required=True)
    passport_sign.add_argument("--output", type=Path, required=True)
    passport_ci = passport_actions.add_parser("verify-github-ci", help="Verify a GitHub Actions run through the live GitHub API.")
    passport_ci.add_argument("--repository", required=True, help="GitHub owner/repository.")
    passport_ci.add_argument("--run-id", required=True)
    passport_ci.add_argument("--commit-sha", required=True, help="Expected recovery commit SHA.")
    passport_ci.add_argument("--output", type=Path)
    passport_deploy = passport_actions.add_parser("verify-deployment", help="Verify a Vercel or Render deployment through its live API.")
    passport_deploy.add_argument("--provider", choices=("vercel", "render"), required=True)
    passport_deploy.add_argument("--deployment-id", required=True)
    passport_deploy.add_argument("--commit-sha", required=True, help="Expected recovery commit SHA.")
    passport_deploy.add_argument("--team-id", help="Required for Vercel.")
    passport_deploy.add_argument("--service-id", help="Required for Render.")
    passport_deploy.add_argument("--output", type=Path)
    return parser


def _read_log(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Log file not found: {path}")
    return path.read_text(encoding="utf-8", errors="replace")


def _safe_markdown(value: object, *, limit: int = 200) -> str:
    text = str(value).replace("\r", " ").replace("\n", " ")
    allowed = " /._:-@+"
    return "".join(char if char.isalnum() or char in allowed else " " for char in text)[:limit]


def _github_markdown(context: GitHubCommitContext) -> str:
    lines = [
        "",
        "## GitHub commit correlation",
        "",
        f"- Repository: {_safe_markdown(context.repository)}",
        f"- Commit: {_safe_markdown(context.commit_sha)}",
        "",
        "### CI workflow runs",
    ]
    if context.workflow_runs:
        for run in context.workflow_runs:
            name = _safe_markdown(run.get("name", "Workflow"))
            status = _safe_markdown(run.get("status", "unknown"))
            conclusion = _safe_markdown(run.get("conclusion") or "pending")
            url = run.get("html_url")
            if isinstance(url, str) and url.startswith("https://github.com/"):
                lines.append(f"- [{name}]({url}) — {status} / {conclusion}")
            else:
                lines.append(f"- **{name}** — {status} / {conclusion}")
    else:
        lines.append("- No Actions runs were returned for this commit.")

    lines.extend(["", "### Changed files"])
    if context.changed_files:
        for item in context.changed_files:
            filename = _safe_markdown(item.get("filename", "unknown"), limit=300)
            status = _safe_markdown(item.get("status", "modified"))
            additions = item.get("additions", 0)
            deletions = item.get("deletions", 0)
            lines.append(f"- {filename} — {status}, +{additions}/-{deletions}")
        if context.total_changed_files > len(context.changed_files):
            lines.append(
                f"- … and {context.total_changed_files - len(context.changed_files)} more files."
            )
    else:
        lines.append("- No changed files were returned for this commit.")
    return "\n".join(lines)


def _format_provider_report(
    bundle,
    output_format: str,
    max_findings: int,
    github_context: GitHubCommitContext | None = None,
    source_context: list[dict] | None = None,
    patch_validation: dict | None = None,
) -> str:
    findings = analyze_deployment_text(bundle.log_text, max_findings=max_findings)
    triage = build_triage(
        findings,
        github_context.changed_files if github_context else [],
        github_context.workflow_runs if github_context else [],
    )
    proposals = build_patch_proposals(findings, triage)
    source = f"{bundle.provider} deployment {bundle.deployment_id} ({bundle.status})"
    if bundle.commit_sha:
        source += f" · commit {bundle.commit_sha}"

    if output_format == "json":
        payload = json.loads(to_json(findings))
        payload["triage"] = triage
        payload["proposals"] = proposals
        if source_context is not None:
            payload["source_context"] = source_context
        if patch_validation is not None:
            payload["patch_validation"] = patch_validation
        payload["deployment"] = {
            "provider": bundle.provider,
            "deployment_id": bundle.deployment_id,
            "status": bundle.status,
            "source": bundle.source,
            "commit_sha": bundle.commit_sha,
            "commit_message": bundle.commit_message,
        }
        if github_context:
            payload["github"] = {
                "repository": github_context.repository,
                "commit_sha": github_context.commit_sha,
                "workflow_runs": github_context.workflow_runs,
                "changed_files": github_context.changed_files,
                "total_changed_files": github_context.total_changed_files,
            }
        return json.dumps(payload, indent=2, ensure_ascii=False)

    report = to_markdown(findings, source=source)
    report = report.replace("# CI failure analysis", "# Deployment failure analysis", 1)
    if github_context:
        report += _github_markdown(github_context)
    report += triage_to_markdown(triage)
    report += proposals_to_markdown(proposals)
    if source_context is not None:
        report += source_context_to_markdown(source_context)
    if patch_validation is not None:
        report += "\n\n## Proposed patch validation\n\n"
        report += f"- Valid: {'yes' if patch_validation['valid'] else 'no'}\n"
        report += f"- Validated files: {patch_validation['validated_file_count']}\n"
        report += "- Applied: no\n- Written to repository: no\n- Human approval required: yes\n"
        for error in patch_validation["errors"]:
            report += f"- Validation issue: {_safe_markdown(error, limit=300)}\n"
        for path in patch_validation["paths"]:
            report += f"- Verified path: {_safe_markdown(path, limit=300)}\n"
    return report


def _write_report(report: str, output: Path | None) -> None:
    if output:
        output.write_text(report + "\n", encoding="utf-8")
    else:
        print(report)


def _fetch_github_context(args, bundle) -> GitHubCommitContext | None:
    if not args.github_repo:
        return None
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        raise ValueError(
            "Set GITHUB_TOKEN for optional commit correlation; never pass tokens as CLI arguments."
        )
    if not bundle.commit_sha:
        raise ValueError("The selected deployment did not include a Git commit SHA to correlate.")
    return fetch_github_commit_context(
        token,
        args.github_repo,
        bundle.commit_sha,
        run_limit=args.github_run_limit,
        file_limit=args.github_file_limit,
    )


def main() -> int:
    args = build_parser().parse_args()
    try:
        if args.command == "passport":
            if args.passport_action == "keygen":
                passphrase = os.getenv("DEVWORKFLOW_SIGNING_PASSPHRASE")
                if not passphrase:
                    raise ValueError("Set DEVWORKFLOW_SIGNING_PASSPHRASE (at least 12 characters) before key generation.")
                result = generate_keypair(args.private_key_path, args.public_key_path, passphrase)
                _write_report(json.dumps(result, indent=2, ensure_ascii=False), None)
                return 0
            if args.passport_action == "sign":
                passphrase = os.getenv("DEVWORKFLOW_SIGNING_PASSPHRASE")
                if not passphrase:
                    raise ValueError("Set DEVWORKFLOW_SIGNING_PASSPHRASE before signing.")
                if not args.input.is_file():
                    raise FileNotFoundError(f"Passport file not found: {args.input}")
                passport = json.loads(args.input.read_text(encoding="utf-8"))
                signed = sign_passport(passport, args.private_key_path, passphrase, args.key_id)
                _write_report(json.dumps(signed, indent=2, ensure_ascii=False), args.output)
                return 0
            if args.passport_action == "create-live":
                if not args.input.is_file():
                    raise FileNotFoundError(f"JSON input file not found: {args.input}")
                payload = json.loads(args.input.read_text(encoding="utf-8"))
                if not isinstance(payload, dict) or not isinstance(payload.get("source"), dict) or not isinstance(payload.get("recovery"), dict):
                    raise ValueError("Live passport input must contain source and recovery objects.")
                repository = payload["source"].get("repository")
                recovery_commit = payload["recovery"].get("commit_sha")
                if not isinstance(repository, str) or not isinstance(recovery_commit, str):
                    raise ValueError("Live passport input requires source.repository and recovery.commit_sha strings.")
                github_token = os.getenv("GITHUB_TOKEN")
                if not github_token:
                    raise ValueError("Set GITHUB_TOKEN in the environment; never pass tokens as CLI arguments.")
                ci = verify_github_actions_run(
                    github_token, repository, args.ci_run_id, recovery_commit
                )
                if args.deployment_provider == "vercel":
                    provider_token = os.getenv("VERCEL_TOKEN")
                    if not provider_token:
                        raise ValueError("Set VERCEL_TOKEN in the environment; never pass tokens as CLI arguments.")
                    if not args.team_id:
                        raise ValueError("--team-id is required for Vercel deployment verification.")
                    deployment = verify_vercel_deployment(
                        provider_token, args.deployment_id, args.team_id, recovery_commit
                    )
                    deployment_url = f"https://api.vercel.com/v13/deployments/{args.deployment_id}"
                else:
                    provider_token = os.getenv("RENDER_API_KEY")
                    if not provider_token:
                        raise ValueError("Set RENDER_API_KEY in the environment; never pass tokens as CLI arguments.")
                    if not args.service_id:
                        raise ValueError("--service-id is required for Render deployment verification.")
                    deployment = verify_render_deployment(
                        provider_token, args.service_id, args.deployment_id, recovery_commit
                    )
                    deployment_url = f"https://api.render.com/v1/services/{args.service_id}/deploys/{args.deployment_id}"
                payload["ci"] = {
                    "provider": "github-actions", "run_id": ci["run_id"], "url": ci["url"],
                    "conclusion": ci["conclusion"], "commit_sha": ci["commit_sha"],
                    "evidence_origin": "provider_api", "verified": True,
                    "verified_by": ci["verified_by"], "verified_at": ci["observed_at"],
                }
                payload["deployment"] = {
                    "provider": deployment["provider"], "deployment_id": deployment["deployment_id"],
                    "url": deployment_url, "status": deployment["status"],
                    "commit_sha": deployment["commit_sha"], "evidence_origin": "provider_api",
                    "verified": True, "verified_by": deployment["verified_by"],
                    "verified_at": deployment["observed_at"],
                }
                result = create_passport(payload)
                _write_report(json.dumps(result, indent=2, ensure_ascii=False), args.output)
                return 0
            if args.passport_action == "verify-github-ci":
                github_token = os.getenv("GITHUB_TOKEN")
                if not github_token:
                    raise ValueError("Set GITHUB_TOKEN in the environment; never pass tokens as CLI arguments.")
                evidence = verify_github_actions_run(
                    github_token, args.repository, args.run_id, args.commit_sha
                )
                _write_report(json.dumps(evidence, indent=2, ensure_ascii=False), args.output)
                return 0
            if args.passport_action == "verify-deployment":
                if args.provider == "vercel":
                    provider_token = os.getenv("VERCEL_TOKEN")
                    if not provider_token:
                        raise ValueError("Set VERCEL_TOKEN in the environment; never pass tokens as CLI arguments.")
                    if not args.team_id:
                        raise ValueError("--team-id is required for Vercel deployment verification.")
                    evidence = verify_vercel_deployment(
                        provider_token, args.deployment_id, args.team_id, args.commit_sha
                    )
                else:
                    provider_token = os.getenv("RENDER_API_KEY")
                    if not provider_token:
                        raise ValueError("Set RENDER_API_KEY in the environment; never pass tokens as CLI arguments.")
                    if not args.service_id:
                        raise ValueError("--service-id is required for Render deployment verification.")
                    evidence = verify_render_deployment(
                        provider_token, args.service_id, args.deployment_id, args.commit_sha
                    )
                _write_report(json.dumps(evidence, indent=2, ensure_ascii=False), args.output)
                return 0
            if not args.input.is_file():
                raise FileNotFoundError(f"JSON input file not found: {args.input}")
            payload = json.loads(args.input.read_text(encoding="utf-8"))
            if args.passport_action == "create":
                result = create_passport(payload)
                _write_report(json.dumps(result, indent=2, ensure_ascii=False), args.output)
                return 0
            result = verify_passport(payload)
            if args.public_key:
                signature_result = verify_passport_signature(payload, args.public_key)
                result["signature"] = signature_result
                signature_valid = signature_result.get("signature_valid", False)
            else:
                result["signature"] = {
                    "signature_present": result.get("signature_present", False),
                    "signature_valid": None,
                    "note": "Provide --public-key to verify signer identity and signature.",
                }
                signature_valid = True
            _write_report(json.dumps(result, indent=2, ensure_ascii=False), args.output)
            return 0 if result.get("valid") and signature_valid else 1
        if (
            args.command in {"analyze-vercel", "analyze-render"}
            and (args.include_source_context or args.patch_file)
            and not args.github_repo
        ):
            raise ValueError("--include-source-context and --patch-file require --github-repo.")
        if args.command == "analyze":
            findings = analyze_file(args.log_file, max_findings=args.max_findings)
            report = (
                to_json(findings)
                if args.format == "json"
                else to_markdown(findings, source=str(args.log_file))
            )
            _write_report(report, args.output)
            return 0

        if args.command == "analyze-deploy":
            log_text = _read_log(args.log_file)
            findings = analyze_deployment_text(log_text, max_findings=args.max_findings)
            provider = detect_deployment_provider(log_text)
            triage = build_triage(findings)
            proposals = build_patch_proposals(findings, triage)
            report = (
                json.dumps({**json.loads(to_json(findings)), "triage": triage, "proposals": proposals}, indent=2, ensure_ascii=False)
                if args.format == "json"
                else to_markdown(
                    findings,
                    source=f"{args.log_file} (provider: {provider})",
                ).replace("# CI failure analysis", "# Deployment failure analysis", 1) + triage_to_markdown(triage) + proposals_to_markdown(proposals)
            )
            _write_report(report, args.output)
            return 0

        if args.command == "analyze-vercel":
            token = os.getenv("VERCEL_TOKEN")
            if not token:
                raise ValueError("Set VERCEL_TOKEN in the environment; never pass tokens as CLI arguments.")
            if not args.project_id or not args.team_id:
                raise ValueError(
                    "Set VERCEL_PROJECT_ID and VERCEL_TEAM_ID, or pass --project-id and --team-id."
                )
            bundle = fetch_vercel_failed_deployment(
                token, args.project_id, args.team_id, limit=args.limit
            )
        else:
            token = os.getenv("RENDER_API_KEY")
            if not token:
                raise ValueError("Set RENDER_API_KEY in the environment; never pass keys as CLI arguments.")
            if not args.service_id or not args.owner_id:
                raise ValueError(
                    "Set RENDER_SERVICE_ID and RENDER_OWNER_ID, or pass --service-id and --owner-id."
                )
            bundle = fetch_render_latest_deployment(
                token, args.service_id, args.owner_id, limit=args.limit
            )

        github_context = _fetch_github_context(args, bundle)
        source_context = None
        patch_validation = None
        if args.include_source_context or args.patch_file:
            if not args.github_repo or not github_context:
                raise ValueError("--include-source-context requires --github-repo and a GitHub commit context.")
            github_token = os.getenv("GITHUB_TOKEN")
            findings = analyze_deployment_text(bundle.log_text, max_findings=args.max_findings)
            triage = build_triage(findings, github_context.changed_files, github_context.workflow_runs)
            candidate_paths = list(dict.fromkeys(
                path for item in triage["ranked_findings"] for path in item["related_changed_files"]
            ))
            if args.include_source_context:
                source_context = fetch_github_source_context(
                    github_token, github_context.repository, bundle.commit_sha, candidate_paths
                )
            if args.patch_file:
                if not args.patch_file.is_file():
                    raise FileNotFoundError(f"Patch file not found: {args.patch_file}")
                if args.patch_file.stat().st_size > 64 * 1024:
                    raise ValueError("Patch file exceeds the 64 KiB validation limit.")
                patch_text = args.patch_file.read_text(encoding="utf-8")
                exact_sources = fetch_github_source_files(
                    github_token, github_context.repository, bundle.commit_sha, candidate_paths
                )
                validation = validate_unified_diff(patch_text, exact_sources, candidate_paths)
                verified_paths = [item["path"] for item in validation["files"]]
                patch_validation = {
                    "valid": validation["valid"],
                    "validated_file_count": len(verified_paths),
                    "paths": verified_paths,
                    "errors": validation["errors"],
                    "applied": False,
                    "written_to_disk": False,
                    "requires_human_approval": True,
                    "source_commit": bundle.commit_sha,
                }
        report = _format_provider_report(
            bundle, args.format, args.max_findings, github_context, source_context, patch_validation
        )
        _write_report(report, args.output)
        return 0
    except (OSError, UnicodeError, ValueError, ProviderAPIError) as exc:
        print(f"devworkflow: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
