# Built-in target models

| File | Shows | Triangles | Named groups |
| --- | --- | ---: | --- |
| `fish.obj` | Fish with tail, back, belly and side fins | about 1,100 | `body`, `swim_bladder`, `fins` |
| `ship.obj` | Small vessel with a wheelhouse, funnel and mast | about 600 | `hull`, `deckhouse`, `mast` |
| `diver.obj` | Swimming diver with a tank and fins | about 1,300 | `body`, `tank`, `fins` |

**Origin and license.** All three were made for this project by `tools/make_target_models.py`, without third-party
geometry. They fall under the license of the program, GPL-3.0.

**Conventions.** Meters, x forward, y port, z up, origin in the middle of the bounding box. Every part is closed and wound
counterclockwise seen from outside. Parts may run into each other: the ray tests see only the outside.

**Echo weights.** `core/config/library.py` can give a named group more or less echo power per area than the rest of the
surface. `swim_bladder` is the skin over the bladder, since the simulation knows surfaces and not organs.

**Adding a target.** Put a closed `.obj` file with these conventions here and add an entry to `core/config/library.py`. Its
name, summary and, if it has weights, its groups go into that entry. Then translate the two texts in `gui/locales`.
