"""Image metrics, the seafloor drape and target meshes against scenes with known answers."""

import csv
from dataclasses import replace

import numpy as np
import pytest

from conftest import merged
from fls_sim.cli.main import main
from fls_sim.core.api import beams_per_cell, image_coordinates, measure_image, prepare, scene_preview, seafloor_drape, simulate
from fls_sim.core.config.presets import golden_reference, shadow_demo
from fls_sim.core.geometry.occlusion import Blocker
from fls_sim.core.geometry.outline import points_inside
from fls_sim.core.processing.imaging import form_images


@pytest.fixture(scope="module")
def scene():
    cfg = merged(golden_reference(), array={"num_elements": 64}, transmitter={"source_level_db": 200.0},
                 receiver={"record_range_m": 25.0}, imaging={"min_range_m": 15.0, "max_range_m": 25.0, "num_beams": 200, "sector_deg": 80.0},
                 targets=[dict(id="A", position_ned_m=(19.0, 6.0, 10.0), target_strength_db=-10.0)])
    ping = simulate(cfg)
    return cfg, ping, form_images(ping, cfg, ["das", "slsc"])


def test_metrics_of_a_point_target_match_theory(scene):
    cfg, ping, (das, slsc) = scene
    setup = prepare(cfg)
    (m,) = measure_image(das, ping.truth, cfg)
    assert abs(m.level_error_db) < 0.3 and abs(m.range_error_m) < 0.003 and abs(m.bearing_error_deg) < 0.05
    # Half-amplitude width of an unshaded array is 1.21 cells, of a flat band 1.21 range cells.
    cos = np.cos(np.radians(ping.truth.targets[0].image_cone_deg))
    assert m.bearing_width_deg == pytest.approx(np.degrees(1.21 * setup.sine_cell) / cos, rel=0.06)
    assert m.range_width_m == pytest.approx(1.21 * setup.range_cell_m, rel=0.12)
    assert m.sidelobe_db == pytest.approx(-13.3, abs=0.7)
    assert m.contrast_db > 30 and np.isnan(m.shadow_db)
    assert np.abs(das.data[m.row, m.column]) == np.abs(das.data).max()
    assert beams_per_cell(das, setup) == pytest.approx(setup.sine_cell / (das.sin_bearing[1] - das.sin_bearing[0]))
    (c,) = measure_image(slsc, ping.truth, cfg)
    assert np.isnan(c.level_error_db) and abs(c.range_error_m) < 0.05


def test_metrics_of_an_empty_image_are_undefined(scene):
    cfg, ping, (das, _) = scene
    (m,) = measure_image(replace(das, data=np.zeros_like(das.data)), ping.truth, cfg)
    assert np.isnan([m.level_error_db, m.range_width_m, m.sidelobe_db, m.contrast_db]).all()


def test_targets_outside_the_image_are_left_out(scene):
    cfg, ping, (das, _) = scene
    assert measure_image(replace(das, range_m=das.range_m + 30), ping.truth, cfg) == []


def test_points_inside_a_polygon():
    square = np.array([[0, 0], [2, 0], [2, 2], [0, 2]])
    x, y = np.array([1, 3, -1, 1, 0.1]), np.array([1, 1, 1, 3, 1.9])
    np.testing.assert_array_equal(points_inside(x, y, square), [True, False, False, False, True])


def test_shadow_contrast_counts_the_shadow(scene):
    cfg = merged(shadow_demo(), imaging={"num_beams": 128, "min_range_m": 25.0, "max_range_m": 50.0, "range_step_m": 0.05})
    ping_truth = simulate(merged(cfg, array={"num_elements": 8})).truth
    _, _, (das, _) = scene
    r, u = np.arange(25, 50, 0.05), np.linspace(-0.866, 0.866, 128)
    rng = np.random.default_rng(1)
    data = (rng.normal(size=(r.size, u.size)) + 1j * rng.normal(size=(r.size, u.size))) * 1e5
    box = next(t for t in ping_truth.targets if t.id == "BOX")
    ne = np.array(box.shadow_outline_ne_m)
    rr, uu = image_coordinates(cfg, np.column_stack([ne, np.full(len(ne), cfg.environment.water_depth_m)]))
    data[points_inside(u[None], r[:, None], np.column_stack([uu, rr]))] *= 0.1
    m = next(m for m in measure_image(replace(das, data=data, range_m=r, sin_bearing=u), ping_truth, cfg) if m.id == "BOX")
    assert m.shadow_db == pytest.approx(20, abs=1.0)


