import json
import tracemalloc

import numpy as np
import pytest

from conftest import merged
from fls_sim.cli.main import main
from fls_sim.core.api import CancelToken, SimulationCancelled, export, form_image, load_ping, measure, scan_convert, simulate, verify
from fls_sim.core.config.presets import golden_reference
from fls_sim.core.export import ExportError


def test_same_seed_same_data(small):
    a, b = simulate(small), simulate(small)
    assert np.array_equal(a.adc, b.adc) and np.array_equal(a.iq, b.iq)
    assert not np.array_equal(a.adc, simulate(merged(small, seed=5)).adc)


def test_image_shows_the_target_where_truth_says(small):
    ping = simulate(small)
    im = form_image(ping, small)
    i, j = np.unravel_index(np.abs(im.data).argmax(), im.data.shape)
    t = ping.truth.targets[0]
    assert im.range_m[i] == pytest.approx(t.image_range_m, abs=0.03)
    assert im.bearing_deg[j] == pytest.approx(t.cone_angle_deg, abs=4)
    assert im.level_db().max() == pytest.approx(t.echo_level_db, abs=1.0)
    grid, x, y = scan_convert(im, 200)
    k = np.unravel_index(np.nanargmax(grid), grid.shape)
    assert np.hypot(x[k[0]], y[k[1]]) == pytest.approx(t.image_range_m, abs=0.3)
    assert np.isnan(grid[0, 0])


def test_iq_and_adc_give_the_same_measurement(small):
    ping = simulate(small)
    a, b = (measure(ping, small, source=s, sidelobes=False)[0].target for s in ("adc", "iq"))
    assert a.range_m == pytest.approx(b.range_m, abs=1e-3) and a.peak_db == pytest.approx(b.peak_db, abs=0.05)


def test_cancel_stops_the_run(small):
    token, seen = CancelToken(), []

    def on_progress(e):
        seen.append(e)
        if e.stage == "seafloor":
            token.cancel()

    with pytest.raises(SimulationCancelled):
        simulate(small, progress=on_progress, cancel=token)
    assert seen[-1].fraction < 1 and seen[-1].memory_mb > 0


def test_progress_never_goes_back(small):
    f = []
    simulate(small, progress=lambda e: f.append(e.fraction))
    assert f == sorted(f) and f[-1] == pytest.approx(1.0)


def test_ten_thousand_scatterers_need_little_memory():
    """128 x 10,000 x samples would be hundreds of GB; array allocations must stay under 600 MB."""
    cfg = merged(golden_reference(), reverberation={"enabled": True, "min_range_m": 50.0, "max_range_m": 50.3},
                 noise_field={"enabled": False})
    tracemalloc.start()
    ping = simulate(cfg)
    peak = tracemalloc.get_traced_memory()[1] / 1e6
    tracemalloc.stop()
    assert ping.truth.seafloor_scatterers >= 10_000 and ping.num_elements == 128
    assert peak < 600


@pytest.mark.parametrize("fmt", ["mat", "bin"])
@pytest.mark.parametrize("dtype,endian", [("float32", "little"), ("int32", "big"), ("float32", "big")])
def test_export_round_trip(small, tmp_path, fmt, dtype, endian):
    ping = simulate(small)
    opts = small.output.model_copy(update=dict(formats=[fmt], dtype=dtype, endian=endian))
    files = export(ping, small, opts, folder=tmp_path)
    assert {"config.yaml", "ground_truth.json", f"ping.{fmt}"} <= {f.name for f in files}
    back, cfg = load_ping(tmp_path)
    assert np.array_equal(back.adc, ping.adc) and np.allclose(back.iq, ping.iq, atol=1e-7 * np.abs(ping.iq).max())
    assert cfg == small and back.volts_per_lsb == ping.volts_per_lsb
    a, b = (measure(p, small, sidelobes=False)[0].target.range_m for p in (ping, back))
    assert a == pytest.approx(b, abs=1e-5)


def test_raw_file_layout_is_what_the_header_says(small, tmp_path):
    ping = simulate(small)
    export(ping, small, small.output.model_copy(update=dict(formats=["bin"], dtype="int32", endian="big")), folder=tmp_path)
    head = json.loads((tmp_path / "ping.bin.json").read_text())
    raw = np.frombuffer((tmp_path / "ping.bin").read_bytes(), ">i4").reshape(head["shape"])
    assert np.array_equal(raw, ping.adc) and head["endian"] == "big" and head["volts_per_unit"] == ping.volts_per_lsb


def test_ground_truth_is_strict_json(small, tmp_path):
    cfg = merged(small, noise_field={"enabled": False})
    export(simulate(cfg), cfg, folder=tmp_path)
    data = json.loads((tmp_path / "ground_truth.json").read_text(), parse_constant=lambda c: pytest.fail(c))
    t = data["targets"][0]
    assert t["slant_range_m"] == pytest.approx(np.hypot(18, 3)) and len(t["delays_s"]) == 16


def test_failed_export_leaves_nothing_behind(small, tmp_path):
    ping, token = simulate(small), CancelToken()
    token.cancel()
    with pytest.raises(SimulationCancelled):
        export(ping, small, folder=tmp_path / "x", cancel=token)
    assert list((tmp_path / "x").iterdir()) == []
    (tmp_path / "file").write_text("")
    with pytest.raises(ExportError):
        export(ping, small, folder=tmp_path / "file")


def test_golden_reference_passes():
    rep = verify(golden_reference(), trials=8, physics=False)
    assert rep.passed, rep.to_text()


def test_cli(tmp_path, capsys):
    fast = ["--set", "array.num_elements=8", "--set", "receiver.record_range_m=20", "--set", "imaging.max_range_m=20",
            "--set", "imaging.num_beams=16", "--set", "targets.0.position_ned_m=[15,0,10]"]
    assert main(["run", "golden_reference", "-q", "--image", "--measure", "-o", str(tmp_path / "r"), *fast]) == 0
    assert "T1: range" in capsys.readouterr().out and (tmp_path / "r/image.npz").exists()
    assert main(["export", str(tmp_path / "r"), "-o", str(tmp_path / "e"), "--format", "bin"]) == 0
    assert main(["batch", "golden_reference", "-q", "--no-export", "--vary", "environment.self_noise_db=50,60",
                 "--seeds", "2", "-o", str(tmp_path / "b"), *fast]) == 0
    assert len((tmp_path / "b/summary.csv").read_text().splitlines()) == 5
    assert main(["config", "no_such_file.yaml"]) == 2
    assert main(["export", str(tmp_path), "-o", str(tmp_path / "z")]) == 2


@pytest.mark.slow
def test_physics_checks_pass():
    rep = verify(golden_reference(), trials=50, physics=True)
    assert rep.passed, rep.to_text()
