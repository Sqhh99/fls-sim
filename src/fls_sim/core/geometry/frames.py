"""World (NED), body (FRD) and array frames."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..config.models import ArrayConfig, PlatformConfig


def rotation_rpy(roll_deg: float, pitch_deg: float, yaw_deg: float) -> np.ndarray:
    """Rotation from the child frame to the parent frame, R = Rz(yaw) Ry(pitch) Rx(roll)."""
    r, p, y = np.radians([roll_deg, pitch_deg, yaw_deg])
    cr, sr, cp, sp, cy, sy = np.cos(r), np.sin(r), np.cos(p), np.sin(p), np.cos(y), np.sin(y)
    rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    return rz @ ry @ rx


@dataclass(frozen=True)
class ArrayPose:
    """Position of the array center and orientation of the array frame in the world."""

    origin_w: np.ndarray      # (3,) m
    rot_wa: np.ndarray        # (3, 3) array -> world
    velocity_w: np.ndarray    # (3,) m/s

    @classmethod
    def from_config(cls, platform: PlatformConfig, array: ArrayConfig) -> "ArrayPose":
        rot_wb = rotation_rpy(platform.roll_deg, platform.pitch_deg, platform.yaw_deg)
        rot_ba = rotation_rpy(*array.mount_rpy_deg)
        origin = np.asarray(platform.position_ned_m, float) + rot_wb @ np.asarray(array.mount_offset_frd_m, float)
        return cls(origin, rot_wb @ rot_ba, np.asarray(platform.velocity_ned_mps, float))

    def to_world(self, p_a: np.ndarray) -> np.ndarray:
        return self.origin_w + np.asarray(p_a, float) @ self.rot_wa.T

    def to_array(self, p_w: np.ndarray) -> np.ndarray:
        return (np.asarray(p_w, float) - self.origin_w) @ self.rot_wa

    @property
    def look_azimuth_rad(self) -> float:
        """Azimuth of the look direction projected on the horizontal plane, clockwise from north."""
        look = self.rot_wa[:, 0]
        return float(np.arctan2(look[1], look[0]))


def bearing_elevation_cone(p_a: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Slant range, azimuth, elevation (up positive) and cone angle of points in the array frame.

    The cone angle is measured from the broadside plane: sin(cone) = y / R. It is the only
    bearing a linear array can observe.
    """
    p = np.atleast_2d(p_a)
    r = np.linalg.norm(p, axis=1)
    az = np.degrees(np.arctan2(p[:, 1], p[:, 0]))
    el = np.degrees(np.arcsin(np.clip(-p[:, 2] / r, -1, 1)))
    cone = np.degrees(np.arcsin(np.clip(p[:, 1] / r, -1, 1)))
    return r, az, el, cone
