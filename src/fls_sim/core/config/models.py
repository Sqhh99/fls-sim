"""Validated configuration models.

Every field carries its unit, limits and a description. The GUI builds its editors from
these models, so the YAML file and the interface can never disagree about units or limits.

Frames
------
World  : NED (north, east, down), metres.
Body   : FRD (forward, starboard, down), metres.
Array  : x along the look direction, y along the array axis (starboard), z down.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .library import LIBRARY

SCHEMA_VERSION = 1
MESH_FORMATS = (".obj", ".stl")

Vec3 = tuple[float, float, float]


def _f(default, unit: str, description: str, **kw):
    """Field with a unit that the GUI and the docs can read."""
    return Field(default, description=description, json_schema_extra={"unit": unit}, **kw)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class PlatformConfig(_Model):
    position_ned_m: Vec3 = _f((0.0, 0.0, 10.0), "m", "Platform position in world NED at transmit time")
    roll_deg: float = _f(0.0, "deg", "Roll, starboard down positive", ge=-180, le=180)
    pitch_deg: float = _f(0.0, "deg", "Pitch, bow up positive", ge=-90, le=90)
    yaw_deg: float = _f(0.0, "deg", "Heading clockwise from north", ge=-360, le=360)
    velocity_ned_mps: Vec3 = _f((0.0, 0.0, 0.0), "m/s", "Platform velocity in world NED")


class ElementPatternConfig(_Model):
    kind: Literal["omni", "cosine", "piston"] = Field(
        "omni", description="omni; cosine = cos^n of the angle off the look direction; piston = line element of given width"
    )
    exponent: float = _f(1.0, "", "Exponent n of the cosine pattern", ge=0, le=20)
    width_m: float = _f(0.0075, "m", "Active width of a piston element along the array axis", gt=0, le=1.0)


class ArrayConfig(_Model):
    kind: Literal["ula", "table"] = Field("ula", description="Uniform linear array or imported coordinate table")
    num_elements: int = _f(128, "", "Number of elements (ULA)", ge=1, le=4096)
    spacing_m: float | None = _f(None, "m", "Element spacing; empty means half a wavelength at the center frequency", gt=0)
    table_csv: str | None = Field(None, description="CSV with x, y, z per element in the array frame, metres")
    mount_offset_frd_m: Vec3 = _f((0.0, 0.0, 0.0), "m", "Array center relative to the platform reference, body frame")
    mount_rpy_deg: Vec3 = _f((0.0, 0.0, 0.0), "deg", "Array roll, pitch, yaw relative to the body")
    pattern: ElementPatternConfig = ElementPatternConfig()

    @model_validator(mode="after")
    def _table_needs_path(self):
        if self.kind == "table" and not self.table_csv:
            raise ValueError("array.kind is 'table' but array.table_csv is empty")
        return self


class TransmitterConfig(_Model):
    source_level_db: float = _f(210.0, "dB re 1 uPa at 1 m", "RMS source level during the pulse", ge=0, le=260)
    offset_array_m: Vec3 = _f((0.0, 0.0, 0.0), "m", "Projector position in the array frame")
    horizontal_sector_deg: float | None = _f(
        130.0, "deg", "Full horizontal width at -3 dB of the transmit sector; empty means omnidirectional", gt=0, le=360
    )
    horizontal_rolloff_deg: float = _f(10.0, "deg", "Width of the cosine edge of the transmit sector", gt=0, le=90)
    vertical_beamwidth_deg: float | None = _f(
        None, "deg", "Full vertical width at -3 dB (Gaussian); empty means omnidirectional", gt=0, le=180
    )
    vertical_tilt_deg: float = _f(0.0, "deg", "Tilt of the vertical beam, down positive", ge=-90, le=90)


class WaveformConfig(_Model):
    kind: Literal["lfm", "hfm", "cw"] = Field("lfm", description="Pulse type")
    center_frequency_hz: float = _f(100e3, "Hz", "Center frequency f0", gt=0, le=5e6)
    bandwidth_hz: float = _f(20e3, "Hz", "Swept bandwidth B (ignored for CW)", ge=0, le=5e6)
    duration_s: float = _f(5e-3, "s", "Pulse duration Tp", gt=0, le=1.0)
    sample_rate_hz: float = _f(500e3, "Hz", "Element sampling rate fs", gt=0, le=2e7)
    sweep: Literal["up", "down"] = Field("up", description="Sweep direction for LFM and HFM")
    taper: float = _f(0.0, "", "Tukey taper fraction of the pulse envelope", ge=0, le=1)

    @property
    def effective_bandwidth_hz(self) -> float:
        """Matched-filter bandwidth: B for swept pulses, 1/Tp for CW."""
        return 1.0 / self.duration_s if self.kind == "cw" else self.bandwidth_hz

    @model_validator(mode="after")
    def _check_band(self):
        if self.kind != "cw" and self.bandwidth_hz <= 0:
            raise ValueError("waveform.bandwidth_hz must be positive for LFM and HFM")
        top = self.center_frequency_hz + self.effective_bandwidth_hz / 2
        if top >= self.sample_rate_hz / 2:
            raise ValueError(
                f"upper band edge {top:.0f} Hz is not below the Nyquist frequency {self.sample_rate_hz / 2:.0f} Hz"
            )
        if self.center_frequency_hz - self.effective_bandwidth_hz / 2 <= 0:
            raise ValueError("lower band edge must be above 0 Hz")
        return self


class EnvironmentConfig(_Model):
    sound_speed_mps: float | None = _f(1500.0, "m/s", "Sound speed; empty means Mackenzie (1981) from T, S and depth",
                                       ge=1300, le=1700)
    temperature_c: float = _f(10.0, "degC", "Water temperature", ge=-2, le=40)
    salinity_ppt: float = _f(35.0, "ppt", "Salinity", ge=0, le=45)
    ph: float = _f(8.0, "", "Acidity", ge=7.0, le=8.7)
    absorption_model: Literal["francois_garrison", "thorp", "none"] = Field(
        "francois_garrison", description="Absorption formula. Thorp was fitted well below 100 kHz"
    )
    water_depth_m: float = _f(20.0, "m", "Depth of the flat seafloor below the surface", gt=0, le=11000)
    wind_speed_mps: float = _f(7.0, "m/s", "Wind speed for ambient noise", ge=0, le=60)
    self_noise_db: float | None = _f(50.0, "dB re 1 uPa^2/Hz", "Platform and electronic noise density; empty means none",
                                     ge=-50, le=200)


class ReverberationConfig(_Model):
    enabled: bool = Field(True, description="Generate seafloor reverberation")
    lambert_db: float = _f(-27.0, "dB", "Lambert coefficient 10 log mu", ge=-80, le=10)
    scatterers_per_cell: int = _f(15, "", "Scatterers per range-azimuth resolution cell", ge=15, le=1000)
    amplitude: Literal["gaussian", "unit"] = Field(
        "gaussian", description="gaussian = complex Gaussian amplitudes (exact Rayleigh); unit = equal amplitude, random phase"
    )
    statistics: Literal["rayleigh", "k"] = Field("rayleigh", description="Speckle statistics")
    k_shape: float = _f(2.0, "", "Shape parameter of the K distribution", gt=0.05, le=1000)
    k_patch_range_m: float = _f(0.15, "m", "Texture patch size in range", gt=0)
    k_patch_sin: float = _f(0.0625, "", "Texture patch size in sine of bearing", gt=0, le=2)
    min_range_m: float = _f(5.0, "m", "Nearest slant range with reverberation", ge=0)
    max_range_m: float = _f(100.0, "m", "Farthest slant range with reverberation", gt=0)
    sector_deg: float = _f(140.0, "deg", "Full azimuth width in which scatterers are generated", gt=0, le=170)
    shadow_mode: Literal["transmit", "two_way", "off"] = Field(
        "transmit", description="transmit = ray from the projector; two_way adds return rays to 8 sub-arrays; off = no shadow"
    )

    @model_validator(mode="after")
    def _ranges(self):
        if self.max_range_m <= self.min_range_m:
            raise ValueError("reverberation.max_range_m must exceed min_range_m")
        return self


TargetShape = Literal[("point", "sphere", "box", "cylinder", *LIBRARY, "mesh")]
ModelAxis = Literal["x", "-x", "y", "-y", "z", "-z"]


class TargetConfig(_Model):
    id: str = Field(..., description="Unique identifier", min_length=1)
    name: str = Field("", description="Display name")
    position_ned_m: Vec3 = _f((50.0, 0.0, 10.0), "m", "Target center in world NED at transmit time")
    velocity_ned_mps: Vec3 = _f((0.0, 0.0, 0.0), "m/s", "Target velocity in world NED")
    target_strength_db: float = _f(-10.0, "dB re 1 m^2", "Target strength", ge=-120, le=80)
    shape: TargetShape = Field("point", description="Shape used for shadow and highlights: a simple solid, a built-in model, "
                                                    "or mesh for a model file")
    dimensions_m: Vec3 = _f((1.0, 1.0, 1.0), "m",
                            "Length, width, height. Sphere: length is the diameter. Cylinder: length along its axis, width is the diameter")
    heading_deg: float = _f(0.0, "deg", "Heading of the length axis, clockwise from north", ge=-360, le=360)
    pitch_deg: float = _f(0.0, "deg", "Pitch of the target, front up positive", ge=-90, le=90)
    roll_deg: float = _f(0.0, "deg", "Roll of the target about its length axis, starboard down positive", ge=-180, le=180)
    cylinder_axis: Literal["horizontal", "vertical"] = Field("horizontal", description="Orientation of a cylinder")
    mesh_file: str | None = Field(None, description="3D model, .obj or .stl. Relative paths start at the configuration file")
    mesh_forward: ModelAxis = Field("x", description="Axis of the model file that points forward, along the length")
    mesh_up: ModelAxis = Field("z", description="Axis of the model file that points up")
    mesh_fit: Literal["length", "dimensions", "scale"] = Field(
        "length", description="length = scale evenly to the given length; dimensions = stretch to length, width and height; "
                              "scale = multiply the units of the file by a factor")
    mesh_scale: float = _f(1.0, "", "Meters per unit of the model file, for example 0.001 for millimeters", gt=0, le=1e6)
    mesh_pivot: Literal["center", "bottom"] = Field(
        "center", description="Point of the model that sits at the target position: the middle of its bounding box or of its underside")
    echo_model: Literal["point", "highlights"] = Field(
        "point", description="point = one echo at the center; highlights = random cloud on the lit surface, same total TS"
    )
    num_highlights: int = _f(200, "", "Number of highlights in the cloud", ge=2, le=20000)

    @model_validator(mode="before")
    @classmethod
    def _library_defaults(cls, data):
        """A built-in target brings its own size, strength and echo model for the fields that are left out."""
        shape = data.get("shape") if isinstance(data, dict) else None
        return {**LIBRARY[shape].defaults(), **data} if isinstance(shape, str) and shape in LIBRARY else data

    @model_validator(mode="after")
    def _check(self):
        if any(d <= 0 for d in self.dimensions_m):
            raise ValueError(f"target {self.id}: dimensions must be positive")
        if self.shape == "point" and self.echo_model == "highlights":
            raise ValueError(f"target {self.id}: the highlight model needs a shape with a surface")
        if self.shape == "mesh":
            if not self.mesh_file:
                raise ValueError(f"target {self.id}: shape is 'mesh' but mesh_file is empty")
            if not self.mesh_file.lower().endswith(MESH_FORMATS):
                raise ValueError(f"target {self.id}: the model file must be .obj or .stl; convert other formats first")
            if self.mesh_forward[-1] == self.mesh_up[-1]:
                raise ValueError(f"target {self.id}: mesh_forward and mesh_up must be different axes")
        elif self.mesh_file:
            raise ValueError(f"target {self.id}: mesh_file needs shape 'mesh', not '{self.shape}'")
        return self


class ImpairmentConfig(_Model):
    gain_error_db_rms: float = _f(0.0, "dB", "RMS element gain error", ge=0, le=20)
    phase_error_deg_rms: float = _f(0.0, "deg", "RMS element phase error", ge=0, le=180)
    position_error_m_rms: Vec3 = _f((0.0, 0.0, 0.0), "m", "RMS element position error per axis, array frame")
    dead_channels: list[int] = Field(default_factory=list, description="Indices of channels with no output")
    random_dead_count: int = _f(0, "", "Extra dead channels drawn at random", ge=0)
    noisy_channels: list[int] = Field(default_factory=list, description="Indices of channels with extra noise")
    random_noisy_count: int = _f(0, "", "Extra noisy channels drawn at random", ge=0)
    noisy_excess_db: float = _f(20.0, "dB", "Noise increase on noisy channels", ge=0, le=100)


class TvgConfig(_Model):
    enabled: bool = Field(True, description="Apply time-varying gain")
    offset_db: float = _f(-22.0, "dB", "Gain offset G0", ge=-200, le=200)
    spreading: float = _f(40.0, "", "Spreading coefficient k in G0 + k log10(R) + 2 alpha R", ge=0, le=60)
    include_absorption: bool = Field(True, description="Include the 2 alpha R term")
    min_gain_db: float = _f(0.0, "dB", "Lowest gain", ge=-200, le=200)
    max_gain_db: float = _f(80.0, "dB", "Highest gain", ge=-200, le=200)
    curve_csv: str | None = Field(None, description="Optional CSV of time (s), gain (dB) that replaces the formula")

    @model_validator(mode="after")
    def _order(self):
        if self.max_gain_db < self.min_gain_db:
            raise ValueError("tvg.max_gain_db must not be below min_gain_db")
        return self


class AdcConfig(_Model):
    enabled: bool = Field(True, description="Clip and quantize. Off keeps 32-bit codes at a fine scale")
    full_scale_v: float = _f(2.5, "V", "Peak full-scale input", gt=0, le=1000)
    bits: Literal[8, 12, 14, 16, 18, 20, 24] = Field(16, description="Bit depth")


class ReceiverConfig(_Model):
    sensitivity_db: float = _f(-190.0, "dB re 1 V/uPa", "Hydrophone receive sensitivity", ge=-260, le=0)
    fixed_gain_db: float = _f(0.0, "dB", "Fixed preamplifier gain", ge=-60, le=120)
    record_range_m: float = _f(100.0, "m", "Slant range covered by the record", gt=0, le=20000)
    bandpass_enabled: bool = Field(True, description="Apply the Butterworth bandpass filter")
    bandpass_hz: tuple[float, float] = _f((85e3, 115e3), "Hz", "Bandpass -3 dB edges")
    bandpass_order: int = _f(4, "", "Butterworth order", ge=1, le=12)
    tvg: TvgConfig = TvgConfig()
    adc: AdcConfig = AdcConfig()
    iq_enabled: bool = Field(True, description="Also produce complex baseband IQ")
    iq_sample_rate_hz: float = _f(50e3, "Hz", "IQ sampling rate; must divide the element sampling rate", gt=0)

    @model_validator(mode="after")
    def _band(self):
        if not 0 < self.bandpass_hz[0] < self.bandpass_hz[1]:
            raise ValueError("receiver.bandpass_hz must be two increasing positive frequencies")
        return self


class NoiseFieldConfig(_Model):
    enabled: bool = Field(True, description="Add ambient and self-noise")
    coherence: Literal["white", "isotropic", "custom"] = Field(
        "isotropic", description="white = independent elements; isotropic = sinc coherence; custom = imported matrix"
    )
    correlated_fraction: float = _f(1.0, "", "Share of noise power that follows the coherence model", ge=0, le=1)
    custom_csv: str | None = Field(None, description="CSV with an M x M real coherence matrix")
    band_hz: tuple[float, float] = _f((50e3, 150e3), "Hz", "Band in which noise is generated")

    @model_validator(mode="after")
    def _custom(self):
        if self.coherence == "custom" and not self.custom_csv:
            raise ValueError("noise_field.coherence is 'custom' but custom_csv is empty")
        if not 0 <= self.band_hz[0] < self.band_hz[1]:
            raise ValueError("noise_field.band_hz must be two increasing frequencies")
        return self


class ComputeConfig(_Model):
    backend: Literal["auto", "torch", "numba", "numpy"] = Field("auto", description="Echo kernel backend")
    device: str = Field("cuda", description="PyTorch device used by the torch backend")
    memory_cap_mb: int = _f(2048, "MB", "Working memory limit for one scatterer batch", ge=64, le=1_000_000)
    tolerance: float = _f(1e-4, "", "Relative error target of the spectral kernel", ge=1e-7, le=1e-1)
    doppler_model: Literal["first_order", "exact"] = Field(
        "first_order", description="first_order = 1 + 2v/c; exact = (c+v)/(c-v), both per scatterer and element"
    )
    single_precision_accumulation: bool = Field(False, description="Accumulate in complex64 (half the memory for the echo spectra)")


BeamformerMethod = Literal[
    "das", "shaded", "fft", "subband",
    "cf", "gcf", "pcf", "scf", "wiener",
    "dmas", "dsdmas", "pdas", "slsc", "nsi",
    "rl", "clean",
    "lca", "mvdr", "apes", "rcb", "esbmv", "music", "esprit",
    "imap", "iaa", "sbl", "l1", "omp"]


class BeamformerConfig(_Model):
    """Imaging algorithm and the parameters of all algorithms. Each algorithm reads only its own fields."""

    method: BeamformerMethod = Field("das", description="Algorithm that forms the image")

    shaded_window: Literal["chebyshev", "taylor", "hann", "hamming", "blackman"] = Field(
        "chebyshev", description="Element weights of the shaded beamformer")
    shaded_sll_db: float = _f(35.0, "dB", "Sidelobe level below the main lobe for Chebyshev and Taylor weights", ge=15, le=80)
    fft_wideband: bool = Field(True, description="Use the wavelength of every frequency bin. Off uses the center frequency "
                                                 "for the whole band, which shows beam squint")
    fft_padding: int = _f(8, "", "Zero padding of the spatial FFT, as a multiple of the number of elements", ge=1, le=64)
    subband_count: int = _f(128, "", "Subbands that get their own steering phase. 1 is a single-frequency beamformer",
                            ge=1, le=4096)
    subband_zones: int = _f(32, "", "Focus zones between the nearest and farthest range", ge=1, le=256)

    cf_exponent: float = _f(1.0, "", "Exponent of the coherence factor. 0 leaves the plain sum", ge=0, le=4)
    gcf_cutoff: int = _f(2, "", "Highest spatial frequency M0 that counts as coherent. 0 equals the coherence factor",
                         ge=0, le=256)
    pcf_sensitivity: float = _f(1.0, "", "Sensitivity to phase scatter. 0 leaves the plain sum", ge=0, le=4)
    scf_exponent: float = _f(1.0, "", "Exponent of the sign coherence. 0 leaves the plain sum", ge=0, le=4)
    wiener_exponent: float = _f(0.5, "", "Noise scale as a power of the number of elements. 0 is the Wiener filter, "
                                         "1 equals the coherence factor", ge=0, le=1)

    pdas_root: float = _f(2.0, "", "Root p applied to the amplitude of every channel. 1 leaves the plain sum", ge=1, le=10)
    slsc_max_lag: int = _f(12, "", "Largest element lag in the average", ge=1, le=1024)
    slsc_kernel: int = _f(1, "", "Range samples on each side that are correlated together", ge=0, le=20)
    nsi_offset: float = _f(0.5, "", "Constant added to the zero-mean weights. Smaller is sharper", gt=0, le=2)

    rl_iterations: int = _f(20, "", "Richardson-Lucy iterations. Too many amplify noise", ge=1, le=1000)
    clean_iterations: int = _f(100, "", "Components removed from every range row", ge=1, le=5000)
    clean_gain: float = _f(0.3, "", "Share of the peak removed in one step", gt=0, le=1)
    clean_beam: float = _f(0.5, "", "Width of the restored beam relative to the array beam. 0 shows bare components",
                           ge=0, le=2)

    lca_steering: float = _f(0.5, "", "Offset of the steered windows in beamwidths. 0 keeps only centered windows", ge=0, le=1)
    adaptive_channels: int = _f(64, "", "Most channels in the matrix step. Neighboring focused elements are summed to get there",
                                ge=4, le=512)
    subarray_fraction: float = _f(0.5, "", "Subarray length relative to the channels. Longer is sharper but less robust",
                                  gt=0, le=0.9)
    range_average: int = _f(1, "", "Range samples on each side averaged into the covariance", ge=0, le=20)
    forward_backward: bool = Field(True, description="Average the covariance forward and backward along the array")
    diagonal_loading: float = _f(0.3, "", "Loading relative to the mean channel power. Larger is more robust, "
                                           "closer to delay-and-sum", ge=1e-6, le=100)
    rcb_uncertainty: float = _f(0.02, "", "Squared steering error allowed, relative to the number of channels", gt=0, lt=1)
    esb_threshold: float = _f(0.1, "", "Eigenvalues above this share of the largest form the signal subspace", ge=0, le=1)
    subspace_sources: int = _f(2, "", "Echoes assumed at each image point", ge=1, le=16)

    imap_iterations: int = _f(2, "", "Iterations. 1 equals the Wiener filter", ge=1, le=50)
    iaa_iterations: int = _f(10, "", "Iterations of the adaptive approach", ge=1, le=100)
    sbl_iterations: int = _f(20, "", "Iterations of the evidence maximization", ge=1, le=500)
    sbl_noise_db: float = _f(-20.0, "dB", "Assumed noise power relative to the mean power of a range row", ge=-80, le=20)
    l1_weight: float = _f(0.1, "", "Sparsity weight relative to the strongest beam of a range row", gt=0, lt=1)
    l1_iterations: int = _f(200, "", "Iterations of the FISTA solver", ge=1, le=10_000)
    omp_sources: int = _f(12, "", "Echoes extracted from every range row", ge=1, le=256)


class ImagingConfig(_Model):
    sector_deg: float = _f(120.0, "deg", "Full bearing width of the image", gt=0, le=180)
    num_beams: int = _f(256, "", "Beams, evenly spaced in sine of bearing", ge=2, le=8192)
    min_range_m: float = _f(5.0, "m", "Nearest image range", ge=0)
    max_range_m: float = _f(100.0, "m", "Farthest image range", gt=0)
    range_step_m: float | None = _f(None, "m", "Range step; empty means one third of the range cell", gt=0)
    array_shading: Literal["none", "hann", "hamming", "blackman", "taylor", "chebyshev"] = Field(
        "none", description="Element weights of the delay-and-sum beam and of the methods built on it")
    taylor_sll_db: float = _f(35.0, "dB", "Sidelobe level below the main lobe for Chebyshev and Taylor weights", ge=15, le=80)
    range_window: Literal["none", "hann"] = Field("none", description="Extra spectral window in the matched filter")
    beamformer: BeamformerConfig = BeamformerConfig()


class OutputConfig(_Model):
    folder: str = Field("output", description="Output folder")
    formats: list[Literal["mat", "bin"]] = Field(default_factory=lambda: ["mat"], description="Files to write")
    dtype: Literal["float32", "int32"] = Field("float32", description="float32 = volts; int32 = ADC codes")
    endian: Literal["little", "big"] = Field("little", description="Byte order of .bin files")
    passband: bool = Field(True, description="Write real passband samples")
    iq: bool = Field(True, description="Write complex baseband samples")


class SimConfig(_Model):
    """Complete description of one ping."""

    schema_version: Annotated[int, Field(ge=1, le=SCHEMA_VERSION)] = SCHEMA_VERSION
    name: str = Field("baseline", description="Scenario name")
    seed: int = Field(1, description="Random seed", ge=0, le=2**63 - 1)
    platform: PlatformConfig = PlatformConfig()
    array: ArrayConfig = ArrayConfig()
    transmitter: TransmitterConfig = TransmitterConfig()
    waveform: WaveformConfig = WaveformConfig()
    environment: EnvironmentConfig = EnvironmentConfig()
    reverberation: ReverberationConfig = ReverberationConfig()
    targets: list[TargetConfig] = Field(default_factory=lambda: [TargetConfig(id="T1", name="Point target")])
    impairments: ImpairmentConfig = ImpairmentConfig()
    receiver: ReceiverConfig = ReceiverConfig()
    noise_field: NoiseFieldConfig = NoiseFieldConfig()
    compute: ComputeConfig = ComputeConfig()
    imaging: ImagingConfig = ImagingConfig()
    output: OutputConfig = OutputConfig()

    @model_validator(mode="after")
    def _cross_checks(self):
        nyq = self.waveform.sample_rate_hz / 2
        if self.receiver.bandpass_enabled and self.receiver.bandpass_hz[1] >= nyq:
            raise ValueError("receiver.bandpass_hz upper edge must be below the Nyquist frequency")
        if self.noise_field.enabled and self.noise_field.band_hz[1] > nyq:
            raise ValueError("noise_field.band_hz upper edge must not exceed the Nyquist frequency")
        if self.receiver.iq_enabled:
            ratio = self.waveform.sample_rate_hz / self.receiver.iq_sample_rate_hz
            if abs(ratio - round(ratio)) > 1e-9 or ratio < 1:
                raise ValueError("receiver.iq_sample_rate_hz must divide waveform.sample_rate_hz")
            if self.receiver.iq_sample_rate_hz < 1.4 * self.waveform.effective_bandwidth_hz:
                raise ValueError("receiver.iq_sample_rate_hz must be at least 1.4 times the pulse bandwidth")
        ids = [t.id for t in self.targets]
        if len(ids) != len(set(ids)):
            raise ValueError("target ids must be unique")
        if self.platform.position_ned_m[2] >= self.environment.water_depth_m:
            raise ValueError("the platform must be above the seafloor")
        return self
