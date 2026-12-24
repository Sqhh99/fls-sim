---
date: 2026-12-23
updated: 2026-12-24
type: task-list
status: completed
scope: [core/config, core/geometry, core/scene, core/export, gui, packaging, tests]
related: [../pull-requests/2026-12-24-target-library-and-3d-model-import.md]
---

# Task List: Target Library (Fish, Ship, Diver) & 3D Model Import

- **Created:** 2026-12-23 · **Last updated:** 2026-12-24
- **Goal:** Expand `fls-sim` beyond basic geometric primitives (`point`, `sphere`, `box`, `cylinder`) to support selectable built-in acoustic target types (e.g., fish, ship/boat, diver/frogman) and user-imported 3D mesh models for highlight scattering, occlusion/shadows, and 2D/3D scene preview.
- **Originating request:** "添加一个task，后续会为项目添加更多的目标可选择，比如鱼，船，蛙人，以及导入一些3d模型的功能"
- **Scope / Non-goals:**
  - *In scope:* Config schema extension, unified mesh/primitive geometry & BVH raycasting, built-in target asset library, external 3D mesh import, 2D/3D preview & GUI editor integration, localization, packaging, and verification tests.
  - *Non-goals (for this initiative):* Full finite-element/BEM acoustic scattering solvers, skeletal animation within a single ping, or hardware-accelerated OpenGL rewrites of `scene3d.py`.

## Progress summary

| Phase | Total | Done | In Progress | Todo | Blocked | Deferred | Cancelled |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Phase 1 — Schema, Geometry & Mesh Raycasting | 4 | 4 | 0 | 0 | 0 | 0 | 0 |
| Phase 2 — 3D Model Import Pipeline | 3 | 3 | 0 | 0 | 0 | 0 | 0 |
| Phase 3 — Built-in Target Library | 3 | 3 | 0 | 0 | 0 | 0 | 0 |
| Phase 4 — Preview, 3D View & GUI Integration | 4 | 4 | 0 | 0 | 0 | 0 | 0 |
| Phase 5 — Presets, Verification & Tests | 3 | 3 | 0 | 0 | 0 | 0 | 0 |
| **Total** | **17** | **17** | **0** | **0** | **0** | **0** | **0** |

## Next up / Handoff notes
- **Current focus:** none, all tasks are done. See the [PR record](../pull-requests/2026-12-24-target-library-and-3d-model-import.md).
- **Decisions (confirmed 2026-12-24):** (1) own `.obj` and `.stl` readers without a new dependency; other formats are rejected with a
  request to convert. (2) Built-in models may weight the echo of named regions internally; this is not in the YAML schema or the GUI.

---

## Phase 1 — Schema, Geometry & Mesh Raycasting

- [x] **P1-01** Extend `TargetConfig` for built-in target types, 3D orientation, and mesh references — `done` (2026-12-24, `4935555`) · `P0`
  - Update `src/fls_sim/core/config/models.py` to support built-in target kinds/presets (e.g., `fish`, `ship`, `diver`) and `mesh` targets (file path, scale/size mode, axis convention, roll/pitch/heading orientation).
  - **Acceptance:** Existing configs in `configs/` validate unchanged; invalid mesh/preset combinations fail with clear Pydantic validation errors.
- [x] **P1-02** Refactor `Blocker` into a unified target geometry abstraction — `done` (2026-12-24, `4935555`) · `P0` · `depends: P1-01`
  - Generalize `src/fls_sim/core/geometry/occlusion.py` so analytic primitives (`sphere`, `box`, `cylinder`) and triangle-mesh targets share one interface for `blocks()`, `lit_surface()`, `skeleton()` / 2D outlines, and `mesh()`.
  - **Acceptance:** Analytic primitive behavior and outputs remain bit-for-bit/numerically equivalent to existing tests.
