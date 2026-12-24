"""Model files, built-in targets and the ray tests against meshes, checked against shapes with known answers."""

import json
import shutil
import struct

import numpy as np
import pytest

from conftest import merged
from fls_sim.core.api import LIBRARY, MeshError, export, inspect_model, load_ping, prepare, scene_preview, simulate, split_loops
from fls_sim.core.config import ConfigError, SimConfig, load_config, save_config
from fls_sim.core.config.models import TargetConfig
from fls_sim.core.config.presets import target_library
from fls_sim.core.engine import target_truth
from fls_sim.core.geometry import rays
from fls_sim.core.geometry.mesh import DRAWN_FACES, MODELS, clean
from fls_sim.core.geometry.model_files import read_model
from fls_sim.core.geometry.occlusion import Blocker, shadow_loops
from fls_sim.core.geometry.outline import join_loops, points_inside
from fls_sim.core.scene.targets import target_scatterers

CUBE = """# a box of 4 x 2 x 1
v 0 0 0\nv 4 0 0\nv 4 2 0\nv 0 2 0\nv 0 0 1\nv 4 0 1\nv 4 2 1\nv 0 2 1
g low
f 1 4 3 2\nf 1 2 6 5\nf 2 3 7 6
g high
f 3/1/1 4/2/1 8/3/1 7/4/1\nf 4 1 5 8\nf -4 -3 -2 -1
"""
TX = np.array([0.0, 0.0, 10.0])


def torus(n=60, m=30, big=2.0, small=0.6):
    a, b = np.meshgrid(np.linspace(0, 2 * np.pi, n, endpoint=False), np.linspace(0, 2 * np.pi, m, endpoint=False), indexing="ij")
    v = np.stack([(big + small * np.cos(b)) * np.cos(a), (big + small * np.cos(b)) * np.sin(a), small * np.sin(b)], -1)
    i = np.arange(n * m).reshape(n, m)
    p, q = np.roll(i, -1, 0), np.roll(i, -1, 1)
    s = np.roll(p, -1, 1)
    return v.reshape(-1, 3), np.concatenate([np.stack([i, p, s], -1).reshape(-1, 3), np.stack([i, s, q], -1).reshape(-1, 3)])


def obj_text(v, f) -> str:
    return "\n".join(["v " + " ".join(f"{q:.9g}" for q in p) for p in v] + ["f " + " ".join(str(i + 1) for i in t) for t in f])


def volume(mesh) -> float:
    a, b, c = (mesh.vertices[mesh.faces[:, k]] for k in range(3))
    return float(np.einsum("ki,ki->", a, np.cross(b, c)) / 6)


@pytest.fixture
def cube(tmp_path):
    p = tmp_path / "cube.obj"
    p.write_text(CUBE)
    return p


@pytest.fixture
def ring(tmp_path):
    p = tmp_path / "ring.obj"
    p.write_text(obj_text(*torus()))
    return p


# --------------------------------------------------------------------------- configuration

def test_built_in_targets_bring_their_defaults():
    for key, item in LIBRARY.items():
        t = TargetConfig(id="a", shape=key)
        assert (t.dimensions_m, t.target_strength_db, t.echo_model) == (item.dimensions_m, item.target_strength_db, "highlights")
    t = TargetConfig(id="a", shape="fish", target_strength_db=-50, echo_model="point")
    assert (t.target_strength_db, t.echo_model) == (-50, "point")


@pytest.mark.parametrize("fields,reason", [
    (dict(shape="mesh"), "mesh_file is empty"), (dict(shape="mesh", mesh_file="a.fbx"), "must be .obj or .stl"),
    (dict(shape="mesh", mesh_file="a.obj", mesh_up="-x"), "different axes"), (dict(shape="fish", mesh_file="a.obj"), "needs shape"),
    (dict(shape="mesh", mesh_file="a.obj", mesh_scale=0), "greater than 0"), (dict(shape="whale"), "'fish'")])
def test_impossible_targets_are_rejected(fields, reason):
    with pytest.raises(ValueError, match=reason):
        TargetConfig(id="a", **fields)


