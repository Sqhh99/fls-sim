---
name: project-records
description: Write and maintain proportional, non-duplicative engineering records under `docs/` — PR records, consolidated work logs, plans, ADRs, formal code-review archives, investigations, and benchmark reports. Skips routine small edits and read-only reviews by default. Project-, stack-, and agent-agnostic; reads repo overrides from `AGENTS.md`.
---

# Project Records

This skill defines a project-agnostic, proportional engineering documentation system under
`docs/`. Its goal is **durable traceability for substantive and complex work without
creating paperwork for everyday edits or duplicating the same summary across multiple
files**.

## Project-specific configuration

This skill intentionally contains **no project-specific build commands, file paths, or
release checklists** so it can be reused across repositories.

Before writing a record, check the repository root for:
1. **`AGENTS.md`** — read its workflow / records section for repository-specific record
   triggers, exemptions, verification commands, and PR checklist additions.
2. **A PR/MR template** (such as `.github/pull_request_template.md`, if present) — match
   its sections and checklist items in PR records.
3. **`CONTRIBUTING.md`** (if present) — follow any AI-disclosure or issue-linking rules.

If none of those files specify overrides, use the proportional defaults below.

---

## Proportional trigger & anti-duplication rules

Follow the work-sizing tiers from [`agents/README.md`](../../README.md):

1. **Skip records for Tier 0 (read-only) and Tier 1 (lightweight/daily) work.**
   - Read-only Q&A, explorations, and routine code reviews stay in chat unless the user
     explicitly asks to archive them.
   - Typos, doc/comment/agent-doc tweaks, trivial config updates (e.g., `.gitignore`),
     and small self-contained fixes do **not** get `docs/plans/`, `docs/tasks/`, or
     `docs/work-logs/` files. Clear commit messages and a concise chat reply are enough.
2. **Record without duplication (by session span and delivery path).**
   - **Single-session PR:** Write **only** the **PR record** (`docs/pull-requests/`)
     before opening the PR. Do **not** also create a `docs/work-logs/` file.
   - **Non-PR substantive work:** Maintain **one** work log (`docs/work-logs/`) per topic
     and append `## Follow-up (YYYY-MM-DD)` sections in place for later iterations. If that
     work later transitions into a PR, write the PR record and link the existing work log
     without copying its session history or file-by-file table.
   - **Multi-session PR:** Carry cross-session handoff in **one** anchor—an existing
     active `docs/tasks/` tracker, a draft PR record (`status: draft`, finalized in place
     to `ready` when opening the PR), **or** one consolidated work log (`docs/work-logs/`,
     appending follow-ups in place). When opening the PR:
     - Finalize the existing draft PR record in place (do not create a second PR file or
       self-link), or create the PR record if none exists yet.
     - Link to the work log or task tracker **only if one exists**; summarize only the
       final user/developer-visible behavior, risks, and verification without duplicating
       session logs or file tables.
   - **Meta-documentation edits:** Creating or syncing a `docs/tasks/` tracker, updating
     `agents/` docs, or tweaking another record does **not** require a standalone work log.
3. **Update in place when state changes.** When a plan finishes, a formal review finding
   is fixed, or an ADR is superseded, update the existing file in place instead of creating
   a second archive.

---

## Record catalogue

