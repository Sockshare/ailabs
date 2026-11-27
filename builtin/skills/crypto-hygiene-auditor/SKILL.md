---
name: crypto-hygiene-auditor
description: Detects weak hashing algorithms (MD5/SHA1 for security), insecure cipher modes (AES-ECB/DES/RC4), hardcoded IVs/salts, non-cryptographic RNGs for tokens, and disabled TLS certificate verification. Use when reviewing cryptographic or TLS networking code. Do not use for checksum-only display tags.
---

# Cryptographic Hygiene & TLS Auditor

- **Security Domain:** AppSec / Cryptography
- **Standards & Framework:** NIST SP 800-131A & OWASP A02
- **Target File Patterns:** `*.py`, `*.js`, `*.ts`, `*.go`, `*.java`, `*.rs`, `*.c`, `*.cpp`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <repo_dir>` to identify weak algorithms, disabled TLS checks, and insecure RNGs.
2. Distinguish non-security uses (e.g., cache keys) from security-critical tokens, signatures, and password hashes.
3. Provide drop-in replacement snippets using AES-256-GCM, SHA-256, Argon2id, and OS CSPRNGs.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `CRY-HASH` | **HIGH** | Weak Hash Function (MD5 / SHA1) | Use SHA-256/SHA-3 for integrity and Argon2id/scrypt/bcrypt for password hashing. |
| `CRY-TLS` | **CRITICAL** | TLS Certificate Verification Disabled | Always verify TLS certificates using trusted CA bundles and TLS 1.2+/1.3. |
| `CRY-ECB` | **HIGH** | Insecure Symmetric Cipher / ECB Mode | Use authenticated encryption (AES-256-GCM or ChaCha20-Poly1305) with unique nonces. |
| `CRY-RNG` | **MEDIUM** | Non-Cryptographic PRNG Potentially Used for Security Tokens | Use secrets.token_urlsafe() (Python) or crypto.randomBytes() (Node) for tokens and nonces. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