@pytest.mark.parametrize("suffix", ["yaml", "json"])
def test_a_scene_folder_can_be_moved(tmp_path, monkeypatch, suffix):
    here, there = tmp_path / "here", tmp_path / "there"
    (here / "models").mkdir(parents=True)
    (here / "models" / "cube.obj").write_text(CUBE)
    cfg = SimConfig(targets=[dict(id="A", shape="mesh", mesh_file=str(here / "models" / "cube.obj"))])
    save_config(cfg, here / f"c.{suffix}")
    assert "models/cube.obj" in (here / f"c.{suffix}").read_text() and str(here) not in (here / f"c.{suffix}").read_text()
    monkeypatch.chdir("/")
    assert load_config(here / f"c.{suffix}") == SimConfig(targets=[dict(
        id="A", shape="mesh", mesh_file=str((here / "models" / "cube.obj").resolve()))])
    shutil.move(here, there)
    t = load_config(there / f"c.{suffix}").targets[0]
    assert Blocker.from_target(t).half == pytest.approx([0.5, 0.25, 0.125])
    save_config(load_config(there / f"c.{suffix}"), tmp_path / f"outside.{suffix}")
    assert load_config(tmp_path / f"outside.{suffix}").targets[0].mesh_file == t.mesh_file


def test_a_broken_target_list_is_still_reported(tmp_path):
    for text in ("targets: 3", "targets: [3]", "targets: [{id: A, shape: mesh, mesh_file: 5}]", "targets: [{id: A, shape: [1]}]"):
        (tmp_path / "bad.yaml").write_text(text)
        with pytest.raises(ConfigError):
            load_config(tmp_path / "bad.yaml")


# --------------------------------------------------------------------------- files

def test_obj_with_polygons_groups_and_relative_indices(cube):
    raw = read_model(cube)
    assert len(raw.faces) == 12 and [raw.groups[i] for i in raw.group] == ["low"] * 6 + ["high"] * 6
    mesh = clean(raw.vertices, raw.faces)
    assert mesh.solid.all() and volume(mesh) == pytest.approx(8) and mesh.areas.sum() == pytest.approx(28)


def test_stl_text_and_binary_give_the_same_mesh(tmp_path, cube):
    raw = read_model(cube)
    corners = raw.vertices[raw.faces]
    text = "solid x\n" + "".join("facet normal 0 0 0\nouter loop\n" + "".join("vertex {} {} {}\n".format(*p) for p in t)
                                 + "endloop\nendfacet\n" for t in corners) + "endsolid x\n"
    (tmp_path / "a.stl").write_text(text)
    # Many programs start binary files with the word that marks text files.
    data = b"solid".ljust(80) + struct.pack("<I", 12) + b"".join(struct.pack("<12fH", 0, 0, 0, *t.ravel(), 0) for t in corners)
    (tmp_path / "b.STL").write_bytes(data)
    for name in ("a.stl", "b.STL"):
        info = inspect_model(tmp_path / name)
        assert info.size == pytest.approx((4, 2, 1)) and info.triangles == 12 and info.closed


def test_concave_polygons_are_split_inside_their_outline(tmp_path):
    star = [(0, 0), (4, 0), (4, 3), (3, 3), (3, 1), (1, 1), (1, 3), (0, 3)]          # a U with an area of 8
    for order, axes in ((1, (0, 1)), (-1, (0, 2)), (1, (1, 2))):
        v = np.zeros((8, 3))
        v[:, axes] = star[::order]
        (tmp_path / "u.obj").write_text(obj_text(v, [range(8)]))
        raw = read_model(tmp_path / "u.obj")
        assert len(raw.faces) == 6 and clean(raw.vertices, raw.faces).areas.sum() == pytest.approx(8)


