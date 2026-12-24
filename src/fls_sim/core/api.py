"""Public entry points shared by the CLI, the GUI and scripts."""

from .beamforming.registry import ALGORITHMS, FAMILIES, Algorithm, algorithms_using
from .config import ConfigError, SimConfig, load_config, save_config
from .config.library import LIBRARY, LibraryTarget
from .engine import prepare, simulate
from .export import export, export_matlab, load_ping
from .geometry.mesh import ModelInfo, inspect_model
from .geometry.model_files import MeshError
from .geometry.outline import split_loops
from .processing.imaging import form_image, form_images, image_coordinates, seafloor_drape
from .processing.scan_convert import scan_convert
from .progress import CancelToken, ProgressEvent, SimulationCancelled
from .results import GroundTruth, PingResult, SonarImage
from .scene.preview import ScenePreview, scene_preview
from .verify.compare import ImageMetrics, beams_per_cell, measure_image
from .verify.suite import SceneMeasurement, VerificationReport, golden_scene, measure, verify


def warm_up(cancel: CancelToken | None = None) -> float:
    """Compile and load every kernel with a tiny scene. Returns the time taken in seconds.

    The first start on a machine compiles the Numba loops; later starts load them from a cache.
    ``cancel`` takes effect between two kernels, because a compilation cannot be interrupted.
    """
    import time

    from .config.presets import golden_reference

    t = time.perf_counter()
    data = golden_reference().model_dump()
    data["array"]["num_elements"] = 8
    data["receiver"]["record_range_m"] = data["imaging"]["max_range_m"] = 14.0
    data["imaging"]["num_beams"] = 4
    data["reverberation"].update(enabled=True, max_range_m=10.5)
    data["targets"][0].update(position_ned_m=(11.0, 0.0, 10.0), shape="fish")
    cfg = SimConfig.model_validate(data)
    form_image(simulate(cfg, cancel=cancel), cfg, cancel=cancel)
    return time.perf_counter() - t


__all__ = ["ALGORITHMS", "FAMILIES", "LIBRARY", "Algorithm", "CancelToken", "ConfigError", "GroundTruth", "ImageMetrics",
           "LibraryTarget", "MeshError", "ModelInfo", "PingResult", "ProgressEvent", "SceneMeasurement", "ScenePreview", "SimConfig", "SimulationCancelled", "SonarImage",
           "VerificationReport", "algorithms_using", "beams_per_cell", "export", "export_matlab", "form_image", "form_images",
           "golden_scene", "image_coordinates", "inspect_model", "load_config", "load_ping", "measure", "measure_image", "prepare", "save_config",
           "scan_convert", "scene_preview", "seafloor_drape", "simulate", "split_loops", "verify", "warm_up"]
