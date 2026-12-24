"""Built-in scenarios. The files in ``configs/`` are written from these."""

from __future__ import annotations

from .models import SimConfig


def baseline() -> SimConfig:
    """128 elements, 100 kHz / 20 kHz / 5 ms LFM at 500 kHz over a reverberant seafloor."""
    return SimConfig()


def golden_reference() -> SimConfig:
    """One point target in white noise. The source level is low enough to measure noise against the peak."""
    return SimConfig.model_validate(dict(
        name="golden_reference",
        transmitter=dict(source_level_db=165.0, horizontal_sector_deg=None),
        reverberation=dict(enabled=False),
        targets=[dict(id="T1", name="Golden target", position_ned_m=(50.0, 0.0, 10.0), target_strength_db=-10.0)],
        receiver=dict(record_range_m=60.0),
        noise_field=dict(coherence="white"),
        imaging=dict(max_range_m=60.0),
    ))


def shadow_demo() -> SimConfig:
    """Box, sphere and cylinder on the seafloor plus one midwater point target."""
    return SimConfig.model_validate(dict(
        name="shadow_demo",
        targets=[
            dict(id="BOX", name="Container", position_ned_m=(30.0, -7.0, 19.0), target_strength_db=-20.0, shape="box",
                 dimensions_m=(2.0, 4.0, 2.0), heading_deg=-20.0, echo_model="highlights"),
            dict(id="SPH", name="Boulder", position_ned_m=(38.0, 6.0, 19.2), target_strength_db=-25.0, shape="sphere",
                 dimensions_m=(1.6, 1.6, 1.6), echo_model="highlights"),
            dict(id="CYL", name="Pipe section", position_ned_m=(24.0, 13.0, 19.6), target_strength_db=-25.0,
                 shape="cylinder", dimensions_m=(4.0, 0.8, 0.8), heading_deg=110.0, echo_model="highlights"),
            dict(id="PT", name="Midwater point", position_ned_m=(45.0, -22.0, 12.0), target_strength_db=-25.0),
        ],
        receiver=dict(record_range_m=60.0),
        reverberation=dict(max_range_m=60.0),
        imaging=dict(max_range_m=60.0, array_shading="taylor", range_window="hann", num_beams=384),
    ))


def target_library() -> SimConfig:
    """Wreck, diver and fish from the built-in models over a reverberant seafloor."""
    return SimConfig.model_validate(dict(
        name="target_library",
        targets=[
            dict(id="WRECK", name="Sunken vessel", shape="ship", position_ned_m=(42.0, 9.0, 17.75), heading_deg=55.0,
                 roll_deg=8.0, target_strength_db=-5.0, num_highlights=1500),
            dict(id="DIVER", name="Diver", shape="diver", position_ned_m=(24.0, -5.0, 18.2), heading_deg=70.0, pitch_deg=5.0,
                 velocity_ned_mps=(0.1, 0.4, 0.0)),
            dict(id="FISH1", name="Large fish", shape="fish", position_ned_m=(19.0, 4.5, 18.8), heading_deg=100.0,
                 dimensions_m=(1.2, 0.2, 0.4), target_strength_db=-26.0),
            dict(id="FISH2", name="Fish", shape="fish", position_ned_m=(21.0, 2.0, 18.9), heading_deg=80.0),
        ],
        receiver=dict(record_range_m=60.0),
        reverberation=dict(max_range_m=60.0),
        imaging=dict(max_range_m=60.0, array_shading="taylor", range_window="hann", num_beams=384),
    ))


PRESETS = {"baseline": baseline, "golden_reference": golden_reference, "shadow_demo": shadow_demo,
           "target_library": target_library}