| Record | When to write | When to skip | Path pattern | Status flow |
| --- | --- | --- | --- | --- |
| **PR record** | Before opening a substantive pull request (also used as the PR body) | Small trivial PRs if repo allows using the PR UI directly; non-PR work | `docs/pull-requests/YYYY-MM-DD-<topic>.md` | `draft` → `ready` → `merged` \| `closed` |
| **Work log** | Substantive non-PR work, or multi-session PR work needing cross-session handoff not already held in `docs/tasks/` or a draft PR | Tier 0/1 edits, single-session PRs (use a PR record only), meta-doc updates | `docs/work-logs/YYYY-MM-DD-<topic>.md` | `in-progress` → `done` |
| **Plan** | Before complex/cross-module work needing durable pre-implementation review or approval | Tier 1 edits and straightforward Tier 2 changes where brief chat alignment suffices | `docs/plans/YYYY-MM-DD-<topic>.md` | `draft` → `approved` → `completed` \| `superseded` |
| **Code review** | Formal milestone, pre-release, or high-risk audits, or when the user asks to archive a review | Routine read-only chat reviews, quick diff checks, or self-reviews | `docs/code-reviews/YYYY-MM-DD-<topic>.md` | `open` → `partially-resolved` → `resolved` |
| **ADR** | Hard-to-reverse architectural, data-format, ABI, dependency, or cross-cutting decisions | Easily reversible local implementation choices | `docs/adr/NNNN-<decision>.md` | `proposed` → `accepted` → `superseded` \| `deprecated` |
| **Investigation** | Non-obvious bugs, race conditions, platform quirks, or root-cause analyses worth preserving | Straightforward bugs whose cause is obvious from the commit diff | `docs/investigations/YYYY-MM-DD-<topic>.md` | `investigating` → `resolved` \| `mitigated` |
| **Benchmark** | Hot-path optimizations, expensive algorithms, or large-scale verification runs whose numbers guide future trade-offs | Changes without meaningful performance or scale measurements | `docs/benchmarks/YYYY-MM-DD-<topic>.md` | `recorded` |

---

## Universal rules

1. **Language.** Write all records in **English**. When quoting a user request, quote it
   **verbatim** in its original language without translating or paraphrasing.
2. **Naming & dates.**
   - Use `YYYY-MM-DD-<topic>.md` with a short kebab-case slug (except ADRs, which use
     zero-padded sequential numbering: `0001-<decision>.md`).
   - Always use absolute ISO dates (`2026-06-01`, never "today" or "last week").
3. **YAML frontmatter.** Start every record with a short frontmatter block:
   ```yaml
   ---
   date: YYYY-MM-DD
   type: plan | work-log | code-review | pull-request | adr | investigation | benchmark
   status: <status from table above>
   branch: <git-branch>
   scope: [<module-or-area>, ...]
   related: []
   ---
   ```
   Keep frontmatter concise.
4. **Cross-linking.** Link related records using repo-relative paths (`../work-logs/...`,
   `../adr/...`) so links resolve locally and in hosted Git web views.
5. **Honest verification (non-negotiable).**
   - **Never tick a verification checkbox for a command you did not run.** Leave it
     unchecked and state plainly why (environment limitation, not applicable, pending
     maintainer run, etc.).
   - Always state verification status explicitly, including `"not built, not tested"`
     when no build/test command was executed.
6. **State scope boundaries.** Record what was **not** done, **not** tested, or
   **deliberately left out** as clearly as what was done.
7. **AI disclosure.** When required by `AGENTS.md`, the repository's PR/MR template, or
   `CONTRIBUTING.md`, state honestly which parts were AI-assisted and how they were
   verified.

---

## 1. PR record — `docs/pull-requests/YYYY-MM-DD-<topic>.md`

Written before opening a substantive pull request (or maintained as `status: draft` and
finalized in place when ready) and used as the PR body. If the repository has a PR/MR
template (such as `.github/pull_request_template.md`), match its sections and checklists
exactly; otherwise use the template below and merge any checklist items from `AGENTS.md`.

```markdown
---
date: YYYY-MM-DD
type: pull-request
status: ready
branch: <branch>
scope: [<module-or-area>]
related: []
---

# PR: <title>

- **Date:** YYYY-MM-DD
- **Branch:** `<branch>` → `<target-branch>` (base: `<base-sha>`)
- **Related records:** links to task / plan / work log / code review / ADR, if any

## Related
Issue/Discussion reference (follow repo rules on closing keywords) or concise problem statement.

## What changed
User-visible and developer-visible behavior changes. Do not just paste a file list.

## Type of change
- [ ] Bug fix
- [ ] New feature
- [ ] Performance or refactoring (no behavior change intended)
- [ ] Docs, CI, or build only

## Risks & Compatibility
Breaking changes, persisted data/config migrations, or rollback notes (or `None`).

## How it was tested
- [ ] <project test command>
- [ ] <project static/lint command>
- [ ] <manual or visual verification of affected flows>

Leave any unrun box unchecked and state why, and who needs to run it before merge.

## Checklist
- [ ] Verified scope boundaries and open items are documented
- [ ] Project-specific checks from `AGENTS.md` (i18n, UI screenshots, etc.)
- [ ] AI disclosure: No / Yes (state which parts and how they were verified)
```

