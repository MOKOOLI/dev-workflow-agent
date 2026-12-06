# Verified Recovery Passport

The Recovery Passport is a portable JSON bundle linking a failure fingerprint,
the exact source commit used to validate a proposed patch, the recovery commit,
a CI run, and a subsequent deployment.

## Create and verify

Prepare a JSON input file with these six objects: failure, source,
patch_validation, recovery, ci, and deployment. Required fields:

- failure: fingerprint (64-character SHA-256 hex), provider, run_url
- source: repository (owner/repository), commit_sha
- patch_validation: valid=true, based_on_commit (same as source commit), patch_sha256 (SHA-256 of the validated unified diff), paths (1–5 safe paths)
- recovery: commit_sha (the commit containing the reviewed fix)
- ci: provider, run_id, url, conclusion, commit_sha, evidence_origin
- deployment: provider, deployment_id, url, status, commit_sha, evidence_origin

Both CI and deployment commit SHAs must exactly match recovery.commit_sha.
CI conclusion must be success. Deployment status must be live, ready, success,
succeeded, or deployed (case-insensitive). Evidence origin must be either
provider_api or user_supplied.

Create a passport:

    devworkflow passport create evidence-input.json --output recovery-passport.json

Verify it offline:

    devworkflow passport verify recovery-passport.json

## Trust model

- source.commit_sha is the exact source snapshot against which the patch proposal was validated.
- recovery.commit_sha, the CI commit, and the deployment commit must match exactly for a complete recovery chain.
- complete_user_supplied means the supplied fields are internally consistent but have not been independently checked.
- complete_unverified means both evidence origins claim provider API retrieval, but this offline verifier still does not authenticate them.
- incomplete means the commit chain or successful outcomes do not line up.
- The patch digest identifies the proposed diff, but this release does not prove that the recovery commit contains that diff.\n- The passport SHA-256 digest detects modification only when compared with a trusted copy. Anyone able to rewrite the file can recompute it. It is not a signature, attestation, or tamper-proof proof.
- URLs must be HTTPS and credential-free; query strings and fragments are stripped. Raw logs and source code are not included.
- This tool never applies a patch, runs a command, commits, opens a PR, or deploys.

A future release can add provider-backed fetching and signed attestations.
Do not market this first release as independently verified recovery.
