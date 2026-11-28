---
name: repo-release-readiness-auditor
description: Pre-release and pre-GitHub-push audit checking missing LICENSE/README/.gitignore files, hardcoded local user home paths, leftover debug breakpoints (pdb/debugger), and oversized binary files (>5 MB). Use before publishing or tagging a repository.
---

# Repository Release Readiness Auditor

- **Domain:** Code Quality & Engineering
- **Standards & Framework:** Open-Source Release & Repository Hygiene
- **Target File Patterns:** Full repository tree

## Automated CLI Scanner (`scripts/audit.py`)
```bash
python3 scripts/audit.py --target /path/to/repo --format json --verify-determinism
```