@pytest.mark.parametrize("name,data,reason", [
    ("a.obj", b"", "no faces"), ("a.obj", b"v 0 0\n", "line 1"), ("a.obj", b"v 0 0 0\nf 1 2 3\n", "line 2"),
    ("a.obj", b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 0 1 2\n", "line 4"), ("a.obj", b"v 0 0 0\nv 1 0 0\nv 0 nan 0\nf 1 2 3\n", "finite"),
    ("a.obj", b"v 0 0 0\nv 1 0 0\nv 2 0 0\nf 1 2 3\n", "no surface"), ("a.obj", bytes(range(256)) * 9, "no faces"),
    ("a.stl", b"", "not an STL"), ("a.stl", bytes(80) + struct.pack("<I", 9) + bytes(50), "cut short"),
    ("a.stl", bytes(80) + struct.pack("<I", 2**31), "cut short"), ("a.stl", b"solid\nvertex 0 0 x", "three numbers"),
    ("a.stl", b"solid\nvertex 0 0 1\n", "inside a triangle"), ("a.stl", b"solid nothing here\nendsolid\n", "no faces"),
    ("a.glb", b"glTF", "only .obj and .stl")])
def test_unusable_files_say_why(tmp_path, name, data, reason):
    (tmp_path / name).write_bytes(data)
    with pytest.raises(MeshError, match=reason):
        inspect_model(tmp_path / name)


def test_a_missing_file_names_the_target(tmp_path):
    cfg = SimConfig(targets=[dict(id="LOST", shape="mesh", mesh_file=str(tmp_path / "no.obj"))])
    with pytest.raises(MeshError, match="target LOST: cannot read"):
        scene_preview(cfg)


def test_an_edited_file_is_read_again(cube):
    t = TargetConfig(id="a", shape="mesh", mesh_file=str(cube), mesh_fit="scale")
    assert Blocker.from_target(t).half[0] == 2
    cube.write_text(CUBE.replace("v 4 ", "v 40 "))
    assert Blocker.from_target(t).half[0] == 20


# --------------------------------------------------------------------------- cleaning and placing

def test_mixed_winding_is_repaired_and_open_surfaces_are_recognized(rng):
    v, f = torus()
    f = np.where(rng.random(len(f))[:, None] < 0.5, f[:, ::-1], f)
    inner = v * 0.1 + [9, 0, 0]
    mesh = clean(np.concatenate([v, inner]), np.concatenate([f, f + len(v)]))
    assert mesh.solid.all()
    assert volume(mesh) == pytest.approx(1.001 * 2 * np.pi**2 * 2 * 0.36, rel=0.01)       # positive: normals point out
    part = clean(np.concatenate([v, inner]), np.concatenate([f[5:], f + len(v)]))
    assert part.solid.sum() == len(f)                            # only the ring with a hole counts as open


@pytest.mark.parametrize("forward,up,want", [
    ("x", "z", (4, 2, 1)), ("y", "z", (2, 4, 1)), ("-z", "y", (1, 4, 2)), ("x", "-y", (4, 1, 2))])
def test_axes_of_the_file(cube, tmp_path, forward, up, want):
    assert inspect_model(cube, forward, up).size == pytest.approx(want)
    t = TargetConfig(id="a", position_ned_m=(0, 0, 0), shape="mesh", mesh_file=str(cube), mesh_forward=forward, mesh_up=up, mesh_fit="scale")
    mesh = Blocker.from_target(t).surface
    assert volume(mesh) == pytest.approx(8)                      # a rotation, not a mirror image
    marked = tmp_path / "arrow.obj"                              # a spike along the forward axis and a shorter one up
    ahead, top = ((-1 if q[0] == "-" else 1) * np.eye(3)["xyz".index(q[-1])] for q in (forward, up))
    marked.write_text(obj_text([[0, 0, 0], 4 * ahead, 2 * top, np.cross(ahead, top)], [(0, 1, 2), (0, 2, 3), (0, 3, 1), (1, 3, 2)]))
    v = Blocker.from_target(t.model_copy(update={"mesh_file": str(marked)})).surface.vertices
    v = v[np.lexsort((v[:, 2], v[:, 0]))]                        # north is forward, east is starboard, down is positive
    assert np.ptp(v, axis=0) == pytest.approx((4, 1, 2)) and v[-1] == pytest.approx((2, -0.5, 1))
    assert v[0] == pytest.approx((-2, -0.5, -1))                 # the upward spike has the smallest depth


def test_size_pivot_and_attitude(cube):
    def solid(**kw):
        return Blocker.from_target(TargetConfig(id="a", position_ned_m=(10, 0, 20), shape="mesh", mesh_file=str(cube), **kw))

    assert solid(dimensions_m=(1, 9, 9)).half * 2 == pytest.approx([1, 0.5, 0.25])
    assert solid(dimensions_m=(1, 9, 5), mesh_fit="dimensions").half * 2 == pytest.approx([1, 9, 5])
    assert solid(mesh_fit="scale", mesh_scale=0.001).half * 2 == pytest.approx([0.004, 0.002, 0.001])
    v = solid(mesh_fit="scale", mesh_pivot="bottom", heading_deg=90).mesh()[0]
    assert (v[:, 2].min(), v[:, 2].max()) == pytest.approx((19, 20)) and np.ptp(v[:, 1]) == pytest.approx(4)
    v = solid(mesh_fit="scale", pitch_deg=90).mesh()[0]          # standing on its tail
    assert np.ptp(v[:, 2]) == pytest.approx(4) and np.ptp(v[:, 0]) == pytest.approx(1)
    v = solid(mesh_fit="scale", mesh_pivot="bottom", roll_deg=90).mesh()[0]
    assert (v[:, 1].min(), v[:, 1].max()) == pytest.approx((0, 1))         # starboard went down, so the top points to starboard


# --------------------------------------------------------------------------- rays

def brute_force(mesh, o, d, limit):
    t = mesh.vertices[mesh.faces]
    e1, e2, s = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0], o - t[:, 0]
    out = np.zeros(len(d), bool)
    for i, ray in enumerate(d):
        with np.errstate(divide="ignore", invalid="ignore"):
            p, q = np.cross(ray, e2), np.cross(s, e1)
            det = (e1 * p).sum(1)
            u, v, at = (s * p).sum(1) / det, q @ ray / det, (e2 * q).sum(1) / det
            out[i] = np.any((u >= 0) & (v >= 0) & (u + v <= 1) & (at > 0) & (at < limit))
    return out


