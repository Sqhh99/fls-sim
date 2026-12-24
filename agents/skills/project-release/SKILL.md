---
name: project-release
description: Prepare, draft, verify, and publish versioned releases using Stable and optional Preview channels, concise user-facing release notes archived under `docs/releases/vX.Y.Z.md`, version-manifest validation, and folded full changelogs. Project-, stack-, and agent-agnostic; reads repo overrides from `AGENTS.md`.
---

# Project Release

This skill standardizes **how releases are prepared and how release notes are written**.
It separates **Stable** user-facing releases from optional **Preview** maintainer test
builds, archives curated release notes under `docs/releases/`, and pairs with CI to
publish consistent releases.

## Relationship to other skills

- **`project-task` (`docs/tasks/`)** — Long-running initiative tracker across sessions and PRs.
- **`project-records` (`docs/pull-requests/`, `docs/code-reviews/`, ...)** — Engineering
  records for individual changes, PRs, and release-readiness audits.
- **`project-release` (`docs/releases/`)** — Curated user-facing release notes for each
  shipped Stable version (`vX.Y.Z`), summarizing the range since the previous Stable tag.

## Project-specific configuration

This skill is intentionally **project-agnostic**. Before preparing a release, inspect
[`AGENTS.md`](../../../AGENTS.md) and the repository's release workflow (for example,
`.github/workflows/release.yml`) for:
- Default/release branch name and canonical remote (commonly `main` and `origin`, unless
  configured otherwise)
- Enabled release channels and dispatch inputs (e.g., `stable` only, or `stable` + a
  preview/prerelease workflow input)
- Version manifest file(s) that must match `X.Y.Z` on Stable releases (e.g.,
  `CMakeLists.txt`, `Cargo.toml`, `package.json`, `pyproject.toml`, `vcpkg.json`)
- Mandatory verification and packaging commands to run before cutting a Stable release
- How the release workflow handles release notes (whether CI reads `docs/releases/vX.Y.Z.md`
  automatically or auto-generates notes that a maintainer replaces/augments with the
  curated notes) and any CI-injected sections (such as a `## Downloads` table)

---

## Release channels

### 1. Stable (`stable`)
- **Audience:** End users.
- **Source:** The repository's default or configured release branch (e.g., `main`) only—
  tag only a verified commit on that branch, never an unmerged feature branch.
- **Tag format:** Strict semantic version `vX.Y.Z` (e.g., `v0.2.0`).
- **Version check:** Every version manifest listed in `AGENTS.md` **must** match `X.Y.Z`
  on the tagged commit before tagging or dispatching Stable.
- **Release state:** Public release marked `Latest`.
- **Comparison range:** Previous Stable tag `vA.B.C` strictly lower than `vX.Y.Z`
  (ignores prerelease/preview tags).
- **Notes source:** `docs/releases/vX.Y.Z.md` is the curated user-facing archive (strip
  YAML frontmatter when publishing). Check the release workflow to see whether CI consumes
  this file automatically or creates auto-generated notes; if CI auto-generates notes,
  replace or prepend the hosted release body with the curated notes from
  `docs/releases/vX.Y.Z.md` (keeping any generated full changelog folded inside
  `<details><summary>Full changelog</summary>` if desired).

### 2. Preview (`preview`, when configured in CI)
- **Audience:** Maintainers verifying packaging, installers, icons, signing, or smoke tests.
- **Source:** Any branch via the repository's configured manual workflow dispatch/inputs
  for preview builds (for example, `channel=preview`).
- **Tag / version format:** Auto-generated prerelease identifier (e.g.,
  `v<next>-preview.<YYYYMMDD>.<run_number>`). Does **not** require bumping version
  manifests on the branch.
- **Release state:** **Always a Draft release.** Never publish a preview draft, never mark
  it `Latest`, and never push a test `vX.Y.Z` tag.
- **Notes source:** Fixed maintainer-only warning banner plus branch, commit SHA, and
  workflow run link. Never generates a branch changelog.
