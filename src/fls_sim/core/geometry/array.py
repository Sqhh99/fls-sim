"""Receive array geometry and directivity."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..config.models import ArrayConfig, ElementPatternConfig, TransmitterConfig

PATTERN_CODES = {"omni": 0, "cosine": 1, "piston": 2}


@dataclass(frozen=True)
class ReceiveArray:
    positions_a: np.ndarray        # (M, 3) nominal positions, array frame, m
    pattern: ElementPatternConfig

    @property
    def num_elements(self) -> int:
        return self.positions_a.shape[0]

    @property
    def aperture_m(self) -> float:
        """Extent along the array axis."""
        return float(np.ptp(self.positions_a[:, 1])) if self.num_elements > 1 else 0.0

    @property
    def mean_spacing_m(self) -> float:
        m = self.num_elements
        return self.aperture_m / (m - 1) if m > 1 else 0.0

    @classmethod
    def from_config(cls, cfg: ArrayConfig, wavelength_m: float) -> "ReceiveArray":
        if cfg.kind == "table":
            pos = load_element_table(cfg.table_csv)
        else:
            d = cfg.spacing_m if cfg.spacing_m is not None else wavelength_m / 2
            pos = np.zeros((cfg.num_elements, 3))
            pos[:, 1] = (np.arange(cfg.num_elements) - (cfg.num_elements - 1) / 2) * d
        return cls(pos, cfg.pattern)


def load_element_table(path: str | Path) -> np.ndarray:
    """Read x, y, z per element from CSV. A header row and comment lines starting with # are allowed."""
    rows = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), start=1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        cells = [c for c in line.replace(";", ",").replace("\t", ",").split(",") if c.strip()]
        try:
            rows.append([float(c) for c in cells])
        except ValueError:
            if rows:
                raise ValueError(f"{path}, line {n}: not a number") from None
            continue  # header
        if len(rows[-1]) != 3:
            raise ValueError(f"{path}, line {n}: expected 3 values, found {len(rows[-1])}")
    if not rows:
        raise ValueError(f"{path}: no element coordinates found")
    return np.asarray(rows, float)


def element_gain(pattern: ElementPatternConfig, cos_look, sin_axis, wavelength_m: float) -> np.ndarray:
    """Amplitude gain for a direction with cosines ``cos_look`` (look axis) and ``sin_axis`` (array axis)."""
    if pattern.kind == "omni":
        return np.ones(np.broadcast(cos_look, sin_axis).shape)
    if pattern.kind == "cosine":
        return np.maximum(cos_look, 0.0) ** pattern.exponent
    return np.where(np.asarray(cos_look) > 0, np.sinc(pattern.width_m / wavelength_m * np.asarray(sin_axis)), 0.0)


def transmit_gain(tx: TransmitterConfig, dirs_a: np.ndarray) -> np.ndarray:
    """Amplitude gain of the projector for unit vectors in the array frame, 1 on the beam axis."""
    g = np.ones(dirs_a.shape[0])
    if tx.horizontal_sector_deg is not None:
        az = np.abs(np.degrees(np.arctan2(dirs_a[:, 1], dirs_a[:, 0])))
        half, roll = tx.horizontal_sector_deg / 2, tx.horizontal_rolloff_deg
        # Power falls as a raised cosine and passes -3 dB at the sector edge.
        x = np.clip((az - half) / roll + 0.5, 0.0, 1.0)
        g = g * np.cos(np.pi / 2 * x)
    if tx.vertical_beamwidth_deg is not None:
        el = np.degrees(np.arcsin(np.clip(dirs_a[:, 2], -1, 1))) - tx.vertical_tilt_deg
        g = g * np.exp(-0.5 * np.log(2) * (2 * el / tx.vertical_beamwidth_deg) ** 2)
    return g