@pytest.mark.parametrize("shape", ["torus", "box", *LIBRARY])
def test_tree_agrees_with_brute_force(shape, rng):
    if shape in LIBRARY:
        mesh = Blocker.from_target(TargetConfig(id="a", shape=shape, dimensions_m=(4, 1.5, 1.5))).surface
    else:
        v, f = torus()
        mesh = clean(v, f) if shape == "torus" else clean(*box_mesh((4, 2, 1)))
    o = np.array([-7.0, 1.0, -2.5])
    d = rng.normal(0, 1.2, (1500, 3)) * [1.5, 1, 0.6] - o
    d[:3] = np.eye(3) * 20                                       # along the axes, with zeros in the direction
    want = brute_force(mesh, o, d, 1.0)
    assert 100 < want.sum() < 1400
    np.testing.assert_array_equal(mesh.tree.blocked(o, d, 1.0, use_numba=False), want)
    np.testing.assert_array_equal(mesh.tree.blocked(o, d, 1.0), want)


def box_mesh(size):
    v = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * np.array(size) / 2
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return v, np.array([t for a, b, c, d in f for t in ((a, b, c), (a, c, d))])


def test_a_box_as_a_model_equals_the_box(tmp_path, rng):
    (tmp_path / "b.obj").write_text(obj_text(*box_mesh((2, 1, 1.5))))
    same = dict(id="a", position_ned_m=(30, 4, 18.7), dimensions_m=(2, 1, 1.5), heading_deg=35, pitch_deg=10, roll_deg=-20)
    box = Blocker.from_target(TargetConfig(shape="box", **same))
    model = Blocker.from_target(TargetConfig(shape="mesh", mesh_file=str(tmp_path / "b.obj"), **same))
    p = np.array([30, 4, 18.7]) * rng.uniform(0.6, 2, (5000, 1)) + rng.normal(0, 0.9, (5000, 3))
    # Points inside the solid lie behind its front in both cases.
    np.testing.assert_array_equal(model.blocks(TX, p), box.blocks(TX, p))
    (a,), (b,) = shadow_loops(box, TX, 20.0, 100.0), shadow_loops(model, TX, 20.0, 100.0)
    assert np.concatenate([a.min(0), a.max(0)]) == pytest.approx(np.concatenate([b.min(0), b.max(0)]), abs=0.1)
    (a,), (b,) = (s.silhouettes(lambda q: q[:, :2]) for s in (box, model))
    assert np.concatenate([a.min(0), a.max(0)]) == pytest.approx(np.concatenate([b.min(0), b.max(0)]), abs=0.02)


def test_numba_is_optional(monkeypatch, rng):
    mesh = clean(*torus())
    d = rng.normal(0, 2, (500, 3)) + [8, 0, 0]
    want = mesh.tree.blocked(np.array([-8.0, 0, 0]), d, 1.0)
    monkeypatch.setattr(rays, "_numba", lambda: None)
    np.testing.assert_array_equal(mesh.tree.blocked(np.array([-8.0, 0, 0]), d, 1.0), want)


# --------------------------------------------------------------------------- outlines

