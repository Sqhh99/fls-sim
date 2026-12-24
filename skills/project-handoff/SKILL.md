---
name: project-handoff
description: Hand off in-flight work or resume after a session interruption or agent switch without losing context, misjudging progress, or overwriting unrelated changes. Lightweight and on-demand; reuses existing records or brief chat notes instead of creating extra files. Project-, stack-, and agent-agnostic; reads repo rules from `AGENTS.md`.
---

# Project Handoff

This skill keeps cross-session and cross-agent transitions accurate without adding
paperwork. Use it when pausing unfinished work, switching agents, or picking up an
existing branch or workspace.

## When to use vs. when to skip

- **Use `project-handoff`** when work pauses partway through, moves to another agent or
  session, or resumes in a workspace with prior edits or notes.
- **Skip `project-handoff`** for ordinary single-session tasks that finish cleanly,
  read-only questions, or routine work with no handoff or resumption.

## Where handoff lives (no extra files)

- **Reuse an existing anchor first:** If the work already has an active `docs/tasks/`
  tracker (`Next up / Handoff notes`), a draft PR record, or an existing `docs/work-logs/`
  file, update that record in place.
- **Otherwise use chat:** Write a short handoff note directly in chat or the handoff
  message.
- **Never** create a new handoff-only file or copy the same summary into multiple records.

---

## 1. Handing off (outgoing)

Include only the details that matter for the current state—do not treat this as a rigid
form or pad empty sections:

- **Goal & constraints:** Intended outcome and any explicit scope limits or non-goals.
- **Actual progress & workspace state:** Current branch and `HEAD` commit, what is
  finished vs. still in flight, and whether the working tree is clean or dirty.
- **Uncommitted / untracked files & ownership:** List dirty or untracked paths that belong
  to this task, and explicitly call out any pre-existing user or parallel changes that
  must be preserved untouched.
- **Key decisions:** Non-obvious design choices, dead ends ruled out, or user decisions
  already confirmed so the next session does not re-litigate them.
- **Verification status:** Exact checks run (passed, failed, or skipped) and what was
  **not** run and why—never imply unrun checks passed.
- **Blockers & next step:** Open questions, external dependencies, and the concrete next
  action to resume from.

---

## 2. Picking up / resuming (incoming)

Treat prior chat, handoff notes, and task trackers as starting context—**verify live
workspace reality before editing**:

1. **Inspect current state first.** Check the active branch, recent commits, working-tree
   status, and uncommitted diffs (`git status`, `git diff`, recent `git log`) before
   acting on prior claims.
2. **Distinguish stale notes from reality.** If commits were merged, files were edited,
   or requirements shifted since the handoff was written, trust the live codebase and
   explicitly note any mismatch before proceeding.
3. **Protect existing changes and ownership.** Separate your task's edits from pre-existing
   uncommitted or untracked changes belonging to the user or another agent. Never revert,
   overwrite, or fold unrelated dirty files into your changes; ask if ownership is unclear.
4. **Do not inherit stale verification.** Re-verify affected checks whenever code or state
   changed after the last reported run, and check [`AGENTS.md`](../../../AGENTS.md) for
   repository-specific test or environment rules.
5. **Continue without duplicating records.** Resume from the verified state and update an
   existing anchor only when progress meaningfully changes.
