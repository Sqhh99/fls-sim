---
name: project-testing
description: Plan, write, run, and honestly report tests and verification checks proportional to change risk — covering unit, integration, regression, boundary/malformed-input, and UI/end-to-end verification. Project-, stack-, and agent-agnostic; reads build/test commands from `AGENTS.md`.
---

# Project Testing & Verification

This skill standardizes how tests are designed, which checks to run for a given change,
and how verification results are reported across all languages and toolchains.

## Project-specific configuration

Read [`AGENTS.md`](../../../AGENTS.md) for:
- Build, full test-suite, and single-test invocation commands
- Static checks (layering, linting, formatting, type-checking, translation/i18n checks)
- Test organization, naming conventions, and module/plugin isolation rules
- Optional external-dataset tests, environment variables, headless/offscreen notes, and
  packaging or smoke verification commands

---

## Proportional verification strategy

Run the checks that actually exercise the risk of the change—fast and targeted for small
edits, comprehensive for high-risk or cross-cutting work:

| Change profile | Minimum expected verification |
| --- | --- |
| **Docs, comments, or agent-doc edits only** | Fast sanity checks (`git diff --check`, link/syntax/lint check if available). Skip full compilation unless build/test scripts are affected. |
| **Small, localized code fix (Tier 1)** | Targeted unit/module tests covering the changed component + any fast static check relevant to the change. |
| **Feature, cross-module refactor, UI, or build change (Tier 2)** | Full relevant test suite, static/lint/layering/i18n checks, and targeted integration or UI smoke checks. |
| **Parser, persistence, protocol, plugin/ABI, packaging, or release change (Tier 3)** | Full test suite including malformed-input/round-trip tests, integration/module-loading tests, reference-reader or contract checks, and packaging/extracted-artifact verification when applicable. |

---

## Test design principles

1. **Test observable behavior, not private internals.** Verify public contracts, return
   values, persisted outputs, and user-visible state transitions rather than brittle
   internal call sequences.
2. **Add a regression test for every bug fix.** When practical, write a test that
   reproduces the bug before the fix (or clearly fails without the fix) and passes after.
3. **Cover both valid and invalid inputs at boundaries.** For parsers, decoders,
   serializers, network/IPC handlers, and file/database loaders, test:
   - Valid baseline and round-trip cases (including precision/boundary values)
   - Truncated, malformed, oversized, wrong-type, out-of-range, and unexpected-path inputs
   - Error handling without crashes, leaks, or state corruption
4. **Respect unit vs. integration boundaries.** Keep unit tests fast, focused, and
   deterministic. Use integration and UI/end-to-end tests to verify real wiring, dynamic
   module/plugin loading, and cross-layer behavior without bypassing boundaries.
5. **Keep tests deterministic and self-contained.** Do not depend on wall-clock sleeps,
   external network access, uncommitted local datasets, or machine-specific paths. Use
   temporary directories and clean up created artifacts.
6. **Name tests after the behavior verified.** Prefer descriptive names that explain the
   expected contract (e.g., `rejectsOversizedPayloads`, `preservesPrecisionOnRoundTrip`).

---

## Honest verification reporting (non-negotiable)

1. **Never fabricate or infer a pass.** Only mark a check as passed after running it on
   the final state of the files you modified. If you edit code after running tests, re-run
   the affected checks before claiming pass.
2. **Never tick an unrun checkbox.** In PR records, work logs, or checklists, leave unrun
   items unchecked and state plainly why (e.g., docs-only change, platform unavailable,
   optional dataset not present).
3. **Report four states distinctly:**
   - **Passed** — exact command and meaningful scope/count
   - **Failed** — exact failure and whether it blocks completion
   - **Skipped** — ran, but test harness skipped it (state the reason, e.g., unset env var)
   - **Not run** — not executed in this session (state why and who should run it if needed)
4. **Never hide failures.** Do not delete failing assertions, broaden tolerances without
   justification, skip tests, or relax lint/layering gates to force a green run.
5. **Investigate flakiness honestly.** If a check fails intermittently (e.g., file locking,
   timing, environment quirk), note it transparently rather than quietly retrying and
   hiding a potential defect.