def test_the_hole_of_a_ring_stays_open(ring, rng):
    t = TargetConfig(id="a", position_ned_m=(12, 0, 15), shape="mesh", mesh_file=str(ring), mesh_fit="scale")
    s = Blocker.from_target(t)
    outer, inner = s.silhouettes(lambda q: q[:, :2])
    for loop, radius in ((outer, 2.6), (inner, 1.4)):
        assert np.linalg.norm(loop - [12, 0], axis=1) == pytest.approx(radius, rel=0.02)
    # Its shadow, seen steeply from above, has a hole as well: compare with single rays.
    tx = np.array([0.0, 0.0, 2.0])
    loops = shadow_loops(s, tx, 20.0, 60.0)
    assert len(loops) == 2
    p = np.column_stack([rng.uniform(8, 32, 6000), rng.uniform(-6, 6, 6000), np.full(6000, 20.0)])
    dark, inside = s.blocks(tx, p), np.zeros(6000, bool)
    for q in loops:
        inside ^= points_inside(p[:, 0], p[:, 1], q)
    assert dark.sum() > 500 and np.mean(dark != inside) < 0.02 * dark.mean()
    back = split_loops(join_loops(loops))
    assert len(back) == 2 and all(np.array_equal(a, b) for a, b in zip(back, loops))
    assert split_loops(np.empty((0, 2))) == [] and len(join_loops([])) == 0


# --------------------------------------------------------------------------- highlights

@pytest.mark.parametrize("shape", [*LIBRARY, "mesh"])
@pytest.mark.parametrize("heading", [0.0, 70.0, -160.0])
def test_highlights_keep_the_target_strength_and_are_visible(shape, heading, ring):
    t = TargetConfig(id="a", shape=shape, position_ned_m=(20, 3, 17), heading_deg=heading, dimensions_m=(4, 1.3, 1.4), echo_model="highlights",
                     target_strength_db=-7.0, num_highlights=400, mesh_file=str(ring) if shape == "mesh" else None)
    b = target_scatterers(t, [], TX, 1500.0, np.random.default_rng(5))
    assert len(b) == 400 and np.sum(np.abs(b.amp) ** 2) == pytest.approx(10**-0.7)
    solid = Blocker.from_target(t)
    assert not solid.blocks(TX, b.pos_w).any()                   # nothing sits behind another part of the target
    assert solid.blocks(TX, b.pos_w + 0.01 * (b.pos_w - TX) / np.linalg.norm(b.pos_w - TX, axis=1)[:, None]).mean() > 0.95
    again = target_scatterers(t, [], TX, 1500.0, np.random.default_rng(5))
    assert np.array_equal(again.pos_w, b.pos_w) and np.array_equal(again.amp, b.amp)


def test_echo_weights_move_energy_to_their_region():
    t = TargetConfig(id="a", shape="diver", position_ned_m=(20, 0, 16), heading_deg=90, num_highlights=20000)
    solid = Blocker.from_target(t)
    pos, gain = solid.lit_surface(TX, 20000, np.random.default_rng(1))
    z = ((pos - solid.center_w) @ solid.rot_wl)[:, 2]
    tank = gain > 1.0001                                         # a cosine alone never exceeds 1
    assert tank.any() and z[tank].max() < 0                      # on the back, which is up
    assert set(np.unique(solid.surface.weights)) == {1.0, LIBRARY["diver"].weights["tank"]}


def test_an_open_surface_echoes_from_both_sides(tmp_path):
    (tmp_path / "sheet.obj").write_text("v 0 -1 -1\nv 0 1 -1\nv 0 1 1\nv 0 -1 1\nf 1 2 3 4\n")
    for heading in (0, 180):
        t = TargetConfig(id="a", position_ned_m=(20, 0, 10), heading_deg=heading, shape="mesh", mesh_file=str(tmp_path / "sheet.obj"),
                         mesh_fit="scale", echo_model="highlights")
        assert len(target_scatterers(t, [], TX, 1500.0, np.random.default_rng(0))) == 200
        assert len(Blocker.from_target(t).mesh()[1]) == 4        # drawn from both sides


def test_a_projector_inside_a_model_is_an_error_and_not_a_hang(cube):
    t = TargetConfig(id="S", shape="mesh", mesh_file=str(cube), echo_model="highlights", position_ned_m=(0, 0, 10), dimensions_m=(4, 1, 1))
    with pytest.raises(MeshError, match="target S: the projector sees no part"):
        target_scatterers(t, [], TX, 1500.0, np.random.default_rng(0))


# --------------------------------------------------------------------------- built-in models