def test_drape_puts_image_points_on_the_seafloor():
    cfg = merged(shadow_demo(), platform={"yaw_deg": 40.0, "pitch_deg": -5.0, "position_ned_m": (3.0, -8.0, 9.0)})
    r, u = np.linspace(12.0, 55.0, 300), np.linspace(-0.8, 0.8, 161)
    values = r[:, None] + 100 * u[None]                      # linear, so interpolation is exact
    grid, north, east = seafloor_drape(cfg, r, u, values, width=300)
    rng = np.random.default_rng(0)
    i, j = np.nonzero(np.isfinite(grid))
    pick = rng.choice(i.size, 400, replace=False)
    pts = np.column_stack([north[i[pick]], east[j[pick]], np.full(400, cfg.environment.water_depth_m)])
    rr, uu = image_coordinates(cfg, pts)
    np.testing.assert_allclose(grid[i[pick], j[pick]], rr + 100 * uu, atol=1e-3)
    # Nothing behind the array, which points down by 5 degrees here.
    ahead = prepare(cfg).pose.to_array(pts)[:, 0]
    assert (ahead > 0).all() and 0.1 < np.isfinite(grid).mean() < 0.9


@pytest.mark.parametrize("target", shadow_demo().targets[:3], ids=lambda t: t.shape)
def test_meshes_are_closed_and_face_outward(target):
    solid = Blocker.from_target(target)
    v, faces = solid.mesh()
    edges = [(f[k], f[(k + 1) % len(f)]) for f in faces for k in range(len(f))]
    assert len(edges) == len(set(edges)) and set(edges) == {(b, a) for a, b in edges}       # every edge twice, once each way
    volume = 0.0
    for f in faces:
        p = v[list(f)]
        flat = np.linalg.svd(p - p.mean(0))[1]
        assert flat[2] < 1e-9 * flat[0]
        volume += sum(np.dot(p[0] - solid.center_w, np.cross(p[k] - solid.center_w, p[k + 1] - solid.center_w)) for k in range(1, len(f) - 1)) / 6
    a, b, c = solid.half
    want = {"box": 8 * a * b * c, "sphere": 4 / 3 * np.pi * a**3, "cylinder": 2 * a * np.pi * b**2}[solid.kind]
    assert volume == pytest.approx(want, rel=0.09)           # positive: faces turn outward
    np.testing.assert_allclose(v.max(0), solid.skeleton().max(0), atol=0.05)


def test_preview_describes_the_beam_and_solids():
    p = scene_preview(shadow_demo())
    assert p.beam_ned.shape == (2, 37, 3) and p.array_ends_ned.shape == (2, 3)
    assert p.beam_ned[..., 2].min() >= -1e-9 and p.beam_ned[..., 2].max() <= p.water_depth_m + 1e-9
    reach = np.linalg.norm(p.beam_ned - np.array(p.sonar_ned_m), axis=-1)
    assert reach.max() <= p.record_range_m + 1e-9
    assert [len(t.faces) > 0 for t in p.targets] == [True, True, True, False]


SMALL = ["--set", "array.num_elements=16", "--set", "imaging.num_beams=24", "--set", "receiver.record_range_m=52",
         "--set", "imaging.min_range_m=49", "--set", "imaging.max_range_m=51", "-q"]


def test_compare_command(tmp_path, capsys):
    assert main(["compare", "golden_reference", "-m", "das,cf,slsc", "-o", str(tmp_path / "c"), *SMALL]) == 0
    rows = list(csv.DictReader(open(tmp_path / "c" / "comparison.csv", encoding="utf-8")))
    assert [r["method"] for r in rows] == ["das", "cf", "slsc"]
    assert rows[2]["level_error_db"] == "nan" and float(rows[1]["bearing_width_deg"]) < float(rows[0]["bearing_width_deg"])
    with np.load(tmp_path / "c" / "slsc.npz") as f:
        assert str(f["quantity"]) == "coherence" and f["level_db"].shape[1] == 24
    assert "beams per resolution cell" in capsys.readouterr().out
    assert main(["compare", "golden_reference", "-m", "nope", *SMALL]) == 2
    assert "unknown beamformer" in capsys.readouterr().err


def test_matlab_command_takes_a_recorded_ping(tmp_path, capsys):
    assert main(["run", "golden_reference", "-o", str(tmp_path / "ping"), *SMALL]) == 0
    out = tmp_path / "m"
    assert main(["matlab", str(tmp_path / "ping"), "-m", "mvdr,das", "-o", str(out), "--set",
                 "imaging.beamformer.diagonal_loading=0.7", "-q"]) == 0
    text = (out / "run_beamforming.m").read_text()
    assert "methods = {'mvdr', 'das'};" in text and "p.diagonal_loading = 0.7;" in text
    assert (out / "ping.mat").exists() and (out / "bf_mvdr.m").exists()
    assert main(["matlab", str(tmp_path / "ping"), "-o", str(out), "--set", "array.num_elements=8", "-q"]) == 2
    assert "only imaging fields" in capsys.readouterr().err


def test_beamformers_command(capsys):
    assert main(["beamformers"]) == 0
    text = capsys.readouterr().out
    assert "imaging.beamformer.diagonal_loading" in text and "ESPRIT" in text
