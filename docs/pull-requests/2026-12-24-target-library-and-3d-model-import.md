---
date: 2026-12-24
type: pull-request
status: ready
branch: Sqhh99/feat-target-library-3d
scope: [core/config, core/geometry, core/scene, core/export, core/verify, gui, packaging, tests]
related: [../tasks/2026-12-23-target-library-and-3d-model-import.md]
---

# PR: Built-in fish, ship and diver targets, and 3D model import

- **Date:** 2026-12-24
- **Branch:** `Sqhh99/feat-target-library-3d` → `main` (base: `d374bb3`)
- **Related records:** [task list](../tasks/2026-12-23-target-library-and-3d-model-import.md), all 17 items

## Related

"添加一个task，后续会为项目添加更多的目标可选择，比如鱼，船，蛙人，以及导入一些3d模型的功能"

## What changed

**For users**

- New target shapes `fish`, `ship` and `diver`, each with a default size and a placeholder target strength.
- New shape `mesh` for `.obj` and `.stl` files, with axis choice, three ways to set the size, and a center or bottom pivot.
- All targets can pitch and roll, not only turn.
- GUI: a **Library** menu adds built-in targets, simple solids or a model file. The form shows only fields that matter for the
  shape. A bad model file is explained below the panel and blocks Run.
- New scenario `target_library`. English, Japanese and Chinese texts and guides are updated.
- `ground_truth.json` gains `shape`, `size_m`, `model` and `shadow_parts_ne_m` per target. Existing fields keep their meaning.

**For developers**

- `Blocker` is now the interface for all solids; `Primitive` keeps the closed forms and `MeshBlocker` adds meshes.
- Ray tests use a bounding volume hierarchy with Numba and NumPy traversal that give the same answers.
- Shadows and silhouettes are lists of loops, so holes and separate parts are drawn as they are simulated.
- A new built-in target needs one `.obj` file, one entry in `core/config/library.py` and its translations.

**Fixed on the way:** engine errors such as "target T1: dimensions must be positive" were only half translated in Chinese and
Japanese, because the progress text "target {id}" matched them first.

## Design decisions

- **Formats:** own OBJ and STL readers, no new dependency. Other formats are rejected with a request to convert them.
- **Echo weights:** the catalog can weight named groups of a built-in model (swim bladder, air tank, deckhouse). This moves energy
  between regions and never changes the total. It is not part of the YAML schema or the GUI.
- **Schema version stays 1:** old files load unchanged. Files that use the new fields do not load in version 0.2.0.
- **Models:** made by `tools/make_target_models.py` for this project, without third-party geometry.

## Risks and limits

- Echoes of models are a random cloud on the visible faces with the configured total strength, not a scattering calculation.
- A model hides its own parts on the outgoing path only.
- Target strengths of the built-in targets and their weights are placeholders, not measured values.
- Exports store the path of an imported model, not a copy of it.

## Verification

Run on macOS arm64, Python 3.12, Numba backend.

- [x] Full `pytest` suite, including slow, timing and MATLAB tests: all pass, 1 skipped as before the change.
- [x] `fls-sim verify`: 26 of 26, including two new checks. Drawn and simulated shadows of the built-in models differ by 0.9% of
  the shadow area (limit 3%).
- [x] Simple solids compared with the previous code: 38 of 48 arrays are bit-identical, the rest are shadow outlines that differ by
  less than 1e-14 m.
- [x] Built-in models load from an installed wheel and from a PyInstaller build, which ran `target_library`.
- [x] Scene, 3D and imaging tabs inspected in rendered screenshots.
- [ ] Windows and Linux: not run locally, left to CI.
- [ ] PyTorch/CUDA backend: not run, no such device here.

`benchmarks/bench_meshes.py`, 200,000 rays:

| Triangles | Numba, ns per ray | NumPy, ns per ray | Preview |
| ---: | ---: | ---: | ---: |
| 990 | 197 | 1,366 | 22 ms |
| 4,970 | 296 | 3,881 | 73 ms |
| 49,950 | 791 | 6,834 | 577 ms |

The 3D view takes about 21 ms per frame at 1500 x 950 with all four targets of `target_library`.

## AI assistance

Written with Claude Code; the checks above were run by it.
