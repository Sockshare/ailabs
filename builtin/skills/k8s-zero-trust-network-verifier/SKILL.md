---
name: k8s-zero-trust-network-verifier
description: Audits Kubernetes YAML manifests and Helm templates for privileged containers, root execution, hostNetwork/hostPID, dangerous Linux capabilities, missing NetworkPolicy isolation, and overly permissive RBAC ClusterRoles. Use when reviewing Kubernetes deployment or RBAC manifests.
---

# Kubernetes Zero-Trust & Pod Security Verifier

- **Security Domain:** CloudSec / Kubernetes
- **Standards & Framework:** CIS Kubernetes Benchmark & Pod Security Standards (Restricted)
- **Target File Patterns:** `*.yaml`, `*.yml`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <k8s_dir>` to flag Pod Security and RBAC violations.
2. Verify every production namespace defines default-deny ingress/egress `NetworkPolicy` resources.
3. Output a hardened Pod `securityContext` YAML patch.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `K8S-PRIV` | **CRITICAL** | Privileged Container Enabled | Set securityContext.privileged: false and drop ALL capabilities. |
| `K8S-HOST` | **HIGH** | Host Namespace Sharing (hostNetwork / hostPID / hostIPC) | Disable host namespace sharing unless strictly required for CNI/daemon infrastructure. |
| `K8S-ROOT` | **HIGH** | Container Running As Root / Privilege Escalation Allowed | Enforce runAsNonRoot: true, allowPrivilegeEscalation: false, and readOnlyRootFilesystem: true. |
| `K8S-RBAC` | **CRITICAL** | Cluster-Admin or Wildcard RBAC Verbs/Resources | Replace wildcard RBAC with namespace-scoped Roles listing exact verbs and resources. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
