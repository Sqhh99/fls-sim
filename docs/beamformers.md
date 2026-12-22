# Beamforming algorithms

Every algorithm starts from the same matched-filtered element data of one ping, so differences between images come from
the beamformer alone. Compare them in the **Compare** tab or with `fls-sim compare`.

```bash
fls-sim beamformers                                             # names and parameters
fls-sim compare shadow_demo -m das,cf,mvdr,rl -o out            # comparison.csv and one .npz image per method
fls-sim compare shadow_demo -m all --set imaging.num_beams=560
fls-sim matlab shadow_demo -m das,mvdr -o matlab_code           # MATLAB files with the data of one ping
```

```python
from fls_sim.core.api import form_images, load_config, measure_image, simulate

cfg = load_config("configs/shadow_demo.yaml")
ping = simulate(cfg)
for image in form_images(ping, cfg, ["das", "cf", "mvdr"]):
    print(image.method, image.elapsed_s, measure_image(image, ping.truth, cfg))
```

## Notation

`x_m` is the sample of element m after the exact spherical two-way delay to the image point, `M` the number of elements
and `S` the sum of all `x_m`. An echo from the image point has the same complex value in every element. Outputs are scaled
so that a single echo of amplitude A gives A. Two methods show something else: SLSC a coherence between 0 and 1, and MUSIC
a pseudospectrum. The software shows no level error for them.

Parameters are fields of `imaging.beamformer` in the configuration file.

## Conventional

| Name | Method | Parameters (default) |
| --- | --- | --- |
| `das` | Focused delay and sum, `S / M` | none |
| `shaded` | `sum(w_m x_m)` with element weights | `shaded_window` (chebyshev), `shaded_sll_db` (35) |
| `fft` | Plane-wave beams from a spatial FFT of every frequency | `fft_wideband` (true), `fft_padding` (8) |
| `subband` | Phase steering per subband, one focus per range zone | `subband_count` (128), `subband_zones` (32) |

- `fft` ignores the curvature of the wavefront, so echoes nearer than about `aperture² / wavelength` are blurred. It needs
  evenly spaced elements on a line.
- `fft_wideband` off and `subband_count` 1 use one frequency for the whole band. Both show beam squint.

## Coherence-weighted

The delay-and-sum value is multiplied by a factor between 0 and 1.

| Name | Factor | Parameters (default) |
| --- | --- | --- |
| `cf` | `(abs(S)² / (M sum abs(x_m)²)) ^ g` | `cf_exponent` g (1) |
| `gcf` | Share of the energy at spatial frequencies -M0 to M0 | `gcf_cutoff` M0 (2) |
| `pcf` | `max(0, 1 - g std(phase) / (pi / sqrt 3))` | `pcf_sensitivity` g (1) |
| `scf` | `(1 - sqrt(1 - mean(sign)²)) ^ g` | `scf_exponent` g (1) |
| `wiener` | `P / (P + M^a N)`; P is the signal power, N the noise power of the mean | `wiener_exponent` a (0.5) |

These factors also lower the level of weak echoes and of speckle. With several scatterers in a cell, as on the seafloor,
the factor is well below 1. `scf` takes the sign at the crest of the beam sum, which is the form for complex samples.

## Nonlinear

| Name | Method | Parameters (default) |
| --- | --- | --- |
| `dmas` | Mean over all pairs of `sqrt(x_i x_j)`, phases kept | none |
| `dsdmas` | DMAS applied to the partial sums of DMAS | none |
| `pdas` | Mean of p-th roots, raised to the power p | `pdas_root` p (2) |
| `slsc` | Mean normalized correlation at lags 1 to L | `slsc_max_lag` L (12), `slsc_kernel` (1) |
| `nsi` | Beams with small offset weights minus the beam with a null | `nsi_offset` (0.5) |

`dmas` uses complex samples, so it needs no bandpass around twice the carrier.

## Deconvolution

| Name | Method | Parameters (default) |
| --- | --- | --- |
| `rl` | Richardson-Lucy on the beam power with the response of the array | `rl_iterations` (20) |
| `clean` | Subtracts the strongest echo and its sidelobes repeatedly | `clean_iterations` (100), `clean_gain` (0.3), `clean_beam` (0.5) |

These two, and all sparse methods except `imap`, model a range row of beams as `b = G s + noise`. G holds the exact delays, the
pulse spectrum and the element weights. It is recalculated for up to 48 range zones.

## Adaptive and subspace

| Name | Method | Parameters (default) |
| --- | --- | --- |
| `lca` | The one of 5 windows, centered or steered, with the least output | `lca_steering` (0.5) |
| `mvdr` | `w = R^-1 1 / (1' R^-1 1)` | `diagonal_loading` (0.3) |
| `apes` | MVDR on the covariance without the echo itself | `diagonal_loading` |
| `rcb` | Capon with a steering error of up to `uncertainty` | `rcb_uncertainty` (0.02) |
| `esbmv` | MVDR weights projected on the strongest eigenvectors | `diagonal_loading`, `esb_threshold` (0.1) |
| `music` | Distance of the look direction from the noise subspace | `subspace_sources` (2) |
| `esprit` | Echo directions from the shift between two subarrays | `subspace_sources` |

One ping gives one snapshot, so the covariance R is averaged over subarrays, range and direction. All methods except `lca`
share these settings:

- `adaptive_channels` (64): neighboring focused elements are averaged until at most this many remain. Fewer is faster.
- `subarray_fraction` (0.5): subarray length relative to the channels. Longer is sharper and less robust.
- `range_average` (1): range samples on each side that are averaged into R.
- `forward_backward` (true): also average R with its reversed conjugate.
- `diagonal_loading` is relative to the mean channel power.

