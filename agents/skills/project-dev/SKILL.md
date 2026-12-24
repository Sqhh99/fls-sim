---
name: project-dev
description: Guide software development from scoping through implementation and handoff with proportional rigor — keeping small daily changes lightweight while applying design alignment, safety checks, and traceability to complex work. Project-, stack-, and agent-agnostic; reads repo conventions from `AGENTS.md`.
---

# Project Development

This skill defines a disciplined, proportional development workflow that works across
languages, frameworks, and coding agents.

## Project-specific configuration

Before changing code, read [`AGENTS.md`](../../../AGENTS.md) for:
- Module structure, dependency/layering rules, and forbidden patterns
- Coding style, naming, localization/i18n, and error-handling conventions
- Build, test, lint, and packaging commands
- Compatibility contracts (file formats, schemas, APIs, ABIs, persisted settings)

Follow repository rules in `AGENTS.md` whenever they refine or override defaults here.

---

## Choose the right workflow tier

Size the work before writing code (see `agents/README.md` for the full tier table):

### Tier 1 — Lightweight / Daily
*Typos, docs/comment edits, trivial config updates, small self-contained bug fixes, minor
UI or style adjustments.*

1. Read the relevant code and immediate callers/tests.
2. Make the smallest clean change that solves the problem.
3. Run targeted verification (see `project-testing`).
4. Summarize what changed and what was verified concisely in chat.
5. **Do not** create `docs/plans/`, `docs/tasks/`, or `docs/work-logs/`. If the fix
   completes or advances an item in an existing active `docs/tasks/` tracker, update that
   entry in place (`project-task`).

### Tier 2 — Standard / Substantive
*New features, non-trivial bug fixes, cross-module changes, public API/schema/format/UI/build
updates.*

1. Clarify ambiguous requirements or trade-offs with the user before editing.
2. Outline a short plan in chat (3–6 steps). Write a `docs/plans/` file **only** if the
   design needs durable review/approval or spans multiple sessions.
3. Implement in cohesive, reviewable units matching existing repository conventions.
4. Add or update tests covering the behavior and edge cases (`project-testing`).
5. Self-review your diff for regressions, edge cases, and layering/style compliance
   (`project-review`).
6. Document without duplication (`project-records`), and update any linked active
   `docs/tasks/` entry in place:
   - **Single-session PR:** write only the PR record before opening the PR.
   - **Non-PR substantive work:** maintain one work log, appending follow-ups in place
     (if it later moves into a PR, link that work log from the PR record instead of
     duplicating its details).
   - **Multi-session PR:** carry cross-session handoff in one place—an existing active
     `docs/tasks/` tracker, a draft PR record (finalized in place when opening the PR), or
     one consolidated work log. When opening the PR, write or finalize the PR record and
     link any existing work log or task tracker (never link a missing log or self-link).

### Tier 3 — Complex / Multi-PR
*Multi-PR initiatives, architectural overhauls, breaking protocol/format/ABI changes, or
high-risk migrations.*

1. If the initiative spans **multiple PRs** (or multiple independent milestones), break it
   into verifiable phases in `docs/tasks/` (`project-task`). If the entire change ships in
   a **single PR**—even across multiple sessions—do **not** create a new task list (use a
   work log, draft PR, or `docs/plans/` for handoff, and still update any existing active
   `docs/tasks/` entry it advances).
2. Record hard-to-reverse architectural, format, or contract decisions in `docs/adr/`
   (`project-records`) before locking in code.
3. Write a technical plan in `docs/plans/` when explicit pre-implementation alignment is
   needed.
4. Deliver in vertical, testable slices—keeping the build green between steps.
5. Run full repository verification gates, document without duplication (`project-records`),
   and update any linked `docs/tasks/` entries with verified evidence.

---

## Universal engineering standards

1. **Read before writing.** Inspect adjacent files, interfaces, and tests so new code fits
   the codebase's existing idioms, types, error handling, and architecture.
2. **Stay strictly scoped.** Avoid drive-by reformatting, unrelated refactors, or
   speculative abstractions outside the request. If you notice an unrelated bug, note it
   briefly instead of silently expanding the diff.
3. **Respect architectural boundaries.** Fix layering, visibility, or dependency violations
   by placing code in the right layer—never by weakening or bypassing enforcement checks.
4. **Fix root causes, not symptoms.** For bug fixes, trace the concrete failure mechanism
   first. Do not mask failures with broad error swallowing, arbitrary retries, or weakened
   assertions.
5. **Treat external and persisted inputs as untrusted.** Validate sizes, offsets, types,
   ranges, encodings, paths, and schemas before allocating memory, deserializing, or
   mutating state.
6. **Keep state transitions safe.** Avoid leaving partially written files, corrupted state,
   or dangling resources on error or cancellation. Call out any migration or compatibility
   impact explicitly.
7. **Keep contracts and docs in sync.** When changing public APIs, file formats, CLI flags,
   or configuration keys, update the corresponding specs, reference readers, or user docs
   in the same change.
8. **Respect commit hygiene.** Follow the repository's commit message format (e.g.,
   Conventional Commits) and never stage build outputs, local secrets, or machine-specific
   paths.

---

## Handoff checklist before finishing

- Diff contains only intended changes (no stray debug output or unrelated edits).
- Appropriate tests and static checks ran and passed, or any unrun/skipped checks are
  stated honestly with their reason (`project-testing`).
- No unnecessary `docs/` files were created for Tier 0/1 work; any linked active
  `docs/tasks/` entries are synced and Tier 2/3 records avoid duplicating content
  (`project-records`, `project-task`).