- **Cleanup:** Delete the draft release once verification is complete.

### Optional channel extensions
Do not invent additional channels (such as `nightly` or public `vX.Y.Z-rc.N`) unless
`AGENTS.md` and the repository's CI workflow explicitly enable them.

---

## Release notes editorial standard (Stable)

Write user-facing release notes in **English** (unless `AGENTS.md` specifies otherwise).
Keep `docs/releases/vX.Y.Z.md` focused on parts 1–3 below; leave Downloads and Full
Changelog blocks to CI or the release publication step when configured.

### Structure

```markdown
---
date: YYYY-MM-DD
version: vX.Y.Z
channel: stable
previous_tag: vA.B.C
status: draft
related: []
---

**vX.Y.Z** · <N> changes from <M> contributors

- **Short feature name.** One sentence of at most 20 words describing what the user can do.
- **Another capability (beta).** One sentence focused on the shipped user outcome.

### Plus <K> more bug fixes and performance improvements.
```

### Section-by-section rules

1. **Header line**
   - Format: `**vX.Y.Z** · <N> changes from <M> contributors` (singularize `1 change`,
     `1 contributor` accurately).
   - **No date in the header:** Release pages and in-app updaters already display the
     publication timestamp.
   - **Count mechanically from git history** over `<previous_tag>..HEAD` (excluding bots
     and deduplicating authors across git names / hosting logins). Never estimate.

2. **Highlights (0 to 7 bullets)**
   - **Strict inclusion bar:** Give a change its own bullet **only** when it lets users do
     something they could not do before, removes a real limitation hit in normal use, or
     cuts meaningful steps or wait time from a common task. Judge the user outcome, not
     the commit prefix or diff size.
   - **Lead with new capabilities.** Give a bug fix its own bullet only when it fixes lost
     work or unblocks a core user workflow. Leave routine fixes, cosmetic polish, internal
     refactors, docs, tests, CI, and dependency bumps out of the highlight bullets.
   - **Ceiling, not a quota:** Seven bullets is the hard maximum. Stop as soon as
     qualifying changes run out—0 to 4 bullets is completely normal for a focused release.
   - **Formatting:** `- **Short feature name.** One sentence of at most 20 words.`
     - Plain text label ending with a period inside `**...**`.
     - Describe what the user can do or what now works in the final shipped state.
     - Use product terms users see in the app or CLI; omit internal module, file, or
       implementation details.
     - Mark experimental or opt-in beta features with `(beta)` in the label.
     - Group multiple commits delivering the same user outcome into one bullet.
     - **Forbidden in highlights:** extra headings, intro prose, hype words, PR numbers,
       example prompts, or em dashes (`—`).

3. **Remaining fixes & performance count**
   - Count commits in `<previous_tag>..HEAD` **not covered** by any highlight bullet whose
     subject indicates a bug fix (`fix`) or performance improvement (`perf`).
   - Format:
     - Both `fix` and `perf` present: `### Plus <K> more bug fixes and performance improvements.`
     - Only `fix` present: `### Plus <K> more bug fix.` / `### Plus <K> more bug fixes.`
     - Only `perf` present: `### Plus <K> more performance improvement.` / `### Plus <K> more performance improvements.`
     - If there are **0 highlights** and `<K> > 0`, use bold instead of a heading:
       `**<K> bug fixes and performance improvements.**` (matching singular/plural).
     - Omit this line if `<K> == 0`.

4. **CI-injected or appended sections (do not hand-write into `docs/releases/vX.Y.Z.md`)**
   - **Downloads / Install section** (when configured): placed after curated notes and
     before `<details>`.
   - **Full changelog:** generated from `previous_tag` to `HEAD` and wrapped inside:
     ```markdown
     <details>
     <summary>Full changelog</summary>

     ...

     </details>
     ```

---

## Upstream commit & PR discipline

