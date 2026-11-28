---
name: performance-and-memory-hotspot-auditor
description: Detects blocking calls inside async functions, missing HTTP or subprocess timeouts, unclosed file handles without context managers, catastrophic regex backtracking risks, and unbounded global caches. Use when reviewing backend services for latency spikes or memory leaks.
---

# Performance & Memory Hotspot Auditor

- **Domain:** Code Quality & Engineering
- **Standards & Framework:** Runtime Performance, Async Hygiene & Resource Safety
- **Target File Patterns:** `*.py`, `*.js`, `*.ts`, `*.jsx`, `*.tsx`, `*.go`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <repo_dir> --verify-determinism` to detect deterministic findings.
2. Inspect each flagged line in context to verify true positives vs. intentional test fixtures.
3. Apply minimal surgical fixes and re-run `scripts/audit.py` to confirm resolution.

## Automated CLI Scanner (`scripts/audit.py`)
```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Remediation |
| :--- | :--- | :--- | :--- |
| `PERF-ASYNC-BLOCK` | **HIGH** | Blocking Call Inside Async Function (time.sleep / sync requests) | Use await asyncio.sleep() and an async HTTP client (httpx.AsyncClient / aiohttp) inside async coroutines. |
| `PERF-NO-TIMEOUT` | **MEDIUM** | Network or Subprocess Call Potentially Missing Timeout | Always pass an explicit timeout=... argument to prevent worker threads from hanging indefinitely. |
| `PERF-UNCLOSED-OPEN` | **LOW** | Raw File open() Assigned Without Context Manager | Wrap file handles in `with open(...) as fh:` to guarantee deterministic descriptor closure. |
| `PERF-REDOS-NESTED` | **HIGH** | Nested Quantifier Regex (Potential Catastrophic Backtracking / ReDoS) | Eliminate nested quantifiers such as (a+)+ or (.+)* to prevent exponential backtracking on hostile inputs. |
