---
name: dataset-quality-and-pii-leakage-auditor
description: Audits CSV, JSONL, and JSON machine-learning and RAG datasets for malformed JSONL rows, exact duplicate records (train/eval leakage), and embedded PII or API keys (emails, SSNs, secret tokens) before fine-tuning or vector indexing.
---

# Dataset Quality & PII Leakage Auditor

- **Domain:** AI & Data Engineering
- **Standards & Framework:** ML Data Hygiene & Privacy-Preserving Training
- **Target File Patterns:** `*.jsonl`, `*.csv`, `*.json`

## Automated CLI Scanner (`scripts/audit.py`)
```bash
python3 scripts/audit.py --target /path/to/datasets --format json --verify-determinism
```
