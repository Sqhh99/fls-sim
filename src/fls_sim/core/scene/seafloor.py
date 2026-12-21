"""Seafloor reverberation as a stream of random scatterers.

The flat seafloor is divided into cells of c/(2B) in slant range and lambda/(M d) in sine of
azimuth. Every cell holds the configured number of scatterers at random positions, and each
scatterer carries the Lambert backscatter of its share of the area. All elements see the same
scatterers, so the element-to-element coherence follows from geometry alone.
"""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np

from ..config.models import ReverberationConfig
from ..geometry.occlusion import Blocker
from ..geometry.paths import solve_paths
from ..kernels.base import ALL_VISIBLE, NUM_SUBARRAYS, ScattererBatch
from ..physics.sonar_equation import db_to_pow, lambert_backscatter


def ring_layout(cfg: ReverberationConfig, altitude_m: float, range_cell_m: float, sine_cell: float,
                record_range_m: float, pulse_m: float) -> tuple[float, int, int]:
    """First slant range, number of range rings and number of azimuth cells.

    When the seafloor reaches the end of the record it continues for one pulse length, because echoes
    that begin just before the record ends still fill its last samples.
    """
    r0 = max(cfg.min_range_m, altitude_m * (1 + 1e-9))
    r1 = cfg.max_range_m
    if r1 >= record_range_m - 1e-9:
        r1 = record_range_m + pulse_m
    rings = max(0, int(np.ceil((r1 - r0) / range_cell_m - 1e-9)))
    half = np.sin(np.radians(cfg.sector_deg / 2))
    return r0, rings, max(1, int(np.ceil(2 * half / sine_cell - 1e-9)))


