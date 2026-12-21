"""Backend selection with automatic fallback: PyTorch on CUDA, then Numba, then NumPy."""

from __future__ import annotations

import importlib.util
from functools import lru_cache

from ..config.models import ComputeConfig
from .direct import DirectKernel
from .spectral import SpectralKernel, TorchSpectralKernel


@lru_cache(maxsize=None)
def _has(module: str) -> bool:
    try:
        if importlib.util.find_spec(module) is None:
            return False
        __import__(module)
        return True
    except Exception:            # a broken install must not stop the NumPy path
        return False


@lru_cache(maxsize=None)
def cuda_available() -> bool:
    if not _has("torch"):
        return False
    import torch

    return bool(torch.cuda.is_available())


def available_backends() -> list[str]:
    """Usable backends, fastest first. PyTorch counts only with a CUDA device."""
    out = ["torch"] if cuda_available() else []
    if _has("numba"):
        out.append("numba")
    return out + ["numpy"]


def cpu_backend() -> str:
    """Fastest backend that needs no GPU."""
    return "numba" if _has("numba") else "numpy"


def resolve_backend(cfg: ComputeConfig) -> tuple[str, str]:
    """Backend to use and a sentence for the log."""
    usable = available_backends()
    if cfg.backend == "auto":
        return usable[0], f"backend {usable[0]} selected automatically (available: {', '.join(usable)})"
    if cfg.backend == "torch":
        if cfg.device == "cpu" and _has("torch"):
            return "torch", "backend torch on the CPU, as configured"
        if "torch" in usable:
            return "torch", f"backend torch on {cfg.device}, as configured"
    elif cfg.backend in usable:
        return cfg.backend, f"backend {cfg.backend}, as configured"
    return usable[0], f"backend {cfg.backend} is not available here, using {usable[0]} instead"


def make_kernel(method: str, backend: str, device: str = "cuda"):
    """``method`` is "direct" or "spectral"; ``backend`` comes from :func:`resolve_backend`."""
    if method == "direct":
        return DirectKernel(use_numba=_has("numba") and backend != "numpy")
    if method != "spectral":
        raise ValueError(f"unknown kernel {method!r}")
    if backend == "torch":
        return TorchSpectralKernel(device)
    return SpectralKernel(backend)
