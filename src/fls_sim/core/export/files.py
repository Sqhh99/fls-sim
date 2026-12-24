"""Write and read .mat, .bin and ground_truth.json.

Files are written to a temporary folder first and moved into place at the end, so a cancelled or
failed export never leaves a partial data set behind.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from dataclasses import MISSING, asdict, fields
from pathlib import Path

import numpy as np
from scipy.io import loadmat, savemat

from ..config.io import anchored, config_to_text
from ..config.models import OutputConfig, SimConfig
from ..progress import CancelToken, Check, never
from ..results import GroundTruth, PingResult, RunStats, TargetTruth
from ..verify.report import _clean

FORMAT_VERSION = 1
_MAT_LIMIT = 2**31 - 1


class ExportError(RuntimeError):
    """The data cannot be written or read in the requested form."""


def ground_truth_dict(truth: GroundTruth, cfg: SimConfig) -> dict:
    data = asdict(truth)
    data = {"format_version": FORMAT_VERSION, "scenario": cfg.name, "seed": cfg.seed,
            "frames": {"world": "NED, m", "azimuth": "deg from the array look direction, starboard positive",
                       "elevation": "deg, up positive", "cone_angle": "deg from broadside, sin = y / R",
                       "radial_speed": "m/s, closing positive"}, **data}
    return _clean(data)


def _iq_int32(iq: np.ndarray) -> tuple[np.ndarray, float]:
    peak = float(max(np.abs(iq.real).max(), np.abs(iq.imag).max())) or 1.0
    lsb = peak / (2**31 - 256)
    pairs = np.empty((*iq.shape, 2), np.int32)
    pairs[..., 0], pairs[..., 1] = np.rint(iq.real / lsb), np.rint(iq.imag / lsb)
    return pairs, lsb


def _write_bin(path: Path, data: np.ndarray, endian: str, header: dict, check: Check = never) -> list[Path]:
    dtype = data.dtype.newbyteorder("<" if endian == "little" else ">")
    with open(path, "wb") as fh:
        for row in data:
            check()
            fh.write(row.astype(dtype, copy=False).tobytes())
    head = {"format_version": FORMAT_VERSION, "file": path.name, "dtype": data.dtype.name, "endian": endian,
            "shape": list(data.shape), "order": "C (all samples of channel 0, then channel 1, ...)", **header}
    side = path.with_name(path.name + ".json")
    side.write_text(json.dumps(_clean(head), indent=2), encoding="utf-8")
    return [path, side]


def export(ping: PingResult, cfg: SimConfig, opts: OutputConfig | None = None, *, folder: str | Path | None = None,
           cancel: CancelToken | None = None) -> list[Path]:
    """Write the configured files and return their paths."""
    opts, check = opts or cfg.output, cancel.raise_if_cancelled if cancel else never
    dest = Path(folder or opts.folder)
    if not (opts.passband or opts.iq):
        raise ExportError("select passband, IQ or both")
    if opts.iq and ping.iq is None and not opts.passband:
        raise ExportError("this ping has no IQ data")
    try:
        dest.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix=".fls_export_", dir=dest))
    except OSError as exc:
        raise ExportError(f"cannot write to {dest}: {exc}") from exc
    try:
        for fmt in opts.formats:
            check()
            (_export_mat if fmt == "mat" else _export_bin)(ping, cfg, opts, tmp, check)
        check()
        (tmp / "ground_truth.json").write_text(json.dumps(ground_truth_dict(ping.truth, cfg), indent=2),
                                               encoding="utf-8")
        (tmp / "config.yaml").write_text(config_to_text(anchored(cfg)), encoding="utf-8")
        done = []
        for f in sorted(tmp.iterdir()):
            target = dest / f.name
            f.replace(target)
            done.append(target)
        return done
    except OSError as exc:
        raise ExportError(f"cannot write to {dest}: {exc}") from exc
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _common(ping: PingResult) -> dict:
    return {"fs_hz": ping.fs, "t0_s": ping.t0, "volts_per_lsb": ping.volts_per_lsb}


def _export_bin(ping: PingResult, cfg: SimConfig, opts: OutputConfig, out: Path, check: Check) -> None:
    if opts.passband:
        if opts.dtype == "int32":
            data, unit, scale = ping.adc, "ADC code", ping.volts_per_lsb
        else:
            data, unit, scale = (ping.adc * np.float64(ping.volts_per_lsb)).astype(np.float32), "V", 1.0
        _write_bin(out / "ping.bin", data, opts.endian,
                   {"signal": "real passband", "unit": unit, "volts_per_unit": scale, **_common(ping)}, check)
        tvg = ping.tvg_db.astype(np.float32)[None]
        _write_bin(out / "ping_tvg.bin", tvg, opts.endian, {"signal": "TVG curve", "unit": "dB", **_common(ping)})
    if opts.iq and ping.iq is not None:
        if opts.dtype == "int32":
            data, scale = _iq_int32(ping.iq)
        else:
            data, scale = np.ascontiguousarray(ping.iq).view(np.float32).reshape(*ping.iq.shape, 2), 1.0
        _write_bin(out / "ping_iq.bin", data, opts.endian,
                   {"signal": "complex baseband", "layout": "I and Q interleaved", "unit": "V" if scale == 1.0 else
                    "scaled integer", "volts_per_unit": scale, "fs_iq_hz": ping.fs_iq,
                    "center_frequency_hz": cfg.waveform.center_frequency_hz, "t0_s": ping.t0}, check)


def _export_mat(ping: PingResult, cfg: SimConfig, opts: OutputConfig, out: Path, check: Check) -> None:
    from ..engine import prepare

    data: dict = {"format_version": FORMAT_VERSION, "fs_hz": ping.fs, "fs_iq_hz": ping.fs_iq, "t0_s": ping.t0,
                  "volts_per_lsb": ping.volts_per_lsb, "tvg_db": ping.tvg_db[None],
                  "center_frequency_hz": cfg.waveform.center_frequency_hz,
                  "element_positions_m": prepare(cfg).array.positions_a, "config_yaml": config_to_text(anchored(cfg)),
                  "ground_truth_json": json.dumps(ground_truth_dict(ping.truth, cfg))}
    check()
    if opts.passband:
        if opts.dtype == "int32":
            data["adc_code"] = ping.adc
        else:
            data["volts"] = (ping.adc * np.float64(ping.volts_per_lsb)).astype(np.float32)
    if opts.iq and ping.iq is not None:
        data["iq_volts"] = ping.iq
    big = [k for k, v in data.items() if isinstance(v, np.ndarray) and v.nbytes > _MAT_LIMIT]
    if big:
        raise ExportError(f"{', '.join(big)} exceeds the 2 GB limit of the .mat format; use .bin instead")
    savemat(out / "ping.mat", data, do_compression=False, oned_as="row")


def _truth_from_dict(d: dict) -> GroundTruth:
    inf = float("inf")

    def pick(cls, src):
        out = {}
        for f in fields(cls):
            if f.name not in src and (f.default is not MISSING or f.default_factory is not MISSING):
                continue                     # written by an earlier version
            v = src.get(f.name)
            out[f.name] = inf if v is None and f.name.endswith("snr_db") else -inf if v is None and f.name.endswith(
                "_db") else v
        return out

    top = pick(GroundTruth, d)
    top["targets"] = [TargetTruth(**pick(TargetTruth, t)) for t in d["targets"]]
    return GroundTruth(**top)


def load_ping(folder: str | Path) -> tuple[PingResult, SimConfig]:
    """Read back an exported folder (``ping.mat`` or ``ping.bin`` with its header)."""
    from ..config.io import load_config

    folder = Path(folder)
    if folder.is_file():
        folder = folder.parent
    try:
        cfg = load_config(folder / "config.yaml")
        truth = _truth_from_dict(json.loads((folder / "ground_truth.json").read_text(encoding="utf-8")))
    except OSError as exc:
        raise ExportError(f"{folder} is not an exported ping: {exc}") from exc
    stats = RunStats("file", 0.0, 0.0, 0.0, 0, 0)
    iq = None
    if (folder / "ping.bin.json").exists():
        data, head = _read_bin(folder / "ping.bin")
        tvg = _read_bin(folder / "ping_tvg.bin")[0][0].astype(float)
        lsb, fs, t0 = head["volts_per_lsb"], head["fs_hz"], head["t0_s"]
        adc = data if data.dtype.kind == "i" else np.rint(data / lsb).astype(np.int32)
        if (folder / "ping_iq.bin.json").exists():
            pairs, h = _read_bin(folder / "ping_iq.bin")
            iq = ((pairs[..., 0] + 1j * pairs[..., 1].astype(float)) * h["volts_per_unit"]).astype(np.complex64)
    elif (folder / "ping.mat").exists():
        m = loadmat(folder / "ping.mat")
        lsb, fs, t0 = (float(m[k].item()) for k in ("volts_per_lsb", "fs_hz", "t0_s"))
        tvg, iq = m["tvg_db"][0].astype(float), m.get("iq_volts")
        if "adc_code" in m:
            adc = m["adc_code"].astype(np.int32)
        elif "volts" in m:
            adc = np.rint(m["volts"].astype(float) / lsb).astype(np.int32)
        else:
            raise ExportError("ping.mat holds no passband samples")
    else:
        raise ExportError(f"no passband ping.bin or ping.mat in {folder}")
    adc = np.ascontiguousarray(adc)              # .mat arrays arrive in column order
    iq = None if iq is None else np.ascontiguousarray(iq)
    return PingResult(adc, float(lsb), iq, float(t0), float(fs), cfg.receiver.iq_sample_rate_hz, tvg, truth, stats), cfg


def _read_bin(path: Path) -> tuple[np.ndarray, dict]:
    head = json.loads(path.with_name(path.name + ".json").read_text(encoding="utf-8"))
    dtype = np.dtype(head["dtype"]).newbyteorder("<" if head["endian"] == "little" else ">")
    data = np.fromfile(path, dtype)
    if data.size != int(np.prod(head["shape"])):
        raise ExportError(f"{path.name} holds {data.size} values, its header says {head['shape']}")
    return data.reshape(head["shape"]).astype(head["dtype"]), head
