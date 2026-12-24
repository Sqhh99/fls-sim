"""``fls-sim``: run, verify, batch, compare, matlab, beamformers, export and config commands."""

from __future__ import annotations

import argparse
import csv
import itertools
import signal
import sys
from pathlib import Path

import numpy as np

from ..core.api import (ALGORITHMS, FAMILIES, CancelToken, ConfigError, ProgressEvent, SimConfig, SimulationCancelled,
                        beams_per_cell, export, export_matlab, form_image, form_images, load_config, load_ping, measure,
                        measure_image, prepare, save_config, simulate, verify)
from ..core.config import apply_overrides, config_to_text
from ..core.config.presets import PRESETS
from ..core.export import ExportError

OK, FAILED, BAD_INPUT, CANCELLED = 0, 1, 2, 130


class _Bar:
    """One-line progress on a terminal, one line per stage elsewhere."""

    def __init__(self, quiet: bool):
        self.quiet, self.tty, self.stage = quiet, sys.stderr.isatty(), None

    def __call__(self, e: ProgressEvent) -> None:
        if self.quiet:
            return
        text = f"{100 * e.fraction:5.1f}%  {e.elapsed_s:7.1f} s  {e.memory_mb:6.0f} MB  {e.message}"
        if self.tty:
            print("\r" + text[:110].ljust(110), end="", file=sys.stderr, flush=True)
        elif e.stage != self.stage:
            print(text, file=sys.stderr, flush=True)
        self.stage = e.stage

    def end(self) -> None:
        if self.tty and not self.quiet:
            print(file=sys.stderr)


def _load(arg: str | None, default: str, overrides: list[str]) -> SimConfig:
    """A file path, or the name of a built-in scenario."""
    name = arg or default
    cfg = PRESETS[name]() if name in PRESETS and not Path(name).exists() else load_config(name)
    return apply_overrides(cfg, overrides) if overrides else cfg


def _save_image(image, folder: Path, name: str = "image") -> Path:
    path = folder / f"{name}.npz"
    np.savez_compressed(path, level_db=image.level_db().astype(np.float32), range_m=image.range_m,
                        sin_bearing=image.sin_bearing, bearing_deg=image.bearing_deg, method=image.method,
                        quantity=image.quantity)
    return path


def _run_one(cfg: SimConfig, folder: Path, args, token: CancelToken) -> dict:
    bar = _Bar(args.quiet)
    ping = simulate(cfg, progress=bar, cancel=token)
    bar.end()
    files = [] if args.no_export else export(ping, cfg, folder=folder, cancel=token)
    if args.image:
        folder.mkdir(parents=True, exist_ok=True)
        img = form_image(ping, cfg, progress=bar, cancel=token)
        bar.end()
        files.append(_save_image(img, folder))
    s = ping.stats
    row = {"scenario": cfg.name, "seed": cfg.seed, "backend": s.backend, "elapsed_s": round(s.elapsed_s, 2),
           "peak_memory_mb": round(s.peak_memory_mb), "clipped_samples": s.clipped_samples, "folder": str(folder)}
    if not args.quiet:
        print(f"{cfg.name}: {ping.num_elements} channels x {ping.num_samples} samples in {s.elapsed_s:.1f} s, "
              f"peak memory {s.peak_memory_mb:.0f} MB")
        for line in s.log:
            print("  " + line)
        for f in files:
            print(f"  wrote {f}")
    if args.measure:
        rows = measure(ping, cfg, sidelobes=not args.no_sidelobes, cancel=token)
        for m in rows:
            t = m.target
            print(f"  {t.id}: range {t.range_m:.3f} m (error {1e3 * t.range_error_m:+.1f} mm), "
                  f"bearing {t.bearing_deg:+.3f} deg (error {t.bearing_error_deg:+.3f}), "
                  f"PSLR range {t.range_pslr_db:.1f} dB, bearing {t.bearing_pslr_db:.1f} dB, "
                  f"peak over background {m.snr_db:.1f} dB (noise-only theory {m.snr_theory_db:.1f})")
            row |= {f"{t.id}_range_error_mm": round(1e3 * t.range_error_m, 3),
                    f"{t.id}_bearing_error_deg": round(t.bearing_error_deg, 5), f"{t.id}_snr_db": round(m.snr_db, 2)}
    return row


def cmd_run(args, token) -> int:
    cfg = _load(args.config, "baseline", args.set)
    _run_one(cfg, Path(args.out or cfg.output.folder), args, token)
    return OK


def cmd_verify(args, token) -> int:
    cfg = _load(args.config, "golden_reference", args.set)
    bar = _Bar(args.quiet)
    rep = verify(cfg, trials=args.trials, physics=not args.golden_only, scale=args.full, progress=bar, cancel=token)
    bar.end()
    print(rep.to_text())
    if args.report:
        print(f"wrote {rep.save(args.report)}")
    return OK if rep.passed else FAILED


