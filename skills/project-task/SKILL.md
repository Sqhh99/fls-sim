---
name: project-task
description: Create, track, update, cancel, split, and audit long-running multi-phase task lists under `docs/tasks/` using a hybrid progress-table + grouped checkbox format with stable IDs and cross-session handoff notes. Project-, stack-, and agent-agnostic; reads repo overrides from `AGENTS.md`.
---

# Project Task

This skill manages **living, multi-phase task lists** under `docs/tasks/`. Use it for
**Tier 3 multi-PR initiatives**—large efforts spanning multiple branches or pull requests
that need a durable source of truth for what is done, what remains, what is blocked or
deferred, and what was intentionally cancelled.

## When to use vs. when to skip

Distinguish **creating** a new task list from **updating** an existing one:

- **Create a new `docs/tasks/` file** only when an initiative spans **multiple PRs** (or
  multiple independent deliverables/milestones) with phased dependencies and cross-PR
  handoff needs. Do **not** create a new task list for standalone single-PR work—even if
  that PR spans multiple sessions or is high-risk (such as a single-PR breaking ABI or
  format change; use an ADR, a work log or draft PR for handoff, and a PR record instead).
- **Update an existing active `docs/tasks/` file** whenever any change—regardless of
  whether that individual fix or PR is Tier 1, 2, or 3—completes, advances, blocks, or
  supersedes a tracked task ID, keeping statuses, evidence links, `Progress summary`
  counts, and `Next up / Handoff notes` current.
- **Skip `project-task`** for Tier 0 read-only requests and standalone single-PR or
  single-session changes that do not belong to an active `docs/tasks/` tracker.

## Relationship to `project-records`

Keep `docs/tasks/` and `docs/plans/` distinct so records never duplicate each other:

- **`docs/tasks/` (`project-task`)** — *Long-running tracker ("What & Status")*. Covers an
  epic, roadmap, or multi-PR initiative across sessions. Updated in place as work
  progresses.
- **`docs/plans/` (`project-records`)** — *Single-change technical design ("How")*. Covers
  the design, APIs, and verification steps for one specific change before editing code,
  then freezes as `completed`.

```text
docs/tasks/YYYY-MM-DD-<topic>.md   (living tracker: status, IDs, handoff, cancellations)
  ├── P1-01 [done]        ──▶ PR #3 / commit SHA (or ../work-logs/...)
  ├── P1-02 [in-progress] ──▶ ../plans/... · current branch & resume note
  ├── P1-03 [todo]        ──▶ next candidate
  └── P1-04 [cancelled]   ──▶ kept with date & reason (never silently deleted)
```

## Project-specific configuration

This skill is intentionally **project-agnostic**. Before creating or updating a task list,
check [`AGENTS.md`](../../../AGENTS.md) for:
- Verification requirements before marking a task `done`
- Any repository conventions for linking PRs, commits, or records

---

## Naming, frontmatter & structure

- **Directory:** `docs/tasks/`
- **Filename:** `YYYY-MM-DD-<topic>.md`, using the **creation date** and a short
  kebab-case slug (e.g., `2026-06-01-plugin-architecture.md`). Keep the same filename
  over the lifetime of the initiative; update `updated` in the frontmatter whenever the
  file changes.
- **Language:** Write task lists in **English**. Quote user requests or cancellation
  notes verbatim when helpful.
- **Dates:** Always use absolute dates (`2026-06-01`, never "today" or "next week").
- **Format:** **Hybrid** — YAML frontmatter + top progress summary table + `Next up /
  Handoff notes` + phase-grouped checkbox lists.

### YAML frontmatter

```yaml
---
date: YYYY-MM-DD
updated: YYYY-MM-DD
type: task-list
status: active | paused | completed | archived
scope: [<module-or-area>, ...]
related: []
---
```

---

## Stable IDs & status vocabulary

### Stable IDs
Assign every task a short, stable ID (`T-01`, `T-02`, or phase-prefixed `P1-01`, `P1-02`).
- **Never renumber or reuse IDs** when tasks are reordered, completed, or cancelled.
- When splitting a large task into smaller pieces, append a letter suffix (`P1-05a`,
  `P1-05b`) and either replace the parent with sub-items or turn the parent into a
  grouping heading.

### Status values & Markdown syntax

Use checkboxes **only** for active/completed work so native task progress counters stay
accurate, and use plain bullets with strikethrough for cancelled tasks:

| Status | Line syntax | Rules |
| --- | --- | --- |
| `todo` | `- [ ] **ID** Title — \`todo\`` | Not started. Optionally include priority (`P0`/`P1`/`P2`) and `depends: ID`. |
| `in-progress` | `- [ ] **ID** Title — \`in-progress\`` | Partially implemented or actively being worked on. **Must** include a short note stating what is done and what remains. |
| `blocked` | `- [ ] **ID** Title — \`blocked\`` | Cannot proceed until a dependency or decision resolves. **Must** state the blocker. |
| `deferred` | `- [ ] **ID** Title — \`deferred\`` | Intentionally postponed to a later milestone (not counted as active current-phase work). State why or when to revisit. |
| `done` | `- [x] **ID** Title — \`done\` (YYYY-MM-DD, <evidence>)` | Verified and complete. **Must** cite concrete evidence (PR `#N`, commit SHA, or record link). Never mark `done` if acceptance criteria are unmet. |
| `cancelled` | `- ~~**ID** Title~~ — \`cancelled\` (YYYY-MM-DD): <reason>` | No longer planned. **Never delete the entry** — keep the date and reason so future sessions do not re-propose it. |