## Sparse reconstruction

| Name | Method | Parameters (default) |
| --- | --- | --- |
| `imap` | Repeated maximum a posteriori estimate from the focused elements | `imap_iterations` (2) |
| `iaa` | Iterative weighted least squares with estimated noise | `iaa_iterations` (10) |
| `sbl` | Sparse Bayesian learning with a fixed noise power | `sbl_iterations` (20), `sbl_noise_db` (-20) |
| `l1` | `min 1/2 abs(b - G s)² + lambda sum abs(s)` in whitened data, by FISTA | `l1_weight` (0.1), `l1_iterations` (200) |
| `omp` | Orthogonal matching pursuit | `omp_sources` (12) |

`l1_weight` sets lambda relative to the strongest beam of a row. It also lowers levels slightly.

## Reading a comparison

- **Use enough beams.** Adaptive and sparse methods suppress echoes that lie between two beams. About 5 beams per
  resolution cell show them fully; the Compare tab and the command line say so when there are fewer.
- **Own peak or common level.** *Own peak* sets the brightest color of each image from its own maximum and suits methods
  with different scales. *Common level* shows losses of level.
- **Level, range and bearing errors** compare the strongest point near the target with ground truth. There is no level
  error for `highlights` targets, because their echo depends on interference.
- **Widths** are full widths at half amplitude (-6 dB).
- **Highest sidelobe** is the highest value at the same range outside the main lobe. Other echoes and the seafloor count
  too, so switch reverberation off to measure sidelobes alone.
- **A narrower peak is not always better resolution.** Nonlinear and coherence methods sharpen a single echo, but do not
  always separate two.
- The table in the **Imaging** tab always uses delay and sum, because its theory values hold for that method only.
- Processing uses the known array and sound speed. Real errors of either reduce the advantage of adaptive and
  model-based methods; `impairments` in the configuration simulates element errors.

## MATLAB files

**Export MATLAB code** writes `run_beamforming.m`, one `bf_<name>.m` for every algorithm and the `fls_*.m` helpers. It
needs MATLAB R2022a or newer and no toolbox. After a run, the folder also holds `ping.mat` with the data of that ping.

1. Open `run_beamforming.m` and press Run. It undoes the receiver gain, compresses the pulse, runs the chosen algorithms,
   plots each image in its own figure and saves all of them in `images.mat`.
2. Edit `methods` and the fields of `p` at the top of the script to change algorithms and parameters.

To use your own recordings, save a file with the variables of `ping.mat`.

## Tests

`tests/test_beamforming.py` checks the algorithms against:

- closed-form results: array patterns, tapers from SciPy, level of a single echo, white noise and coherence values;
- direct formulas: fast versions against double loops and dense matrix solutions;
- special cases: parameters at which a method must equal delay and sum, CF or another method;
- behavior: resolution of two echoes, invariance to the scale of the data, empty rows and shadows.

`tests/test_matlab.py` runs all exported files in MATLAB, with LFM, HFM and CW pulses, and compares every complex image
value with Python. It is skipped without MATLAB; set `FLS_MATLAB` to the program if it is not found.

## References

- Chebyshev weights: Dolph, Proc. IRE 1946. Taylor weights: Taylor, IRE Trans. Antennas Propag. 1955.
- CF: Mallart and Fink, J. Acoust. Soc. Am. 1994. GCF: Li and Li, IEEE Trans. UFFC 2003.
- PCF and SCF: Camacho, Parrilla and Fritsch, IEEE Trans. UFFC 2009. Wiener: Nilsen and Holm, IEEE Trans. UFFC 2010.
- DMAS: Matrone et al., IEEE Trans. Med. Imaging 2015. DS-DMAS: Mozaffarzadeh et al., IEEE Trans. Biomed. Eng. 2018.
- p-DAS: Polichetti et al., Appl. Sci. 2018. SLSC: Lediju et al., IEEE Trans. UFFC 2011.
- Null subtraction: Agarwal et al., IEEE Trans. UFFC 2019.
- Richardson, J. Opt. Soc. Am. 1972; Lucy, Astron. J. 1974. CLEAN: Högbom, Astron. Astrophys. Suppl. 1974.
- Low-complexity adaptive: Synnevåg, Austeng and Holm, IEEE Trans. UFFC 2011.
- MVDR: Capon, Proc. IEEE 1969; Synnevåg, Austeng and Holm, IEEE Trans. UFFC 2007.
- APES: Li and Stoica, IEEE Trans. Signal Process. 1996. Robust Capon: Li, Stoica and Wang, IEEE Trans. Signal Process. 2003.
- ESB-MVDR: Asl and Mahloojifar, IEEE Trans. UFFC 2010. MUSIC: Schmidt, IEEE Trans. Antennas Propag. 1986.
- ESPRIT: Roy and Kailath, IEEE Trans. ASSP 1989. iMAP: Chernyakova et al., IEEE Trans. UFFC 2019.
- IAA: Yardibi et al., IEEE Trans. Aerosp. Electron. Syst. 2010; Roberts et al., IEEE J. Oceanic Eng. 2010.
- SBL: Tipping, J. Mach. Learn. Res. 2001; Gerstoft et al., IEEE Signal Process. Lett. 2016.
- FISTA: Beck and Teboulle, SIAM J. Imaging Sci. 2009. OMP: Pati, Rezaiifar and Krishnaprasad, Asilomar 1993.