def cmd_batch(args, token) -> int:
    axes = []
    for item in args.vary:
        key, sep, values = item.partition("=")
        if not sep or not values:
            raise ConfigError(f"--vary {item!r} must look like section.field=v1,v2,...")
        axes.append([f"{key}={v}" for v in values.split(",")])
    root, rows = Path(args.out), []
    for name in args.configs:
        for combo in itertools.product(*axes):
            for k in range(args.seeds):
                cfg = _load(name, "baseline", [*args.set, *combo])
                cfg = cfg.model_copy(update={"seed": cfg.seed + k})
                folder = root / f"{len(rows):04d}_{cfg.name}_seed{cfg.seed}"
                row = _run_one(cfg, folder, args, token)
                row |= dict(c.split("=", 1) for c in combo)
                rows.append(row)
    root.mkdir(parents=True, exist_ok=True)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(root / "summary.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, keys)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} pings, summary in {root / 'summary.csv'}")
    return OK


def cmd_export(args, token) -> int:
    ping, cfg = load_ping(args.folder)
    opts = cfg.output.model_copy(update={k: v for k, v in dict(
        formats=args.format, dtype=args.dtype, endian=args.endian).items() if v})
    for f in export(ping, cfg, opts, folder=args.out, cancel=token):
        print(f"wrote {f}")
    return OK


def _methods(arg: str | None, default: list[str]) -> list[str]:
    names = default if arg is None else list(ALGORITHMS) if arg == "all" else [m.strip() for m in arg.split(",") if m.strip()]
    unknown = [m for m in names if m not in ALGORITHMS]
    if unknown or not names:
        raise ConfigError(f"unknown beamformer {', '.join(unknown)!r}; choose from {', '.join(ALGORITHMS)}")
    return names


def _ping(args, token):
    """A folder written by run or batch, or a scenario to simulate. --set changes only imaging for a folder."""
    if args.config and Path(args.config).is_dir():
        ping, cfg = load_ping(args.config)
        if any(not s.startswith("imaging.") for s in args.set):
            raise ConfigError("only imaging fields can be changed for a recorded ping")
        return ping, apply_overrides(cfg, args.set) if args.set else cfg
    cfg = _load(args.config, "baseline", args.set)
    bar = _Bar(args.quiet)
    ping = simulate(cfg, progress=bar, cancel=token)
    bar.end()
    return ping, cfg


