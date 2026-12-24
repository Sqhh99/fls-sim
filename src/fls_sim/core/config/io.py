"""Load and save configurations as YAML or JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from .models import SimConfig


class ConfigError(ValueError):
    """A configuration file could not be read or is not valid."""


def _parse(text: str, suffix: str) -> dict[str, Any]:
    try:
        data = json.loads(text) if suffix == ".json" else yaml.safe_load(text)
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        raise ConfigError(f"not valid {suffix.lstrip('.') or 'YAML'}: {exc}") from exc
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ConfigError("the top level of a configuration file must be a mapping")
    return data


def load_config(path: str | Path) -> SimConfig:
    """Read a configuration. Relative paths of CSV and model files are resolved against the file's folder."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    data = _parse(text, path.suffix.lower())
    for section, key in (("array", "table_csv"), ("noise_field", "custom_csv")):
        _resolve(data.get(section), key, path.parent)
    _resolve((data.get("receiver") or {}).get("tvg"), "curve_csv", path.parent)
    targets = data.get("targets")
    for t in targets if isinstance(targets, list) else ():
        _resolve(t, "mesh_file", path.parent)
    try:
        return SimConfig.model_validate(data)
    except ValueError as exc:
        raise ConfigError(f"{path.name}: {exc}") from exc


def _resolve(section: Any, key: str, base: Path) -> None:
    if isinstance(section, dict) and isinstance(section.get(key), str) and section[key]:
        p = Path(section[key])
        if not p.is_absolute():
            section[key] = str((base / p).resolve())


def _with_model_paths(cfg: SimConfig, change) -> SimConfig:
    return cfg.model_copy(update={"targets": [
        t.model_copy(update={"mesh_file": change(Path(t.mesh_file).absolute())}) if t.mesh_file else t for t in cfg.targets]})


def anchored(cfg: SimConfig) -> SimConfig:
    """Copy with absolute paths to model files, which stays valid when it is written to another folder."""
    return _with_model_paths(cfg, str)


def config_to_text(cfg: SimConfig, fmt: str = "yaml") -> str:
    data = cfg.model_dump(mode="json")
    if fmt == "json":
        return json.dumps(data, indent=2)
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, default_flow_style=None, width=100)


def save_config(cfg: SimConfig, path: str | Path) -> Path:
    """Write a configuration. Model files in its folder, or below, get relative paths, so the folder can be moved."""
    path = Path(path)
    base = path.parent.resolve()

    def portable(p: Path) -> str:
        p = p.resolve()
        return p.relative_to(base).as_posix() if p.is_relative_to(base) else str(p)

    cfg = _with_model_paths(cfg, portable)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(config_to_text(cfg, "json" if path.suffix.lower() == ".json" else "yaml"), encoding="utf-8")
    return path


def apply_overrides(cfg: SimConfig, overrides: list[str]) -> SimConfig:
    """Return a copy with ``section.field=value`` overrides applied (values are parsed as YAML)."""
    data = cfg.model_dump(mode="json")
    for item in overrides:
        key, sep, raw = item.partition("=")
        if not sep:
            raise ConfigError(f"override {item!r} must look like section.field=value")
        node: Any = data
        parts = key.strip().split(".")
        try:
            for part in parts[:-1]:
                node = node[int(part)] if isinstance(node, list) else node[part]
            last: Any = int(parts[-1]) if isinstance(node, list) else parts[-1]
            if isinstance(node, dict) and last not in node:
                raise KeyError(last)
            node[last] = yaml.safe_load(raw)
        except (KeyError, IndexError, ValueError, TypeError) as exc:
            raise ConfigError(f"unknown configuration field {key!r}") from exc
    try:
        return SimConfig.model_validate(data)
    except ValueError as exc:
        raise ConfigError(str(exc)) from exc
