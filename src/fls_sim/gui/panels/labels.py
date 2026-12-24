"""Readable names for configuration fields and choices."""

from __future__ import annotations

from ...core.api import ALGORITHMS, LIBRARY, algorithms_using
from ..i18n import tr

LABELS = {
    "position_ned_m": "Position", "velocity_ned_mps": "Velocity", "roll_deg": "Roll", "pitch_deg": "Pitch",
    "yaw_deg": "Heading", "kind": "Type", "num_elements": "Elements", "spacing_m": "Spacing", "table_csv": "Element table",
    "mount_offset_frd_m": "Mounting offset", "mount_rpy_deg": "Mounting angles", "exponent": "Cosine exponent",
    "width_m": "Element width", "offset_array_m": "Projector offset", "horizontal_sector_deg": "Horizontal sector",
    "horizontal_rolloff_deg": "Sector edge width", "vertical_beamwidth_deg": "Vertical beamwidth",
    "vertical_tilt_deg": "Vertical tilt", "center_frequency_hz": "Center frequency", "bandwidth_hz": "Bandwidth",
    "duration_s": "Pulse duration", "sample_rate_hz": "Sampling rate", "taper": "Taper fraction",
    "sound_speed_mps": "Sound speed", "temperature_c": "Temperature", "salinity_ppt": "Salinity", "ph": "pH",
    "water_depth_m": "Water depth", "wind_speed_mps": "Wind speed", "self_noise_db": "Self-noise", "lambert_db": "Lambert coefficient",
    "scatterers_per_cell": "Scatterers per cell", "amplitude": "Scatterer amplitude", "statistics": "Speckle",
    "k_shape": "K shape", "k_patch_range_m": "Patch size, range", "k_patch_sin": "Patch size, sin bearing",
    "min_range_m": "Nearest range", "max_range_m": "Farthest range", "sector_deg": "Sector width",
    "shadow_mode": "Shadow", "id": "ID", "target_strength_db": "Target strength", "dimensions_m": "Length, width, height",
    "heading_deg": "Heading", "num_highlights": "Highlights", "gain_error_db_rms": "Gain error",
    "phase_error_deg_rms": "Phase error", "position_error_m_rms": "Position error", "random_dead_count": "Random dead",
    "random_noisy_count": "Random noisy", "noisy_excess_db": "Extra noise", "offset_db": "Offset G0",
    "spreading": "Spreading k", "include_absorption": "Add absorption", "min_gain_db": "Lowest gain",
    "max_gain_db": "Highest gain", "curve_csv": "Curve file", "full_scale_v": "Full scale (peak)", "bits": "Bit depth",
    "sensitivity_db": "Sensitivity", "fixed_gain_db": "Fixed gain", "record_range_m": "Recorded range",
    "bandpass_enabled": "Bandpass filter", "bandpass_hz": "Bandpass edges", "bandpass_order": "Filter order",
    "iq_enabled": "Produce IQ", "iq_sample_rate_hz": "IQ sampling rate", "custom_csv": "Coherence matrix",
    "correlated_fraction": "Correlated share", "band_hz": "Noise band", "memory_cap_mb": "Memory limit",
    "tolerance": "Kernel tolerance", "single_precision_accumulation": "Single precision sums", "num_beams": "Beams",
    "range_step_m": "Range step", "array_shading": "Array shading", "taylor_sll_db": "Sidelobe level",
    "range_window": "Range window", "seed": "Random seed", "name": "Name", "source_level_db": "Source level",
    "beamformer": "Beamformer", "method": "Algorithm", "shaded_window": "Window", "shaded_sll_db": "Sidelobe level",
    "fft_wideband": "Wideband steering", "fft_padding": "FFT padding", "subband_count": "Subbands",
    "subband_zones": "Focus zones", "cf_exponent": "CF exponent", "gcf_cutoff": "Cutoff M0",
    "pcf_sensitivity": "Phase sensitivity", "scf_exponent": "SCF exponent", "wiener_exponent": "Noise exponent",
    "pdas_root": "Root p", "slsc_max_lag": "Largest lag", "slsc_kernel": "Range kernel", "nsi_offset": "Weight offset",
    "rl_iterations": "Iterations", "clean_iterations": "Components", "clean_gain": "Loop gain",
    "clean_beam": "Clean beam width", "lca_steering": "Window steering", "adaptive_channels": "Channels",
    "subarray_fraction": "Subarray length", "range_average": "Range averaging", "forward_backward": "Forward-backward",
    "diagonal_loading": "Diagonal loading", "rcb_uncertainty": "Steering uncertainty", "esb_threshold": "Eigenvalue threshold",
    "subspace_sources": "Echoes per point", "imap_iterations": "Iterations", "iaa_iterations": "Iterations",
    "sbl_iterations": "Iterations", "sbl_noise_db": "Assumed noise", "l1_weight": "Sparsity weight",
    "l1_iterations": "Iterations", "omp_sources": "Echoes per row",
    "mesh_file": "Model file", "mesh_forward": "Forward axis", "mesh_up": "Up axis", "mesh_fit": "Size from",
    "mesh_scale": "Meters per unit", "mesh_pivot": "Position marks",
}

