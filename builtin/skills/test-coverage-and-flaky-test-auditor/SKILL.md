---
name: test-coverage-and-flaky-test-auditor
description: Maps source modules without matching unit tests and scans test suites for flaky anti-patterns (hardcoded time.sleep waits, unseeded random calls, live unmocked external HTTP requests, and no-op assert True checks). Use when hardening CI test reliability.
---

# Test Coverage & Flaky Test Auditor

- **Domain:** Code Quality & Engineering
- **Standards & Framework:** Deterministic Testing & CI Reliability
- **Target File Patterns:** `*.py`, `*.js`, `*.ts`

## Automated CLI Scanner (`scripts/audit.py`)
```bash
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```
