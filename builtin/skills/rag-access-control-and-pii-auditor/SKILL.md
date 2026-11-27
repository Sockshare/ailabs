---
name: rag-access-control-and-pii-auditor
description: Audits Retrieval-Augmented Generation (RAG) ingestion and query pipelines to ensure pre-retrieval caller-identity ACL filtering (defeating the Confused Deputy anti-pattern), row-level security predicates, and PII redaction before embedding or LLM generation. Use when auditing RAG or vector-search applications.
---

# Enterprise RAG Access Control & PII Redaction Auditor

- **Security Domain:** AI / Enterprise Grounding
- **Standards & Framework:** OWASP LLM02 & Confused-Deputy RAG Prevention
- **Target File Patterns:** `*.py`, `*.js`, `*.ts`, `*.sql`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <rag_repo_dir>` to inspect retrieval queries and ingestion pipelines.
2. Confirm ACL filtering happens *before* vector/BM25 retrieval (never post-hoc in prompt text).
3. Confirm PII fields are scrubbed and all grounded answers enforce source-document citation checks.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `RAG-NO-ACL` | **CRITICAL** | Vector / Search Query Potentially Missing Caller Identity Filter | Enforce pre-retrieval IAM/tenant metadata filters using the authenticated caller's identity. |
| `RAG-PII-RAW` | **HIGH** | Raw PII Column Selected Into Embedding / Prompt Text | Mask or tokenize sensitive PII fields before indexing embeddings or passing chunks to LLMs. |
| `RAG-SERVICE-ACCT` | **MEDIUM** | Shared Service Account Used Without End-User Identity Propagation | Propagate end-user OAuth/OIDC identity or apply strict pre-retrieval ACL intersections. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