Good release notes depend on clean commit subjects:
- Prefer **Conventional Commit** titles describing the outcome (`feat(scope): ...`,
  `fix(scope): ...`, `perf(scope): ...`, `refactor(scope): ...`, `docs: ...`, `test: ...`,
  `chore: ...`, `ci: ...`).
- When commit titles are ambiguous, inspect the actual commits and PR descriptions over
  `<previous_tag>..HEAD` before classifying highlights vs. remaining fixes.

---

## Core workflows

### 1. Prepare a Stable release
1. **Check workspace state:** Verify you are on the repository's default or configured
   release branch (e.g., `main`), synced with the canonical remote (e.g., `origin`), with
   no unintended local changes.
2. **Determine range:** Find the highest previous Stable tag `vA.B.C` (`git tag --list`)
   and inspect every commit in `<previous_tag>..HEAD`:
   ```sh
   git log --reverse --format="%h%x09%an%x09%s" <previous_tag>..HEAD
   ```
3. **Bump version:** Update every version manifest named in `AGENTS.md` (and lockfile if
   affected) to `X.Y.Z`.
4. **Draft `docs/releases/vX.Y.Z.md` & sync task lists (if applicable):**
   - Compute exact commit and contributor counts from `<previous_tag>..HEAD`.
   - Select 0–7 qualifying highlights following the editorial standard above.
   - Compute the exact uncovered `fix`/`perf` remainder count.
   - Set frontmatter `status: draft` until ready to publish (or `published` in the final
     release prep commit right before tagging).
   - Update any matching entries in `docs/tasks/` shipping in this release.
5. **Run final verification gates:** Execute the build, test, static, and packaging checks
   defined in `AGENTS.md` (`project-testing`) **on the bumped `X.Y.Z` tree** so binaries,
   version metadata, lockfiles, and packaged artifacts are verified at the release version.
   Do not skip or fake any check; if any code, manifest, or packaging file changes later
   (for example, after review), re-run the affected gates before tagging.
6. **Review with the user:** Show the version bump diff, exact commit/contributor counts,
   final verification results from the bumped tree, and drafted `docs/releases/vX.Y.Z.md`.
   **Wait for explicit user approval** before committing, tagging, or pushing.
7. **Publish:**
   - Commit the release prep (`chore(release): prepare vX.Y.Z`) and land it on the
     default/release branch (push directly, or merge via PR if branch protection requires
     it).
   - Fetch and check out the **merged commit on the default/release branch** (confirming
     required CI checks passed on that exact commit and its version manifests match
     `X.Y.Z`)—never tag an unmerged prep branch or stale local commit.
   - Create and push an annotated tag on that verified commit
     (`git tag -a vX.Y.Z -m "Release vX.Y.Z" && git push <remote> vX.Y.Z`) or trigger the
     configured release workflow.
   - Confirm CI succeeds, all expected assets are attached, and the published release body
     reflects `docs/releases/vX.Y.Z.md` (updating the hosted release notes manually if CI
     only runs auto-generated notes).

### 2. Trigger a Preview build (when supported by CI)
1. Ensure the branch being tested is pushed to the configured remote (e.g., `origin`).
2. Dispatch the repository's release workflow on that branch using its configured preview
   input/parameters (for example, `channel=preview`).
3. Inspect the resulting **Draft** release, verify artifacts, and delete the draft once done.

---

## Rules

1. **Never fabricate counts or checks.** Commit counts, contributor counts, remaining
   fix/perf counts, and verification results must come from real git history and real
   command runs.
2. **Never publish a Preview draft or push a test `vX.Y.Z` tag.**
3. **Never tag a Stable release with mismatched version manifests.**
4. **Always get explicit user confirmation** before pushing tags or publishing a Stable
   release.
5. **Keep `docs/releases/vX.Y.Z.md` concise and user-facing.** Deep engineering details
   belong in `docs/pull-requests/`, `docs/work-logs/`, or `docs/code-reviews/`.
