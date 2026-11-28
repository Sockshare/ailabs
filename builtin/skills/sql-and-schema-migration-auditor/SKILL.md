---
name: sql-and-schema-migration-auditor
description: Audits SQL scripts, database migrations, and ORM queries for destructive DDL (DROP TABLE, TRUNCATE), blocking NOT NULL column additions without defaults, unguarded UPDATE/DELETE statements, and SELECT * hot paths. Use before running schema migrations.
---

# SQL & Schema Migration Safety Auditor

- **Domain:** Code Quality & Engineering
- **Standards & Framework:** Zero-Downtime Database Migrations & Query Safety
- **Target File Patterns:** `*.sql`, `*.py`, `*.js`, `*.ts`, `*.rb`, `*.java`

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
| `SQL-DESTRUCTIVE-DDL` | **CRITICAL** | Destructive DROP TABLE / TRUNCATE / DROP DATABASE Statement | Require explicit archival backups, multi-phase deprecation, and change-control signoff before destructive DDL. |
| `SQL-LOCK-NOT-NULL` | **HIGH** | ALTER TABLE ADD COLUMN NOT NULL Without DEFAULT (Full Table Rewrite/Lock) | Add the column nullable first, backfill in batches, then apply NOT NULL using a safe constraint. |
| `SQL-UNGUARDED-DML` | **CRITICAL** | Broad DELETE/UPDATE With 1=1 or Missing WHERE Clause | Always scope UPDATE and DELETE statements with a selective indexed WHERE predicate. |
| `SQL-SELECT-STAR` | **LOW** | SELECT * Query in Application or Migration Code | Enumerate explicit columns to reduce I/O, avoid schema-drift bugs, and prevent accidental PII exposure. |