def cmd_compare(args, token) -> int:
    methods = _methods(args.methods, ["das", "shaded", "cf", "dmas", "mvdr", "iaa"])
    ping, cfg = _ping(args, token)
    setup, bar, rows, spacing = prepare(cfg), _Bar(args.quiet), [], []
    folder = Path(args.out) if args.out else None
    if folder:
        folder.mkdir(parents=True, exist_ok=True)

    def on_image(image) -> None:
        spacing.append(beams_per_cell(image, setup))
        if folder:
            _save_image(image, folder, image.method)
        rows.extend({"method": image.method, "time_s": round(image.elapsed_s, 2), "target": m.id,
                     "level_error_db": m.level_error_db, "range_error_mm": 1e3 * m.range_error_m,
                     "bearing_error_deg": m.bearing_error_deg, "range_width_mm": 1e3 * m.range_width_m,
                     "bearing_width_deg": m.bearing_width_deg, "sidelobe_db": m.sidelobe_db, "contrast_db": m.contrast_db,
                     "shadow_db": m.shadow_db} for m in measure_image(image, ping.truth, cfg, setup))

    form_images(ping, cfg, methods, progress=bar, cancel=token, on_image=on_image, setup=setup, keep=False)
    bar.end()
    if not rows:
        print("no target is visible in the image")
    else:
        keys = list(rows[0])
        cells = [keys] + [[f"{v:.3f}" if isinstance(v, float) and k.endswith("deg") else f"{v:.1f}" if isinstance(v, float) else
                           str(v) for k, v in row.items()] for row in rows]
        width = [max(len(c[i]) for c in cells) for i in range(len(keys))]
        for c in cells:
            print("  ".join(v.ljust(w) if i in (0, 2) else v.rjust(w) for i, (v, w) in enumerate(zip(c, width))).rstrip())
        if folder:
            with open(folder / "comparison.csv", "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, keys)
                w.writeheader()
                w.writerows(rows)
            print(f"wrote {folder / 'comparison.csv'} and {len(methods)} images")
    if spacing and spacing[0] < 4:
        print(f"note: {spacing[0]:.1f} beams per resolution cell; adaptive and sparse methods need about 5, "
              f"so raise imaging.num_beams to {int(np.ceil(cfg.imaging.num_beams * 5 / spacing[0]))}")
    return OK


def cmd_matlab(args, token) -> int:
    ping, cfg = _ping(args, token)
    files = export_matlab(cfg, args.out, ping=ping, methods=_methods(args.methods, [cfg.imaging.beamformer.method]), cancel=token)
    print(f"wrote {len(files)} files; open {files[0]} in MATLAB and press Run")
    return OK


def cmd_beamformers(args, token) -> int:
    for family in FAMILIES:
        print(family)
        for a in ALGORITHMS.values():
            if a.family == family:
                print(f"  {a.key:8s} {a.name}: {a.summary}")
                if a.params:
                    print(f"           parameters: {', '.join('imaging.beamformer.' + p for p in a.params)}")
    return OK


def cmd_config(args, token) -> int:
    cfg = _load(args.config, "baseline", args.set)
    if args.out:
        print(f"wrote {save_config(cfg, args.out)}")
    else:
        print(config_to_text(cfg))
    return OK


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fls-sim", description="Element-level simulator for multibeam forward-looking sonar")
    sub = p.add_subparsers(dest="command", required=True)
    scenario = f"configuration file, or a built-in scenario ({', '.join(PRESETS)})"

    def common(q, run: bool):
        q.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                       help="override one field, for example waveform.taper=0.1 (repeatable)")
        q.add_argument("-q", "--quiet", action="store_true", help="no progress output")
        if run:
            q.add_argument("--image", action="store_true", help="also form the sonar image and save image.npz")
            q.add_argument("--measure", action="store_true", help="measure every target against ground truth")
            q.add_argument("--no-sidelobes", action="store_true", help="skip sidelobe cuts when measuring")
            q.add_argument("--no-export", action="store_true", help="do not write raw data")

    q = sub.add_parser("run", help="simulate one ping and export it")
    q.add_argument("config", nargs="?", help=scenario)
    q.add_argument("-o", "--out", help="output folder")
    common(q, True)
    q.set_defaults(fn=cmd_run)

    q = sub.add_parser("verify", help="closed-loop verification; exit code 1 if a check fails")
    q.add_argument("config", nargs="?", help=scenario + "; default golden_reference")
    q.add_argument("--trials", type=int, default=50, help="noise draws for the SNR check")
    q.add_argument("--golden-only", action="store_true", help="skip the physics checks")
    q.add_argument("--full", action="store_true", help="add full-seafloor memory checks")
    q.add_argument("--report", help="write a JSON report")
    common(q, False)
    q.set_defaults(fn=cmd_verify)

    q = sub.add_parser("batch", help="simulate many pings")
    q.add_argument("configs", nargs="+", help=scenario)
    q.add_argument("-o", "--out", required=True, help="output folder")
    q.add_argument("--vary", action="append", default=[], metavar="KEY=V1,V2", help="run every combination")
    q.add_argument("--seeds", type=int, default=1, help="pings per combination, with consecutive seeds")
    common(q, True)
    q.set_defaults(fn=cmd_batch)

    names = "names separated by commas, or all; see the beamformers command"
    q = sub.add_parser("compare", help="image one ping with several beamformers and compare them")
    q.add_argument("config", nargs="?", help=scenario + ", or a folder written by run")
    q.add_argument("-m", "--methods", help=names)
    q.add_argument("-o", "--out", help="write comparison.csv and one .npz image per method to this folder")
    common(q, False)
    q.set_defaults(fn=cmd_compare)

    q = sub.add_parser("matlab", help="write MATLAB code of the beamformers together with the data of one ping")
    q.add_argument("config", nargs="?", help=scenario + ", or a folder written by run")
    q.add_argument("-m", "--methods", help=names + "; default is the configured one")
    q.add_argument("-o", "--out", required=True, help="output folder")
    common(q, False)
    q.set_defaults(fn=cmd_matlab)

    q = sub.add_parser("beamformers", help="list the beamformers and their parameters")
    q.set_defaults(fn=cmd_beamformers)

    q = sub.add_parser("export", help="convert an exported ping to another format")
    q.add_argument("folder", help="folder written by run or batch")
    q.add_argument("-o", "--out", required=True, help="output folder")
    q.add_argument("--format", action="append", choices=["mat", "bin"])
    q.add_argument("--dtype", choices=["float32", "int32"])
    q.add_argument("--endian", choices=["little", "big"])
    q.set_defaults(fn=cmd_export)

    q = sub.add_parser("config", help="check a configuration and print or save it in full")
    q.add_argument("config", nargs="?", help=scenario)
    q.add_argument("-o", "--out", help="write to this .yaml or .json file")
    common(q, False)
    q.set_defaults(fn=cmd_config)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    token = CancelToken()
    old = signal.signal(signal.SIGINT, lambda *_: token.cancel())
    try:
        return args.fn(args, token)
    except SimulationCancelled:
        print("\ncancelled; no partial files were left behind", file=sys.stderr)
        return CANCELLED
    except (ConfigError, ExportError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return BAD_INPUT
    finally:
        signal.signal(signal.SIGINT, old)


if __name__ == "__main__":
    sys.exit(main())
