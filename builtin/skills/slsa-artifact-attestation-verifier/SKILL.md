---
name: slsa-artifact-attestation-verifier
description: Verifies build scripts, release manifests, SHA-256 checksum bundles, and in-toto/SLSA provenance attestations for hermetic builds, reproducible outputs, and signed artifact digests. Use when verifying software build integrity.
---

# SLSA Provenance & Build Attestation Verifier

- **Security Domain:** Supply Chain / Build Integrity
- **Standards & Framework:** SLSA v1.0 (Levels 1–4) & Sigstore
- **Target File Patterns:** `*.json`, `*.yaml`, `*.yml`, `*.sh`, `Makefile`, `*.sha256`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <repo_dir>` to inspect build pipelines and release manifests.
2. Compute deterministic SHA-256 digests for release artifacts and validate against SLSA v1.0 L2/L3 requirements.
3. Emit a signed JSON build-integrity verification manifest.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `SLSA-NO-VERIFY` | **HIGH** | Artifact Download Without Checksum or Signature Verification | Verify SHA-256 checksums or Sigstore cosign signatures immediately after download. |
| `SLSA-MUTABLE-REF` | **MEDIUM** | Build Fetches Mutable Git Branch Instead of Tag/Commit | Pin external source builds to immutable commit hashes or signed release tags. |
| `SLSA-UNSIGNED` | **MEDIUM** | Release Script Missing Digest / Provenance Generation | Generate SHA-256 manifests and SLSA/Sigstore provenance attestations during release. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