---

## Core workflows

### 1. Create / Breakdown
When starting a Tier 3 multi-phase initiative (or converting an existing roadmap):
1. Break the work into clear phases/groups and assign stable IDs.
2. Add brief **acceptance criteria** under non-trivial tasks so "done" is unambiguous.
3. Mark dependencies (`depends: ...`) and priority where helpful.
4. Populate `## Progress summary` and `## Next up / Handoff notes`.
5. Creating or updating a task list does **not** require a separate work log.

### 2. Pick / Resume
When starting a session on an existing task list:
1. Read `## Progress summary` and `## Next up / Handoff notes` first.
2. Check for `in-progress` tasks before starting new `todo` items.
3. Recommend the highest-priority unblocked task(s) unless the user specifies an ID.

### 3. Update progress (including partial completion)
Whenever work finishes—**or stops partway through a task**:
- If completely finished and verified: mark `- [x] ... — \`done\` (YYYY-MM-DD, PR/commit/record)`.
- If only partially finished: mark `` `in-progress` `` and record exact remaining work in
  nested bullets and in `## Next up / Handoff notes` so the next session can resume cold.
- Always refresh `updated:` in frontmatter and recalculate counts in `## Progress summary`.

### 4. Cancel / Defer / Split
- **Cancel:** Convert the checkbox to `- ~~**ID** Title~~ — \`cancelled\` (YYYY-MM-DD): <reason>`. Keep it in place with its ID.
- **Defer:** Set status to `` `deferred` `` with a short rationale.
- **Split:** Break `P1-05` into `P1-05a`, `P1-05b`, ... and update the summary totals.
- **Absorb:** If another PR already satisfied a task, mark it `done` with `(YYYY-MM-DD, covered by PR #N / <sha>)`.

### 5. Audit / Sync
When asked to sync a task list against the repository (or after several PRs):
1. Inspect git history (`git log`) and actual source files—**never mark a task `done`
   from memory alone**.
2. Update newly completed items with verified commit/PR evidence and file paths.
3. Refresh counts, `updated`, and `## Next up / Handoff notes`.

### 6. Close
When every task in the file is `done`, `cancelled`, or `deferred` (none remain `todo`,
`in-progress`, or `blocked`), set frontmatter `status: completed` (or `archived`).

---

## Template — `docs/tasks/YYYY-MM-DD-<topic>.md`

```markdown
---
date: YYYY-MM-DD
updated: YYYY-MM-DD
type: task-list
status: active
scope: [<module-or-area>]
related: []
---

# Task List: <Initiative Title>

- **Created:** YYYY-MM-DD · **Last updated:** YYYY-MM-DD
- **Goal:** One or two sentences describing the overall outcome.
- **Scope / Non-goals:** Brief boundaries (optional).

## Progress summary

| Phase | Total | Done | In Progress | Todo | Blocked | Deferred | Cancelled |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Phase 1 — <Name> | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **Total** | **0** | **0** | **0** | **0** | **0** | **0** | **0** |

## Next up / Handoff notes
- **Current focus:** `<ID>` — brief summary of current state or next recommended pick.
- **Resume context:** Key branch, open question, or exact next step for the next session.

---

## Phase 1 — <Name>

- [x] **P1-01** Example completed task — `done` (YYYY-MM-DD, PR #1 / `abc1234`)
  - Implemented in `path/to/file`; linked record: [PR #1](../pull-requests/YYYY-MM-DD-example.md).
- [ ] **P1-02** Example partial task — `in-progress`
  - **Done so far:** Core module implemented.
  - **Remaining:** Wire UI controls and add localization.
  - **Acceptance:** Unit tests pass and end-to-end flow verified.
- [ ] **P1-03** Example pending task — `todo` · `depends: P1-02`
  - **Acceptance:** ...
- ~~**P1-04** Example dropped task~~ — `cancelled` (YYYY-MM-DD): Superseded by simpler approach.
```

---

## Rules

1. **Never fabricate completion.** Only mark a task `done` after verifying the code, test
   results, or git commit that actually implements it.
2. **Never delete cancelled tasks.** Preserve their ID, date, and reason.
3. **Keep counts honest.** Whenever any task status changes, update `updated:` and
   `## Progress summary` in the same edit.
4. **Stay concise.** Put deep design analysis in `docs/plans/` or `docs/adr/` and
   execution details in `docs/pull-requests/` or `docs/work-logs/`; keep `docs/tasks/`
   scannable and link out.
