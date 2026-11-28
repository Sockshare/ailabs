---
name: dead-code-and-complexity-auditor
description: Performs deterministic Python AST static analysis to detect unused imports, functions exceeding 80 lines, high cyclomatic complexity (>14 branches), deep nesting, and bare except blocks. Use when refactoring or auditing codebase maintainability.
---

# Dead Code & Cyclomatic Complexity Auditor

- **Domain:** Code Quality & Engineering
- **Standards & Framework:** Python AST Structural Quality & Maintainability
- **Target File Patterns:** `*.py`

## Automated CLI Scanner (`scripts/audit.py`)
```bash
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In AST Rules
| Rule ID | Severity | Detection Rule | Remediation |
| :--- | :--- | :--- | :--- |
| `AST-BARE-EXCEPT` | **MEDIUM** | Bare `except:` catches SystemExit/KeyboardInterrupt | Catch specific exception classes or `Exception`. |
| `AST-HIGH-COMPLEXITY` | **MEDIUM** | Function cyclomatic complexity exceeds 14 branches | Decompose complex branches into focused helper functions. |
| `AST-LONG-FUNC` | **LOW** | Function body exceeds 90 lines | Extract cohesive sub-steps into smaller testable units. |
| `AST-UNUSED-IMPORT` | **LOW** | Imported symbol appears unused in module body | Remove unused imports to reduce startup overhead and clutter. |