- [x] **P1-03** Implement BVH-accelerated ray-triangle intersection and mesh occlusion — `done` (2026-12-24, `4935555`) · `P0` · `depends: P1-02`
  - Add fast ray-mesh occlusion (AABB/BVH + Möller–Trumbore) with NumPy and optional Numba acceleration so seafloor shadow casting, inter-target occlusion, and non-convex self-occlusion stay interactive.
  - **Acceptance:** Ray-blocking tests on convex and non-convex meshes match brute-force reference; seafloor shadow generation for a ~5k-triangle mesh completes within interactive preview budget.
- [x] **P1-04** Support area-weighted lit-surface highlight sampling on meshes with TS conservation — `done` (2026-12-24, `4935555`) · `P0` · `depends: P1-03`
  - Update `src/fls_sim/core/scene/targets.py` to sample highlights proportionally to triangle area and incidence angle on lit faces, filtering self-occluded triangles on non-convex meshes while preserving total configured `target_strength_db`.
  - **Acceptance:** Summed mean-square highlight amplitude equals `10**(TS/10)` across arbitrary meshes and viewing angles; deterministic under fixed RNG seed.

---

## Phase 2 — 3D Model Import Pipeline

- [x] **P2-01** Implement 3D model loader for common mesh formats — `done` (2026-12-24, `4935555`) · `P0` · `depends: P1-02`
  - Support importing `.obj` and `.stl` (binary & ASCII), and evaluate `.ply` / `.glb` support; reject malformed, empty, or non-triangularizable files gracefully with actionable errors.
  - **Acceptance:** Loader parses multi-format sample meshes into clean `(V, 3)` vertices, `(F, 3)` triangle indices, and outward face normals; malformed inputs raise descriptive errors without crashing GUI or CLI.
- [x] **P2-02** Add mesh normalization, unit scaling, axis mapping, and preview LOD decimation — `done` (2026-12-24, `4935555`) · `P1` · `depends: P2-01`
  - Normalize imported meshes to local array-compatible frame (centered/bottom-aligned pivot, configurable up/forward axis conversion, target length or uniform scale) and generate a low-poly preview mesh for `scene3d.py` software `QPainter` rendering.
  - **Acceptance:** High-poly imported meshes (e.g., 50k+ faces) load cleanly, align accurately to configured dimensions/heading, and render smoothly in the 3D scene tab.
- [x] **P2-03** Support portable mesh references in YAML config I/O and export metadata — `done` (2026-12-24, `4935555`) · `P1` · `depends: P2-01`
  - Resolve relative mesh paths consistently against the YAML config file directory in `src/fls_sim/core/config/io.py`, and record target model/preset metadata in `ground_truth.json` (`src/fls_sim/core/export/files.py`).
  - **Acceptance:** Config save/reload round-trips cleanly across working directories; `ground_truth.json` includes target type/model metadata without breaking existing readers.

---

## Phase 3 — Built-in Target Library

- [x] **P3-01** Create extensible built-in target catalog with acoustic defaults — `done` (2026-12-24, `4935555`) · `P0` · `depends: P1-01`
  - Define a registry/catalog of built-in target types (starting with `fish`, `ship` / boat, `diver` / frogman) carrying default physical dimensions, realistic placeholder `target_strength_db`, default `echo_model: highlights`, and metadata.
  - **Acceptance:** Adding a new built-in target requires registering one asset + catalog entry without modifying core engine or GUI form plumbing.
- [x] **P3-02** Bundle lightweight 3D meshes for fish, ship/boat, and diver/frogman — `done` (2026-12-24, `4935555`) · `P0` · `depends: P2-01, P3-01`
  - Author or curate clean, license-compatible (GPLv3-compatible), watertight low-to-medium-poly meshes for fish, surface/sunken ship/boat, and diver/frogman; optionally support per-part reflectivity weights (e.g., swim bladder, scuba tank, hull) if validated in design.
  - **Acceptance:** All bundled models have verified outward normals, realistic aspect ratios, recognizable 2D/3D silhouettes, and documented asset licenses/provenance.
- [x] **P3-03** Package bundled target assets in wheel and PyInstaller distributions — `done` (2026-12-24, `4935555`) · `P1` · `depends: P3-02`
  - Register asset files in `pyproject.toml` (`package-data`) and `packaging/fls-sim.spec` so both editable installs and frozen desktop executables locate built-in models reliably.
  - **Acceptance:** Built-in targets load cleanly from an installed package and from a PyInstaller bundle without relying on the source tree path.

