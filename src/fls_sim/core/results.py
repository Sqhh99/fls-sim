"""Immutable results passed between the engine, the CLI and the GUI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass(frozen=True)
class TargetTruth:
    id: str
    name: str
    position_ned_m: list[float]
    slant_range_m: float            # at transmit time, from the array center
    range_at_reflection_m: float    # at the moment of reflection
    azimuth_deg: float              # array frame, at the moment of reflection
    elevation_deg: float
    cone_angle_deg: float           # bearing a linear array observes; sin(cone) = y / R
    radial_speed_mps: float         # closing positive
    doppler_factor: float
    image_range_m: float            # c tau / 2 at the array center
    image_cone_deg: float           # bearing where the image peak is expected
    doppler_range_shift_m: float    # matched-filter shift added to image_range_m
    doppler_loss_db: float
    target_strength_db: float
    echo_level_db: float            # RMS at the array center, dB re 1 uPa
    element_snr_db: float           # in the pulse bandwidth
    output_snr_db: float            # after matched filter and beamforming, ideal array
    occluded: bool
    in_record: bool
    delays_s: list[float] = field(repr=False, default_factory=list)     # per nominal element
    shadow_outline_ne_m: list[list[float]] = field(repr=False, default_factory=list)
    # Further loops of the same shadow: separate parts, and lit holes. A point is in shadow when an odd number of all
    # loops surround it. Empty for simple solids.
    shadow_parts_ne_m: list[list[list[float]]] = field(repr=False, default_factory=list)
    shape: str = "point"
    size_m: list[float] | None = None           # real length, width, height along the axes of the target; None for a point
    model: dict[str, Any] | None = None         # file, triangles, closed; None unless the target is a mesh

    @property
    def shadow_loops(self) -> list[np.ndarray]:
        """All loops (N, 2) of the seafloor shadow in north and east."""
        loops = [np.array(q, float) for q in (self.shadow_outline_ne_m, *self.shadow_parts_ne_m)]
        return [q for q in loops if len(q) > 2]


@dataclass(frozen=True)
class GroundTruth:
    targets: list[TargetTruth]
    sound_speed_mps: float
    absorption_db_per_km: float
    noise_density_db: float         # at f0, dB re 1 uPa^2/Hz
    range_cell_m: float
    beamwidth_deg: float            # -3 dB, unshaded, at broadside
    seafloor_cells: int
    seafloor_scatterers: int
    dead_channels: list[int]
    noisy_channels: list[int]

    def target(self, target_id: str) -> TargetTruth:
        return next(t for t in self.targets if t.id == target_id)


@dataclass(frozen=True)
class RunStats:
    backend: str
    elapsed_s: float
    peak_memory_mb: float           # highest resident memory seen during the run
    added_memory_mb: float          # increase over the start of the run
    clipped_samples: int
    paths: int                      # scatterer-element paths of the spectral kernel
    stage_s: dict[str, float] = field(default_factory=dict)
    log: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PingResult:
    adc: np.ndarray                 # (M, N) int32 codes
    volts_per_lsb: float
    iq: np.ndarray | None           # (M, N_iq) complex64, V, |iq| = passband envelope
    t0: float                       # time of sample 0 after transmit start, s
    fs: float
    fs_iq: float
    tvg_db: np.ndarray              # (N,)
    truth: GroundTruth
    stats: RunStats

    @property
    def num_elements(self) -> int:
        return self.adc.shape[0]

    @property
    def num_samples(self) -> int:
        return self.adc.shape[1]

    def volts(self, channels: Any = slice(None)) -> np.ndarray:
        return self.adc[channels] * np.float64(self.volts_per_lsb)


@dataclass(frozen=True)
class SonarImage:
    data: np.ndarray                # (ranges, beams) complex64 or its magnitude, peak pressure in uPa referred to one element
    range_m: np.ndarray
    sin_bearing: np.ndarray
    method: str = "das"
    quantity: str = "pressure"      # or "coherence", "pseudospectrum": then ``data`` is not a pressure
    elapsed_s: float = 0.0          # time of the beamformer alone

    @property
    def calibrated(self) -> bool:
        """True if the image can be read as a level."""
        return self.quantity == "pressure"

    @property
    def bearing_deg(self) -> np.ndarray:
        return np.degrees(np.arcsin(self.sin_bearing))

    def level_db(self) -> np.ndarray:
        """RMS level in dB re 1 uPa. Coherence and pseudospectra are plain dB."""
        return 20 * np.log10(np.maximum(np.abs(self.data), 1e-12)) - (10 * np.log10(2) if self.calibrated else 0.0)