Keep the PR body and this file aligned.

---

## 2. Work log — `docs/work-logs/YYYY-MM-DD-<topic>.md`

Use for substantive non-PR work, or multi-session PR work that needs cross-session handoff
when neither an active `docs/tasks/` tracker nor a draft PR record already carries it.
Skip for Tier 1 edits and single-session PRs (use a PR record only). When follow-up
requests continue the same topic, **append a `## Follow-up (YYYY-MM-DD)` section** in
place rather than creating a new file. If non-PR work later moves into a PR, keep this
work log as the session history and link to it from the PR record instead of duplicating
its details.

```markdown
---
date: YYYY-MM-DD
type: work-log
status: done
branch: <branch>
scope: [<module-or-area>]
related: []
---

# Work log: <one-line topic>

- **Date:** YYYY-MM-DD
- **Branch:** `<branch>` (base: `<base-sha>`)
- **Commits:** `<sha1>`, `<sha2>` *(or `uncommitted`)*
- **Related:** links to task / plan / ADR / review / PR, if any

## 1. Request
> <User request, quoted verbatim in its original language>

Brief 1–2 sentence summary of what was asked for and any assumptions made.

## 2. Approach
Ordered steps actually carried out (or link to `../plans/...` and note any deviations).

## 3. Files changed
| File | Change & Rationale | Addresses |
| --- | --- | --- |
| `path/to/file` | Why it changed, not only what changed | Plan step / review finding # / bug |

*(Omit `Addresses` for simple single-purpose changes.)*

## 4. Verification
- [ ] `<command 1>` — pass / fail / skipped / not run (reason)
- [ ] `<command 2>` — pass / fail / skipped / not run (reason)

Plain prose summary of what was verified and what was not.

## 5. Open items
Unfinished work, known limitations, or follow-ups deliberately deferred.
```

---

## 3. Plan — `docs/plans/YYYY-MM-DD-<topic>.md`

Write **before** implementing a complex feature, cross-module refactor, or approval-gated
design that needs durable alignment. Skip when a short chat outline is sufficient.

```markdown
---
date: YYYY-MM-DD
type: plan
status: draft
branch: <branch>
scope: [<module-or-area>]
related: []
---

# Plan: <concise title>

## 1. Context & Goal
Why this change is needed and what success looks like.

## 2. Non-goals
What is explicitly out of scope.

## 3. Approach & Alternatives
Chosen design, key API/data changes, and why alternatives were rejected.
(If this introduces a hard-to-reverse architectural commitment, write an ADR too.)

## 4. Implementation steps
1. Step one (files/modules affected)
2. Step two

## 5. Risks & Compatibility
Migrations, persisted-file/schema compatibility, performance impact, or rollback notes.

## 6. Verification plan
Exact commands, tests, or manual checks required before marking complete.
```

---

## 4. Code review — `docs/code-reviews/YYYY-MM-DD-<topic>.md`

Use **only** for formal milestone, pre-release, or high-risk audits, or when the user
explicitly asks to archive a review (see `project-review` for default read-only chat
reviews).

### Severity & status conventions
- **Severity:** `Critical` · `High` · `Medium` · `Low` · `Nit` (see `project-review`).
- **Status values:**
  - `open`
  - `fixed` (YYYY-MM-DD, `<sha>`) — omit commit SHA if uncommitted
  - `wont-fix` — `<brief reason>`
  - `deferred` — `<link or reason>`

