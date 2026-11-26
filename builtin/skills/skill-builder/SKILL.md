---
name: skill-builder
description: >-
  Create new AI agent skills (`SKILL.md` + `scripts/` + `references/` + `evals/evals.json`),
  modify and improve existing skills, run paired `with_skill` vs. `without_skill` evaluations,
  collect human `feedback.json` reviews, and optimize YAML frontmatter trigger descriptions.
  Use whenever the user asks to create a skill from scratch, turn a workflow or app into a skill,
  benchmark a skill, or improve skill triggering.
---

# Skill Builder (`skill-builder`)

Follow this lifecycle whenever creating or improving an AiLabs / open-standard `SKILL.md` skill:

1. **Capture Intent:** Clarify what the skill enables, when it should trigger (and negative triggers when it should *not*), expected output formats, and whether deterministic scripts (`scripts/*.py`) should handle data processing.
2. **Author `SKILL.md` & Progressive-Disclosure Directory:**
   - Keep `SKILL.md` concise (<500 lines) with YAML frontmatter (`name`, `description` including both positive `Use when...` and negative `Do not use for...` clauses).
   - Offload deterministic logic, validation, and report generation into `scripts/` (zero web-server dependency).
   - Place large reference schemas in `references/` with explicit pointers when to read them.
3. **Run Paired `with_skill` vs. Baseline Evaluations:**
   - Define realistic prompts and assertions in `evals/evals.json`.
   - Execute both `with_skill` and `without_skill` (or `old_skill` snapshot) runs into `<skill>-workspace/iteration-<N>/`, recording `timing.json`, `grading.json`, and `benchmark.json`.
4. **Iterate with Human Feedback (`feedback.json`):**
   - Generalize from feedback rather than overfitting to narrow test examples; explain *why* instructions matter rather than relying on rigid all-caps directives.
5. **Optimize Trigger Description (60/40 Split):**
   - Evaluate candidate descriptions across a 60% train / 40% held-out test set of should-trigger and near-miss should-not-trigger queries before updating `SKILL.md` frontmatter.
