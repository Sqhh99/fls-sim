from pathlib import Path

import pytest

from fls_sim.core.config import ConfigError, SimConfig, apply_overrides, load_config, save_config
from fls_sim.core.config.presets import PRESETS

CONFIGS = Path(__file__).parents[1] / "configs"


def test_baseline_matches_the_specification():
    c = SimConfig()
    assert (c.array.kind, c.array.num_elements, c.array.spacing_m) == ("ula", 128, None)
    w = c.waveform
    assert (w.kind, w.center_frequency_hz, w.bandwidth_hz, w.duration_s, w.sample_rate_hz) == (
        "lfm", 100e3, 20e3, 5e-3, 500e3)


@pytest.mark.parametrize("name", PRESETS)
def test_shipped_files_equal_the_presets(name):
    assert load_config(CONFIGS / f"{name}.yaml") == PRESETS[name]()


@pytest.mark.parametrize("suffix", ["yaml", "json"])
def test_round_trip(tmp_path, suffix):
    cfg = PRESETS["shadow_demo"]()
    assert load_config(save_config(cfg, tmp_path / f"c.{suffix}")) == cfg


@pytest.mark.parametrize("bad", [
    "waveform: {duration: 1}", "waveform: {bandwidth_hz: 400000}", "array: {kind: table}", "array: {num_elements: 0}",
    "reverberation: {scatterers_per_cell: 14}", "receiver: {iq_sample_rate_hz: 47000}", "platform: {position_ned_m: [0, 0, 25]}",
    "targets: [{id: A}, {id: A}]", "- 1", "a: [", "schema_version: 99"])
def test_bad_files_are_rejected_with_a_message(tmp_path, bad):
    p = tmp_path / "bad.yaml"
    p.write_text(bad)
    with pytest.raises(ConfigError):
        load_config(p)


def test_relative_table_path_and_overrides(tmp_path):
    (tmp_path / "el.csv").write_text("x,y,z\n0,0,0\n0,0.01,0\n")
    (tmp_path / "c.yaml").write_text("array: {kind: table, table_csv: el.csv}\nwaveform: {center_frequency_hz: 100e3}\n")
    cfg = load_config(tmp_path / "c.yaml")
    assert Path(cfg.array.table_csv) == (tmp_path / "el.csv").resolve()
    assert apply_overrides(cfg, ["targets.0.target_strength_db=-3"]).targets[0].target_strength_db == -3
    with pytest.raises(ConfigError):
        apply_overrides(cfg, ["waveform.nope=1"])


def test_every_field_has_a_description():
    def walk(model):
        for name, f in model.model_fields.items():
            sub = f.annotation
            if hasattr(sub, "model_fields"):
                walk(sub)
            elif name not in ("schema_version", "targets"):
                assert f.description, f"{model.__name__}.{name}"
    walk(SimConfig)
