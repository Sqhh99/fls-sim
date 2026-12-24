# fls-sim

English | [日本語](README.ja.md) | [简体中文](README.zh-CN.md)

Element-level raw signal simulator for multibeam forward-looking sonar. It produces what the ADC of each
receive element would record for one ping, with ground truth, and checks itself by imaging that data and
comparing the result with theory.

It has a headless engine with a command line, and a desktop interface on top of it.

## Download

The [releases page](https://github.com/Sqhh99/fls-sim/releases) has programs that need no Python:

| System | File |
| --- | --- |
| Windows 10 or 11, 64-bit | `fls-sim-<version>-windows-x64.zip` |
| macOS 15 or newer, Apple silicon | `fls-sim-<version>-macos-arm64.zip` |
| macOS 15 or newer, Intel | `fls-sim-<version>-macos-x64.zip` |

- **Windows:** unpack the whole folder and start `fls-sim-gui.exe`. The command line is `fls-sim.exe` beside it.
  If SmartScreen appears, choose More info, then Run anyway.
- **macOS:** unpack and move `FLS Simulator.app` to Applications. The first time you open it, macOS blocks it;
  allow it under System Settings, Privacy & Security, Open Anyway. The command line is
  `"/Applications/FLS Simulator.app/Contents/MacOS/fls-sim"`.

The programs are not signed with a paid certificate, which is why both systems ask. They calculate on the CPU; for
CUDA, install from source with PyTorch.

## Install from source

Python 3.11 or newer.

```bash
pip install -e ".[fast,gui]"        # engine, Numba and the desktop interface
pip install -e ".[fast,gui,gpu]"    # plus PyTorch; see pytorch.org for the CUDA build that fits your driver
pip install -e ".[fast]"            # engine and command line only
pip install -e ".[fast,gui,dev]"    # plus pytest
```

The backend is chosen automatically: PyTorch on a CUDA GPU, then Numba, then plain NumPy.

## Desktop interface

```bash
fls-sim-gui                                     # or: fls-sim-gui configs/shadow_demo.yaml
fls-sim-gui --lang ja                           # en, ja or zh, for this session only
```

The interface is available in English, Japanese and Simplified Chinese. It follows the system language; the
Language menu changes it from the next start. The command line and exported files are always in English.

See [docs/gui_guide.md](docs/gui_guide.md). The interface only calls `fls_sim.core.api`; `core/` has no Qt
dependency, and a test enforces that.

## Targets and 3D models

Targets are points, spheres, boxes, cylinders, built-in models (`fish`, `ship`, `diver`) or your own `.obj` and `.stl` files.
All of them block sound, cast shadows and echo from the side that faces the sonar. Try `fls-sim run target_library -o out --image`.

```yaml
targets:
- {id: WRECK, shape: ship, position_ned_m: [42, 9, 17.75], heading_deg: 55, roll_deg: 8}
- {id: PART, shape: mesh, mesh_file: models/part.stl, mesh_fit: scale, mesh_scale: 0.001, position_ned_m: [20, 0, 19], echo_model: highlights}
```

- A built-in target starts with its own size and target strength; every field can be overridden. The strengths are placeholders.
- `mesh_fit` sets the size: `length` keeps the proportions, `dimensions` stretches, and `scale` takes meters per unit of the file.
- `mesh_forward` and `mesh_up` name the axes of the file. Many `.obj` files have `y` up.
- Relative model paths start at the configuration file, so a folder with a scene and its models can be moved.
- Convert other formats to `.obj` or `.stl` first. Adding a built-in model is described in
  [models/README.md](src/fls_sim/core/geometry/models/README.md).

## Beamforming algorithms

28 algorithms image the same ping: focused, shaded, FFT and subband beamforming, coherence factors, DMAS, SLSC,
deconvolution, MVDR and its relatives, MUSIC, ESPRIT, IAA, SBL and compressed sensing. All have adjustable parameters where
the method has any, and all can be exported as MATLAB files. The **Compare** tab shows images, cuts and numbers side by side.
See [docs/beamformers.md](docs/beamformers.md).

## Command line

```bash
fls-sim verify                                  # closed-loop golden reference and physics checks
fls-sim run configs/baseline.yaml -o out        # one ping: ping.mat, ground_truth.json, config.yaml
fls-sim run shadow_demo -o out --image --measure
fls-sim run baseline --set waveform.kind=hfm --set receiver.adc.bits=24 -o out
fls-sim batch golden_reference --vary environment.self_noise_db=50,60 --seeds 5 -o runs
fls-sim export out -o out_bin --format bin --dtype int32 --endian big
fls-sim compare shadow_demo -m das,cf,mvdr -o cmp   # image one ping with several beamformers; -m all for all 28
fls-sim matlab shadow_demo -m das,mvdr -o code  # the same algorithms as MATLAB files, with the data of one ping
fls-sim beamformers                             # names and parameters of the algorithms
fls-sim config baseline -o my_scene.yaml        # full configuration file to edit
```

`verify` exits with code 1 if a check fails, bad input gives 2, and Ctrl+C gives 130.

```python
from fls_sim.core.api import load_config, simulate, form_image, measure

cfg = load_config("configs/shadow_demo.yaml")
ping = simulate(cfg, progress=lambda e: print(e.message))   # ping.adc is (elements, samples) int32
image = form_image(ping, cfg)                               # image.level_db() in dB re 1 uPa
for m in measure(ping, cfg):
    print(m.target.id, m.target.range_error_m, m.snr_db)
```

## Conventions

- World frame: north, east, down. Body frame: forward, starboard, down. Array frame: x along the look
  direction, y along the array (starboard), z down. Rotations apply roll, then pitch, then yaw.
- Levels are RMS in dB re 1 uPa. Noise densities are one-sided.
- Bearing in images is the **cone angle**, sin(bearing) = y / R, because a linear array cannot separate
  azimuth from elevation. `ground_truth.json` holds azimuth, elevation and cone angle.
- Time zero is the start of transmission. `image_range_m` is c tau / 2, which equals the range at the moment
  of reflection. `doppler_range_shift_m` is the known matched-filter shift of a moving target.

## Files

| File | Contents |
| --- | --- |
| `ping.mat` | `volts` or `adc_code`, `iq_volts`, `volts_per_lsb`, `tvg_db`, rates, element positions, config, truth |
| `ping.bin`, `ping_iq.bin`, `ping_tvg.bin` | Samples only, channel by channel; IQ is interleaved I, Q |
| `*.bin.json` | Shape, data type, byte order, scale and sampling rate of the matching `.bin` |
| `ground_truth.json` | Exact geometry, delays per element, expected level and SNR, shadow outline, target shape and model |
| `config.yaml` | The exact configuration, including the seed |

The recorded samples include the TVG. Divide by `10^(tvg_db/20)` to return to hydrophone voltage. The `.mat`
format cannot hold a variable above 2 GB; use `.bin` for longer records.

## How it works

1. `scene/` streams seafloor scatterers ring by ring and turns targets into echoes. Hidden scatterers are
   set to zero by a ray test, so shadows exist in the raw element data.
2. `kernels/` sums the echoes. The **direct** kernel samples s(eta (t - tau)) in closed form and handles
   targets. The **spectral** kernel handles millions of seafloor scatterers with a non-uniform FFT and exact
   pulse spectra. Both use exact spherical, moving two-way delays, and each checks the other.
3. `receiver/` adds element errors and noise, then applies sensitivity, bandpass, TVG and the ADC.
4. `processing/` undoes the known receiver chain, compresses the pulse and beamforms with true delays.
   `beamforming/` holds the other algorithms.
5. `verify/` compares range, bearing, sidelobes, SNR, speckle, shadow, noise and memory with theory.
6. `gui/` edits the configuration, runs the engine in a worker thread and draws the results.

## Limits of the model

- One ping per run, a flat seafloor and constant sound speed. No multipath, volume or surface
  reverberation, and no direct blast from the projector.
- Attitude is constant during a ping; position moves at constant velocity.
- Beam patterns of the projector and the elements are evaluated at the center frequency.
- The direct kernel applies absorption at the instantaneous frequency of the pulse. The spectral kernel
  applies it per frequency. For tapered pulses they agree to a few parts in 100,000.
- Seafloor that reaches the recorded range continues one pulse length further, so the end of the record is
  filled as in real data.
- Target metrics compare the strongest image point with the target center. For `highlights` targets that
  point can lie anywhere on the lit surface, so use `point` targets for accuracy tests.
- For 3D arrays the image is formed in the array plane, so targets well off that plane defocus.
- Models are bare surfaces. Their echo is a random cloud on the visible faces with the configured total strength, not a
  scattering calculation. A model hides its own parts on the way out, not on the way back.
- Source level, sensitivity, noise and ADC range in the presets are placeholders. Replace them with the
  values of your hardware before using absolute levels.
- With low TVG at short range, noise can fall below one LSB. This is what a real converter does.

## Checking a GPU

```bash
python benchmarks/bench_kernels.py --full       # speed and memory for every backend found
pytest -m "not slow"                            # includes backend agreement tests
fls-sim verify --full --set compute.backend=torch --report gpu_report.json
```

The PyTorch code has been tested on a CPU only. If a GPU runs out of memory, batches are halved, and if even
the element spectra do not fit, the CPU takes over and the log says so. A GPU with small memory can also use
`compute.single_precision_accumulation: true`.

## Development

```bash
pip install -e ".[fast,gui,dev,build]"
pytest -m "not slow"
python benchmarks/bench_memory.py --cancel      # peak memory of every stage, and how fast a cancel works
pyinstaller packaging/fls-sim.spec --noconfirm  # the desktop program, in dist/
```

To release, set `__version__` in `src/fls_sim/__init__.py`, add `docs/release_notes/v<version>.md` and push the tag
`v<version>`. GitHub Actions tests, builds and publishes it. Translations are in `src/fls_sim/gui/locales/`; a test
fails when a text has none.

## License

GNU General Public License, version 3. See [LICENSE](LICENSE).
