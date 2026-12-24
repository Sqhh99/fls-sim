---
name: project-review
description: Conduct high-signal, read-only-by-default code reviews calibrated by risk and severity — focusing on correctness, security, compatibility, and test coverage, and archiving to `docs/code-reviews/` only when requested or for formal milestone/release audits. Project-, stack-, and agent-agnostic; reads repo invariants from `AGENTS.md`.
---

# Project Code Review

This skill defines how to review code, diffs, pull requests, and release candidates with
high signal and zero unnecessary repository churn.

## Core rule: read-only by default

**A code review does not modify files or create `docs/code-reviews/` records by default.**

- **Deliver the review in chat** for routine PR reviews, diff checks, targeted file
  audits, and self-reviews. Keep the working tree clean.
- **Archive to `docs/code-reviews/`** (`project-records`) **only** when:
  1. The user explicitly asks to save or archive the review, OR
  2. It is a formal milestone, release-readiness, or high-risk audit where `AGENTS.md` or
     the user requests a permanent review record.
- **Do not apply fixes during a review request** unless the user explicitly asks to review
  *and* fix. Present findings first so the user can decide scope.

## Project-specific configuration

Read [`AGENTS.md`](../../../AGENTS.md) for:
- Layering/architecture invariants and forbidden dependencies
- Untrusted-input, concurrency, localization, and UI rules
- Verification commands you may run (read-only) to confirm a suspected bug

---

## Review workflow

1. **Establish scope and context.**
   - Inspect the exact diff, commit/branch range, and surrounding callers/callees—not just
     the changed lines in isolation.
   - Note explicitly what you inspected (source reading, call-path tracing, tests run) and
     what was **not covered** (e.g., another OS, interactive GUI, unavailable dataset).
2. **Audit in risk priority order:**
   1. **Correctness & lifecycle:** Logic bugs, off-by-one/boundary errors, null/empty
      handling, error propagation, concurrency/race conditions, resource or file-handle
      leaks.
   2. **Security & untrusted input:** Bounds checks before allocation/copy, integer
      overflow/narrowing/UB, path traversal or relative-path bugs, injection, memory or
      decompression caps.
   3. **Compatibility & migrations:** Breaking changes to file formats, database schemas,
      public APIs, plugin ABIs, persisted settings, or packaging layouts; rollback/atomic
      write safety.
   4. **Architecture & boundaries:** Layering violations, leaky abstractions, unintended
      coupling, or bypassed static checks.
   5. **Tests & verification:** Missing regression tests, untested error/malformed paths,
      skipped checks, or claims that exceed what was actually verified.
   6. **Maintainability & UX:** Confusing state handling, missing localization/accessibility
      details, or clear readability issues. Keep style nits minimal and clearly labeled.
3. **Verify before reporting.**
   - Trace the real execution path from entry point to sink.
   - Check whether a safeguard already exists upstream or downstream before flagging a
     finding.
   - State reachability honestly—do not inflate theoretical edge cases or unreachable code
     into `Critical` or `High`.

---

## Severity scale

| Severity | Meaning |
| --- | --- |
| **Critical** | Data loss/corruption, security vulnerability, undefined behavior/crash on valid or untrusted input, broken release/build |
| **High** | Likely bug or major functional/UX regression reachable in normal use |
| **Medium** | Real edge-case bug, moderate security/resource gap, notable performance or maintainability problem, or important test gap |
| **Low** | Minor edge case, small UX polish, or low-risk defensive improvement |
| **Nit** | Purely optional naming, style, or clarity suggestion (use sparingly) |

---

## Output format

### 1. Chat review (default — read-only)

Keep output scannable and actionable:
- **Summary & verdict:** 1–3 sentences on overall readiness and highest risk. If there are
  no material findings, state that plainly—never invent filler nits.
- **Findings (ordered Critical → Nit):** For each finding, include:
  - **Severity & title**
  - **Location:** `path/to/file:line` (or symbol)
  - **Issue & impact:** Concrete execution path and honest reachability
  - **Suggested fix:** Clear, minimal remediation (and test case to add)
- **Scope & verification notes:** Briefly state what was checked and what could not be
  verified.

### 2. Archived formal review (`docs/code-reviews/YYYY-MM-DD-<topic>.md`)

When archiving is requested or required for a formal audit:
- Use the `Code review` template in `agents/skills/project-records/SKILL.md`.
- Include a `## Verified correct — do not "fix" these` section for subtle invariants that
  were audited and confirmed sound.
- Keep original line numbers anchored to the reviewed commit SHA.
- When findings are later resolved, update statuses and `**Fix.**` notes **in place**
  rather than creating a duplicate review file.
