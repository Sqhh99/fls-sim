"""Scene geometry for drawing, computed without simulating any echo.

Shadows come from the same ray test as the simulation, so the drawing cannot disagree with it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ..config.models import SimConfig
from ..geometry.array import ReceiveArray
from ..geometry.frames import ArrayPose, bearing_elevation_cone
from ..geometry.occlusion import Blocker, shadow_loops
from ..geometry.outline import join_loops
from ..physics.absorption import Medium
from .seafloor import ring_layout


@dataclass(frozen=True)
class TargetPreview:
    """What to draw for one target.

    Outlines hold one closed loop for a convex solid. A model can have several, separated by a row of NaN; the inside
    is where an odd number of loops surround a point. :func:`split_loops` takes them apart.
    """

    id: str
    name: str
    position_ned_m: tuple[float, float, float]
    velocity_ned_mps: tuple[float, float, float]
    ground_range_m: float
    slant_range_m: float
    cone_angle_deg: float
    footprint_ne: np.ndarray      # (N, 2) outline seen from above, empty for points
    profile_rd: np.ndarray        # (N, 2) outline as ground range and depth, empty for points
    shadow_ne: np.ndarray         # (N, 2) seafloor shadow, empty if none
    shadow_range_m: tuple[float, float] | None   # nearest and farthest ground range in shadow
    hidden_by: str | None         # id of the target that blocks this one
    in_view: bool                 # inside the recorded range and the image sector
    vertices: np.ndarray          # (V, 3) surface of the solid in the world, empty for points
    faces: Sequence             # vertex indices of every flat face


@dataclass(frozen=True)
class ScenePreview:
    sonar_ned_m: tuple[float, float, float]
    look_azimuth_deg: float
    water_depth_m: float
    record_range_m: float
    transmit_sector_ne: np.ndarray    # (N, 2) -3 dB sector out to the recorded range
    image_sector_ne: np.ndarray       # (N, 2)
    targets: list[TargetPreview]
    seafloor_scatterers: int
    samples: int
    raw_size_mb: float                # float32 passband
    array_ends_ned: np.ndarray        # (2, 3) first and last element
    beam_ned: np.ndarray              # (2, K, 3) upper and lower edge of the imaged beam, ends of rays from the sonar


def _sector(center: np.ndarray, az0: float, half: float, r0: float, r1: float) -> np.ndarray:
    a = az0 + np.linspace(-half, half, max(9, int(np.degrees(half)) + 1))
    outer = center + r1 * np.stack([np.cos(a), np.sin(a)], 1)
    if half >= np.pi - 1e-9:
        return outer
    inner = center + r0 * np.stack([np.cos(a[::-1]), np.sin(a[::-1])], 1) if r0 > 0 else center[None]
    return np.concatenate([outer, inner])


def scene_preview(cfg: SimConfig) -> ScenePreview:
    """Positions, coverage, target outlines and shadow zones of a configuration."""
    pose = ArrayPose.from_config(cfg.platform, cfg.array)
    medium = Medium(cfg.environment, max(float(pose.origin_w[2]), 0.0))
    array = ReceiveArray.from_config(cfg.array, medium.c / cfg.waveform.center_frequency_hz)
    tx = pose.to_world(np.asarray(cfg.transmitter.offset_array_m, float))
    depth, r_max = cfg.environment.water_depth_m, cfg.receiver.record_range_m
    ne = pose.origin_w[:2]
    az0 = pose.look_azimuth_rad
    wide = cfg.transmitter.horizontal_sector_deg
    solids = {t.id: Blocker.from_target(t) for t in cfg.targets}

    targets = []
    for t in cfg.targets:
        p = np.asarray(t.position_ned_m, float)
        r, _, _, cone = (float(q[0]) for q in bearing_elevation_cone(pose.to_array(p)))
        solid = solids[t.id]
        foot = prof = shadow = np.empty((0, 2))
        span = None
        if solid is not None:
            foot = join_loops(solid.silhouettes(lambda q: q[:, :2]))
            prof = join_loops(solid.silhouettes(
                lambda q: np.column_stack([np.linalg.norm(q[:, :2] - ne, axis=1), q[:, 2]])))
            if cfg.reverberation.shadow_mode != "off":
                shadow = join_loops(shadow_loops(solid, tx, depth, r_max, rays=41))
            if len(shadow):
                g = np.linalg.norm(shadow - ne, axis=1)
                span = (float(np.nanmin(g)), float(np.nanmax(g)))
        hidden = next((k for k, b in solids.items() if b is not None and k != t.id and b.blocks(tx, p[None])[0]), None)
        forward = float(pose.to_array(p)[0]) > 0
        vertices, faces = solid.mesh() if solid is not None else (np.empty((0, 3)), [])
        targets.append(TargetPreview(
            t.id, t.name, t.position_ned_m, t.velocity_ned_mps, float(np.linalg.norm(p[:2] - ne)), r, cone, foot, prof,
            shadow, span, hidden, forward and r <= r_max and abs(cone) <= cfg.imaging.sector_deg / 2, vertices, faces))

    scatterers = 0
    rev = cfg.reverberation
    if rev.enabled:
        length = array.aperture_m + array.mean_spacing_m
        cell = min(2.0, medium.c / cfg.waveform.center_frequency_hz / length) if length > 0 else 2.0
        _, rings, azimuths = ring_layout(rev, depth - float(tx[2]), medium.c / (2 * cfg.waveform.effective_bandwidth_hz),
                                         cell, r_max, medium.c * cfg.waveform.duration_s / 2)
        scatterers = rings * azimuths * rev.scatterers_per_cell
    samples = int(np.ceil((2 * r_max / medium.c + cfg.waveform.duration_s) * cfg.waveform.sample_rate_hz))
    return ScenePreview(
        tuple(float(q) for q in pose.origin_w), float(np.degrees(az0)), depth, r_max,
        _sector(ne, az0, np.pi if wide is None else np.radians(min(wide, 360) / 2), 0.0, r_max),
        _sector(ne, az0, np.radians(cfg.imaging.sector_deg / 2), cfg.imaging.min_range_m,
                min(cfg.imaging.max_range_m, r_max)),
        targets, scatterers, samples, samples * array.num_elements * 4 / 1e6,
        pose.to_world(array.positions_a[[int(np.argmin(array.positions_a[:, 1])), int(np.argmax(array.positions_a[:, 1]))]]),
        _beam_edges(cfg, pose, depth, r_max))


def _beam_edges(cfg: SimConfig, pose: ArrayPose, depth: float, r_max: float) -> np.ndarray:
    """Ends of rays along the upper and lower -3 dB edge of the projector, cut at the surface and the seafloor."""
    tx = cfg.transmitter
    half = 0.0 if tx.vertical_beamwidth_deg is None else tx.vertical_beamwidth_deg / 2
    az = np.radians(np.linspace(-cfg.imaging.sector_deg / 2, cfg.imaging.sector_deg / 2, 37))
    out = []
    for edge in (-half, half):
        el = np.radians(np.clip(tx.vertical_tilt_deg + edge, -90, 90))
        d = np.stack([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.full(az.size, np.sin(el))], 1) @ pose.rot_wa.T
        z = float(pose.origin_w[2])
        with np.errstate(divide="ignore", invalid="ignore"):
            stop = np.where(d[:, 2] > 1e-9, (depth - z) / d[:, 2], np.where(d[:, 2] < -1e-9, -z / d[:, 2], np.inf))
        out.append(pose.origin_w + d * np.clip(stop, 0, r_max)[:, None])
    return np.array(out)