---

## Phase 4 — Preview, 3D View & GUI Integration

- [x] **P4-01** Render mesh targets, 2D silhouettes, and mesh shadows in preview and 3D view — `done` (2026-12-24, `4935555`) · `P0` · `depends: P1-03, P2-02`
  - Update `src/fls_sim/core/scene/preview.py`, `src/fls_sim/gui/views/scene.py`, and `src/fls_sim/gui/views/scene3d.py` to compute/display 2D footprint & side profiles, exact ray-tested shadows, and shaded LOD faces for mesh and built-in targets.
  - **Acceptance:** Drawn seafloor shadow matches simulated reverberation shadow; 3D view stays responsive during camera orbit with multiple mesh targets in scene.
- [x] **P4-02** Upgrade `TargetPanel` with target-type picker and 3D model import dialog — `done` (2026-12-24, `4935555`) · `P0` · `depends: P3-01, P4-01`
  - Enhance `src/fls_sim/gui/panels/targets.py` and `editors.py` so users can add targets from the built-in library (fish, ship, diver, primitives) or pick a local 3D model file via file dialog, with clear error feedback on bad files.
  - **Acceptance:** Users can add a fish, ship, diver, or imported 3D model purely through the GUI, adjust pose/scale/TS, and run imaging without manual YAML edits.
- [x] **P4-03** Add conditional field visibility in the target editor form — `done` (2026-12-24, `4935555`) · `P1` · `depends: P4-02`
  - Update `src/fls_sim/gui/panels/form.py` / `targets.py` so irrelevant parameters (e.g., `cylinder_axis` for non-cylinders, mesh file/axis fields for primitives) are hidden or disabled dynamically based on the selected target shape/type.
  - **Acceptance:** Switching between `point`, primitive, built-in target, and imported `mesh` updates form controls cleanly without losing shared parameters (position, velocity, TS).
- [x] **P4-04** Update EN / ZH / JA localization and GUI documentation — `done` (2026-12-24, `4935555`) · `P1` · `depends: P4-02`
  - Add translations for all new target types, mesh import controls, tooltips, and error messages in `src/fls_sim/gui/locales/zh.py` and `ja.py`, and update `docs/gui_guide*.md`.
  - **Acceptance:** `tests/test_i18n.py` passes with zero missing keys across EN, ZH, and JA.

---

## Phase 5 — Presets, Verification & Tests

- [x] **P5-01** Add demo scene preset(s) showcasing built-in targets and shadows — `done` (2026-12-24, `4935555`) · `P2` · `depends: P3-02, P4-01`
  - Add at least one runnable scenario config in `configs/` (and register in `src/fls_sim/core/config/presets.py`) featuring fish, ship/boat, and diver/frogman targets with seafloor reverberation and shadows.
  - **Acceptance:** Scenario runs end-to-end via both `fls-sim run ... --image` and `fls-sim-gui` with visually distinct target echoes and shadows.
- [x] **P5-02** Add verification checks and benchmarks for mesh targets — `done` (2026-12-24, `4935555`) · `P1` · `depends: P1-04, P3-02`
  - Extend `src/fls_sim/core/verify/` and `benchmarks/` to verify TS conservation for mesh highlights, agreement between preview shadow and simulated echo shadow, and mesh raycasting throughput.
  - **Acceptance:** `fls-sim verify` passes all existing and new checks without regressions.
- [x] **P5-03** Add comprehensive unit and GUI regression tests — `done` (2026-12-24, `4935555`) · `P0` · `depends: P2-03, P4-04`
  - Cover config validation & YAML round-trip, mesh loading/normalization errors, BVH occlusion vs. brute-force reference, highlight TS conservation, built-in catalog loading, GUI target panel interactions, i18n completeness, and `test_layering.py`.
  - **Acceptance:** Full `pytest` suite passes cleanly across CPU backends.
