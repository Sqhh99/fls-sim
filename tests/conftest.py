import numpy as np
import pytest

from fls_sim.core.config import SimConfig
from fls_sim.core.config.presets import golden_reference


def merged(cfg: SimConfig, **sections) -> SimConfig:
    data = cfg.model_dump()
    for key, value in sections.items():
        data[key] = {**data[key], **value} if isinstance(value, dict) else value
    return SimConfig.model_validate(data)


@pytest.fixture
def small() -> SimConfig:
    """Fast scene: 16 elements, short record, small seafloor, one target."""
    return merged(golden_reference(), array={"num_elements": 16}, transmitter={"source_level_db": 200.0},
                  receiver={"record_range_m": 25.0}, imaging={"max_range_m": 25.0, "num_beams": 32},
                  reverberation={"enabled": True, "max_range_m": 20.0, "sector_deg": 100.0},
                  targets=[dict(id="T1", position_ned_m=(18.0, 3.0, 10.0), target_strength_db=0.0)],
                  compute={"backend": "auto"})


@pytest.fixture
def rng():
    return np.random.default_rng(7)