```markdown
---
date: YYYY-MM-DD
type: code-review
status: open
branch: <branch>
scope: [<module-or-area>]
related: []
---

# <Title> Code Review

- **Date:** YYYY-MM-DD
- **Reviewed at commit:** `<sha>` (`<branch>`)
- **Scope:** What was inspected and how (source reading, call-path tracing, tests/app run)
- **Not covered:** Areas deliberately skipped or unverifiable

## Status summary
One concise paragraph summarizing overall risk and resolution status, followed by the table.

| # | Finding | Category | Severity | Status |
| --- | --- | --- | --- | --- |
| 1 | ... | Correctness / Security / Perf / UX / Testing / Maintainability | High | `open` |

## 1. <Finding title>
**Location:** `path/to/file:line` · **Severity:** High · **Status:** `open`

What is wrong, the concrete execution path that reaches it, and honest reachability.

**Fix.** *(Added in place once resolved: describe what changed and which regression test covers it.)*

## Verified correct — do not "fix" these
Subtle invariants or code paths that look suspicious at first glance but are actually
correct, documented here so future contributors do not break them.
```

Keep line numbers anchored to the reviewed commit SHA and update statuses and `**Fix.**`
notes **in place** as issues are resolved.

---

## 5. ADR — `docs/adr/NNNN-<decision>.md`

Write for architectural, data-format, dependency, ABI, or cross-cutting design decisions
that are costly to reverse. Number sequentially (`0001-...`). Never delete an accepted
ADR; supersede it with a new ADR setting `Supersedes: NNNN` and update the old ADR's
status to `superseded`.

```markdown
---
date: YYYY-MM-DD
type: adr
status: accepted
branch: <branch>
scope: [<module-or-area>]
related: []
---

# ADR-NNNN: <Short decision title>

- **Date:** YYYY-MM-DD
- **Status:** Proposed | Accepted | Superseded by [ADR-MMMM](./MMMM-....md) | Deprecated

## Context
Technical or product forces, constraints, and requirements motivating this decision.

## Decision
The choice made, stated clearly and concretely.

## Alternatives considered
Brief summary of rejected options and why they were not chosen.

## Consequences
Positive outcomes, trade-offs, and maintenance obligations introduced by this decision.
```

---

## 6. Investigation — `docs/investigations/YYYY-MM-DD-<topic>.md`

Write when diagnosing a non-obvious bug, race condition, platform quirk, or soundness
failure whose root cause and ruled-out hypotheses are worth preserving.

```markdown
---
date: YYYY-MM-DD
type: investigation
status: resolved
branch: <branch>
scope: [<module-or-area>]
related: []
---

# Investigation: <concise symptom or bug title>

- **Date:** YYYY-MM-DD
- **Observed at commit:** `<sha>`
- **Fixed in commit:** `<sha>` *(or `open`)*

## 1. Symptom & Minimal Reproduction
Exact inputs, environment, and steps (or fixture/seed) that reproduce the issue.

## 2. Diagnostic trail
Hypotheses tested, evidence gathered, and dead ends ruled out.

## 3. Root cause
The exact mechanism causing the failure, citing `file:line`.

## 4. Resolution & Prevention
What fixed it, the regression test added, and any invariant or guardrail introduced.
```

---

## 7. Benchmark / Verification Report — `docs/benchmarks/YYYY-MM-DD-<topic>.md`

Write when optimizing hot paths, introducing expensive algorithms, or running large-scale
correctness/fuzz/validity suites whose baseline measurements matter for future comparison.

```markdown
---
date: YYYY-MM-DD
type: benchmark
status: recorded
branch: <branch>
scope: [<module-or-area>]
related: []
---

# Benchmark: <concise topic>

- **Date:** YYYY-MM-DD
- **Commit:** `<sha>` (`<branch>`) vs. baseline `<base-sha>`
- **Environment:** OS, CPU/GPU, toolchain version, build profile (e.g., release / debug)

## 1. Goal & Methodology
What was measured, exact commands run, sample size / dataset, and any caveats.

## 2. Results
| Metric | Baseline | After | Delta |
| --- | ---: | ---: | ---: |
| ... | ... | ... | ... |

## 3. Analysis & Takeaways
What improved, what regressed, and whether the trade-off is acceptable.
```

---

## Extending this skill

To add a new record type:
1. Define its **when to write**, **when to skip**, **path pattern**, and **status flow**
   in the catalogue table above.
2. Add a numbered section with a concise template (including YAML frontmatter).
3. Reference it from the repository's `AGENTS.md` only if the repo requires a custom
   trigger.
