"""Catalog of built-in targets.

To add one, put a closed ``.obj`` model (x forward, z up) into ``core/geometry/models`` and an entry here. The
configuration, the engine and the target list of the interface pick it up from this table.

Target strengths are placeholders of a realistic size, not calibrated values.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class LibraryTarget:
    key: str                                    # value of ``shape`` in a configuration
    name: str                                   # shown in the interface
    model: str                                  # file in core/geometry/models
    dimensions_m: tuple[float, float, float]    # length, width, height
    target_strength_db: float
    summary: str
    echo_model: str = "highlights"
    # Echo power per area of named groups of the model, relative to the rest of the surface. The total stays at the
    # configured target strength; the weights only move energy between regions.
    weights: dict[str, float] = field(default_factory=dict)

    def defaults(self) -> dict:
        """Configuration fields that a target of this type starts with."""
        return {"dimensions_m": self.dimensions_m, "target_strength_db": self.target_strength_db,
                "echo_model": self.echo_model}


LIBRARY: dict[str, LibraryTarget] = {t.key: t for t in (
    LibraryTarget("fish", "Fish", "fish.obj", (0.6, 0.1, 0.2), -32.0,
                  "Single fish. The flank over the swim bladder returns most of the echo.", weights={"swim_bladder": 8.0}),
    LibraryTarget("ship", "Ship", "ship.obj", (12.0, 3.6, 4.5), 10.0,
                  "Small vessel with a wheelhouse and a mast, afloat or as a wreck on the seafloor.",
                  weights={"deckhouse": 0.6}),
    LibraryTarget("diver", "Diver", "diver.obj", (2.2, 0.7, 0.55), -20.0,
                  "Swimming diver with a steel air tank, which returns most of the echo.", weights={"tank": 8.0}),
)}