@pytest.mark.parametrize("key", LIBRARY)
def test_built_in_models_are_sound(key):
    item = LIBRARY[key]
    raw, info = read_model(MODELS / item.model), inspect_model(MODELS / item.model)
    assert info.closed and info.triangles < 3000 and info.size == pytest.approx(item.dimensions_m, rel=1e-3)
    assert set(item.weights) <= set(raw.groups)
    # The file itself is wound outward, not only the cleaned mesh.
    a, b, c = (raw.vertices[raw.faces[:, k]] for k in range(3))
    assert np.einsum("ki,ki->", a, np.cross(b, c)) / 6 == pytest.approx(volume(clean(raw.vertices, raw.faces)), rel=1e-6)
    half = raw.vertices[:, 1]
    assert half.max() == pytest.approx(-half.min(), rel=1e-3)    # port and starboard are alike in width
    text = (MODELS / item.model).read_text()
    assert "GPL-3.0" in text and item.model in (MODELS / "README.md").read_text()


def test_large_models_are_drawn_with_fewer_faces(tmp_path):
    (tmp_path / "big.obj").write_text(obj_text(*torus(260, 100)))
    t = TargetConfig(id="a", position_ned_m=(20, 0, 15), shape="mesh", mesh_file=str(tmp_path / "big.obj"), dimensions_m=(6, 1, 1), heading_deg=30)
    solid = Blocker.from_target(t)
    v, f = solid.mesh()
    assert len(solid.surface.faces) == 52000 and 300 < len(f) <= DRAWN_FACES
    full = solid._world(solid.surface.vertices)
    np.testing.assert_allclose([v[f].min((0, 1)), v[f].max((0, 1))], [full.min(0), full.max(0)], atol=0.15)


# --------------------------------------------------------------------------- whole scenes

def test_preview_and_truth_describe_the_models(tmp_path, small, ring):
    cfg = merged(small, targets=[
        dict(id="F", shape="fish", position_ned_m=(14, 0, 18)), dict(id="P", position_ned_m=(15, 4, 12)),
        dict(id="R", shape="mesh", mesh_file=str(ring), position_ned_m=(10, 2, 18), echo_model="highlights", dimensions_m=(3, 1, 1))])
    p = scene_preview(cfg)
    assert [len(t.faces) > 0 for t in p.targets] == [True, False, True]
    ping = simulate(cfg)
    fish, point, model = ping.truth.targets
    assert (fish.shape, fish.size_m, fish.model["file"]) == ("fish", pytest.approx([0.6, 0.1, 0.2]), "fish.obj")
    assert (point.shape, point.size_m, point.model) == ("point", None, None)
    assert model.model == {"file": "ring.obj", "triangles": 3600, "closed": True} and len(model.shadow_loops) == 2
    export(ping, cfg, folder=tmp_path / "out")
    back, again = load_ping(tmp_path / "out")
    assert again == cfg and [t.model for t in back.truth.targets] == [fish.model, None, model.model]
    assert [len(q) for q in back.truth.targets[2].shadow_loops] == [len(q) for q in model.shadow_loops]
    # Files from before this version have none of the new fields.
    old = json.loads((tmp_path / "out" / "ground_truth.json").read_text())
    for t in old["targets"]:
        for key in ("shape", "size_m", "model", "shadow_parts_ne_m"):
            del t[key]
    (tmp_path / "out" / "ground_truth.json").write_text(json.dumps(old))
    assert load_ping(tmp_path / "out")[0].truth.targets[2].shadow_parts_ne_m == []


def test_a_relative_model_path_survives_an_export(tmp_path, small, monkeypatch):
    (tmp_path / "cube.obj").write_text(CUBE)
    monkeypatch.chdir(tmp_path)
    cfg = merged(small, targets=[dict(id="A", shape="mesh", mesh_file="cube.obj", position_ned_m=(14, 0, 18))])
    export(simulate(cfg), cfg, folder=tmp_path / "deep" / "out")
    t = load_ping(tmp_path / "deep" / "out")[1].targets[0]
    assert Blocker.from_target(t).half[0] == 0.5


def test_a_model_hides_what_lies_behind_it():
    cfg = merged(target_library(), targets=[dict(id="S", shape="ship", position_ned_m=(20, 0, 11), heading_deg=90),
                                            dict(id="P", position_ned_m=(30, 0, 11.5))])
    setup = prepare(cfg)
    assert target_truth(setup, 1).occluded and not target_truth(setup, 0).occluded
    hidden = target_scatterers(cfg.targets[1], setup.blockers, setup.plan.tx_w, 1500.0, np.random.default_rng(0))
    assert not np.any(hidden.amp) and scene_preview(cfg).targets[1].hidden_by == "S"
