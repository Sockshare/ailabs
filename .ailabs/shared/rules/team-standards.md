---
name: team-engineering-standards
description: Shared organization-wide coding, documentation, and verification standards.
trigger: always_on
---

- Preserve existing docstrings and comments that are unrelated to requested code changes.
- Verify non-trivial edits by running unit tests or syntax checks via `run_command`.
- Cite modified files and symbols using clickable `file://` links.