class Seafloor:
    def __init__(self, cfg: ReverberationConfig, *, seed: int, c: float, range_cell_m: float, sine_cell: float,
                 record_range_m: float, pulse_m: float,
                 tx_w: np.ndarray, look_azimuth_rad: float, seafloor_z: float, blockers: list[Blocker],
                 rx_w: np.ndarray, subarray: np.ndarray):
        self.cfg, self.seed, self.c = cfg, seed, c
        self.dr = range_cell_m
        self.tx_w, self.az0, self.z = np.asarray(tx_w, float), look_azimuth_rad, seafloor_z
        self.altitude = seafloor_z - self.tx_w[2]
        if self.altitude <= 0:
            raise ValueError("the projector must be above the seafloor")
        self.r0, self.num_rings, self.num_az = ring_layout(cfg, self.altitude, self.dr, sine_cell, record_range_m, pulse_m)
        half = np.sin(np.radians(cfg.sector_deg / 2))
        self.u0, self.du = -half, 2 * half / self.num_az
        self.per_cell = cfg.scatterers_per_cell
        self.blockers = blockers if cfg.shadow_mode != "off" else []
        self.sub_centers = np.stack([rx_w[subarray == s].mean(axis=0) for s in range(NUM_SUBARRAYS)
                                     if np.any(subarray == s)]) if cfg.shadow_mode == "two_way" else None
        self.sub_ids = [s for s in range(NUM_SUBARRAYS) if np.any(subarray == s)]
        self._texture = self._make_texture() if cfg.statistics == "k" else None

    @property
    def num_cells(self) -> int:
        return self.num_rings * self.num_az

    @property
    def num_scatterers(self) -> int:
        return self.num_cells * self.per_cell

    def _make_texture(self) -> np.ndarray:
        cfg = self.cfg
        nr = int(np.ceil(self.num_rings * self.dr / cfg.k_patch_range_m)) + 1
        nu = int(np.ceil(self.num_az * self.du / cfg.k_patch_sin)) + 1
        rng = np.random.default_rng([self.seed, 77])
        return rng.gamma(cfg.k_shape, 1.0 / cfg.k_shape, size=(nr, nu))

    def positions(self, r: np.ndarray, u: np.ndarray) -> np.ndarray:
        """World position of seafloor points at slant range r and sine of azimuth u."""
        g = np.sqrt(np.maximum(r * r - self.altitude**2, 0.0))
        az = self.az0 + np.arcsin(u)
        return np.stack([self.tx_w[0] + g * np.cos(az), self.tx_w[1] + g * np.sin(az), np.full_like(g, self.z)], 1)

    def mean_power(self, r: np.ndarray, u: np.ndarray, area: np.ndarray) -> np.ndarray:
        """Expected squared pressure ratio at 1 m of a patch, without texture."""
        return db_to_pow(lambert_backscatter(self.cfg.lambert_db, self.altitude / r)) * area

    def _ring(self, i: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Range, sine of azimuth and complex amplitude for one range ring."""
        rng = np.random.Generator(np.random.Philox(key=np.array([self.seed, i + 1], dtype=np.uint64)))
        n = self.num_az * self.per_cell
        r = self.r0 + (i + rng.random(n)) * self.dr
        u = self.u0 + (np.repeat(np.arange(self.num_az), self.per_cell) + rng.random(n)) * self.du
        # Seafloor area per unit range and azimuth is R dR d(az); d(az) = du / cos(az).
        area = r * self.dr * self.du / (self.per_cell * np.sqrt(1 - u * u))
        power = self.mean_power(r, u, area)
        if self._texture is not None:
            power = power * self._texture[((r - self.r0) / self.cfg.k_patch_range_m).astype(int),
                                          ((u - self.u0) / self.cfg.k_patch_sin).astype(int)]
        if self.cfg.amplitude == "gaussian":
            z = rng.standard_normal(2 * n)
            a = (z[:n] + 1j * z[n:]) * np.sqrt(0.5 * power)
        else:
            a = np.sqrt(power) * np.exp(2j * np.pi * rng.random(n))
        return r, u, a

    def batches(self, max_scatterers: int) -> Iterator[tuple[ScattererBatch, float]]:
        """Yield (batch, fraction done). Results do not depend on the batch size."""
        per_ring = self.num_az * self.per_cell
        rings = max(1, int(max_scatterers) // per_ring)
        for i in range(0, self.num_rings, rings):
            stop = min(i + rings, self.num_rings)
            r, u, a = (np.concatenate(q) for q in zip(*(self._ring(j) for j in range(i, stop))))
            pos = self.positions(r, u)
            vis = self._occlude(pos, a)
            yield ScattererBatch(pos, np.zeros_like(pos), a, "seafloor", vis), stop / self.num_rings

    def _occlude(self, pos: np.ndarray, a: np.ndarray) -> np.ndarray | None:
        """Zero hidden scatterers in place; return per-sub-array visibility in two-way mode."""
        if not self.blockers:
            return None
        hidden = np.zeros(a.size, bool)
        for b in self.blockers:
            hidden |= b.blocks(self.tx_w, pos)
        a[hidden] = 0.0
        if self.sub_centers is None:
            return None
        vis = np.full(a.size, ALL_VISIBLE, np.uint8)
        for s, center in zip(self.sub_ids, self.sub_centers):
            lost = np.zeros(a.size, bool)
            for b in self.blockers:
                lost |= b.blocks(center, pos)
            vis[lost] &= np.uint8(ALL_VISIBLE ^ (1 << s))
        return vis

    def eta_bounds(self, rx_w: np.ndarray, vel_platform: np.ndarray, doppler_model: str) -> tuple[float, float]:
        """Range of Doppler factors over the seafloor, with a small margin."""
        if not np.any(vel_platform):
            return 1.0, 1.0
        r_max = self.r0 + self.num_rings * self.dr
        r = np.repeat(np.geomspace(self.r0, r_max, 40), 73)
        u = np.tile(np.linspace(self.u0, -self.u0, 73), 40)
        ends = rx_w[[int(np.argmin(rx_w[:, 1])), len(rx_w) // 2, int(np.argmax(rx_w[:, 1])), 0, -1]]
        eta = solve_paths(self.positions(r, u), np.zeros(3), self.tx_w, ends, vel_platform, self.c, doppler_model).eta
        lo, hi = float(eta.min()), float(eta.max())
        pad = 0.01 * (hi - lo) + 1e-9
        return lo - pad, hi + pad