CHOICES = {
    "ula": "Linear array", "table": "Coordinate table", "omni": "Omnidirectional", "cosine": "Cosine", "piston": "Piston",
    "lfm": "LFM", "hfm": "HFM", "cw": "CW", "up": "Up", "down": "Down", "francois_garrison": "Francois-Garrison",
    "thorp": "Thorp", "none": "None", "gaussian": "Complex Gaussian", "unit": "Equal, random phase", "rayleigh": "Rayleigh",
    "k": "K-distributed", "transmit": "Outgoing ray", "two_way": "Outgoing and return rays", "off": "Off",
    "point": "Point", "sphere": "Sphere", "box": "Box", "cylinder": "Cylinder", "highlights": "Highlight cloud",
    "horizontal": "Horizontal", "vertical": "Vertical", "white": "White", "isotropic": "Isotropic", "custom": "Custom matrix",
    "auto": "Automatic", "torch": "PyTorch (GPU)", "numba": "Numba (CPU)", "numpy": "NumPy (CPU)",
    "first_order": "1 + 2v/c", "exact": "(c + v)/(c - v)", "hann": "Hann", "taylor": "Taylor",
    "hamming": "Hamming", "blackman": "Blackman", "chebyshev": "Chebyshev", **{a.key: a.name for a in ALGORITHMS.values()},
    "mesh": "3D model file", "length": "Length, keep proportions", "dimensions": "Length, width and height",
    "scale": "Units of the file", "center": "Center", "bottom": "Middle of the underside",
    **{q: q.replace("-", "\u2212").upper() for q in ("x", "-x", "y", "-y", "z", "-z")}, **{t.key: t.name for t in LIBRARY.values()},
}

# Text shown when an optional number is switched off.
EMPTY = {
    "spacing_m": "half a wavelength", "sound_speed_mps": "from T, S and depth", "horizontal_sector_deg": "omnidirectional",
    "vertical_beamwidth_deg": "omnidirectional", "self_noise_db": "none", "range_step_m": "a third of the range cell",
}

AXES = {
    "position_ned_m": ("North", "East", "Depth"), "velocity_ned_mps": ("North", "East", "Down"),
    "mount_offset_frd_m": ("Fwd", "Stbd", "Down"), "mount_rpy_deg": ("Roll", "Pitch", "Yaw"),
    "offset_array_m": ("Fwd", "Stbd", "Down"), "dimensions_m": ("Length", "Width", "Height"),
    "position_error_m_rms": ("Fwd", "Stbd", "Down"), "bandpass_hz": ("Low", "High"), "band_hz": ("Low", "High"),
}

_SOLIDS = {"sphere", "box", "cylinder", "mesh", *LIBRARY}

# field path -> (controlling path, values for which the field matters)
SHOW_WHEN = {
    ("array", "num_elements"): (("array", "kind"), {"ula"}), ("array", "spacing_m"): (("array", "kind"), {"ula"}),
    ("array", "table_csv"): (("array", "kind"), {"table"}),
    ("array", "pattern", "exponent"): (("array", "pattern", "kind"), {"cosine"}),
    ("array", "pattern", "width_m"): (("array", "pattern", "kind"), {"piston"}),
    ("waveform", "bandwidth_hz"): (("waveform", "kind"), {"lfm", "hfm"}),
    ("waveform", "sweep"): (("waveform", "kind"), {"lfm", "hfm"}),
    ("reverberation", "k_shape"): (("reverberation", "statistics"), {"k"}),
    ("reverberation", "k_patch_range_m"): (("reverberation", "statistics"), {"k"}),
    ("reverberation", "k_patch_sin"): (("reverberation", "statistics"), {"k"}),
    ("noise_field", "custom_csv"): (("noise_field", "coherence"), {"custom"}),
    ("noise_field", "correlated_fraction"): (("noise_field", "coherence"), {"isotropic", "custom"}),
    ("imaging", "taylor_sll_db"): (("imaging", "array_shading"), {"taylor", "chebyshev"}),
    **{("imaging", "beamformer", p): (("imaging", "beamformer", "method"), algorithms_using(p))
       for a in ALGORITHMS.values() for p in a.params},
    ("imaging", "beamformer", "shaded_sll_db"): (("imaging", "beamformer", "shaded_window"), {"taylor", "chebyshev"}),
    ("compute", "device"): (("compute", "backend"), {"torch"}),
    ("target", "dimensions_m"): (("target", "shape"), _SOLIDS),
    **{("target", k): (("target", "shape"), _SOLIDS - {"sphere"}) for k in ("heading_deg", "pitch_deg", "roll_deg")},
    **{("target", f"mesh_{k}"): (("target", "shape"), {"mesh"}) for k in ("file", "forward", "up", "fit", "pivot")},
    ("target", "mesh_scale"): (("target", "mesh_fit"), {"scale"}),
    ("target", "cylinder_axis"): (("target", "shape"), {"cylinder"}),
    ("target", "echo_model"): (("target", "shape"), _SOLIDS),
    ("target", "num_highlights"): (("target", "echo_model"), {"highlights"}),
}
# field path -> values of other fields that together make the field pointless
HIDE_WHEN = {("target", "dimensions_m"): {("target", "shape"): "mesh", ("target", "mesh_fit"): "scale"}}

_UNITS = {"uPa": "μPa", "degC": "°C", "deg": "°", "m^2": "m²", "^2/Hz": "²/Hz"}


def label(name: str) -> str:
    return tr(LABELS.get(name) or name.replace("_", " ").capitalize())


def choice(value: object) -> str:
    return tr(CHOICES.get(value, value), "choice") if isinstance(value, str) else str(value)


def unit(raw: str) -> str:
    for a, b in _UNITS.items():
        raw = raw.replace(a, b)
    return raw


def short_unit(raw: str) -> str:
    """Unit that fits inside an editor; the full unit is in the tooltip."""
    return unit(raw).split(" re ")[0]
