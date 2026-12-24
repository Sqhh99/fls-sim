"""The list of imaging algorithms: names, families, parameters and what their images show."""

from __future__ import annotations

from dataclasses import dataclass

PRESSURE, COHERENCE, PSEUDOSPECTRUM = "pressure", "coherence", "pseudospectrum"
_COVARIANCE = ("adaptive_channels", "subarray_fraction", "range_average", "forward_backward")


@dataclass(frozen=True)
class Algorithm:
    key: str
    name: str
    family: str
    summary: str                       # principle and main limitation, shown in the interface
    params: tuple[str, ...] = ()       # fields of BeamformerConfig that change this algorithm
    quantity: str = PRESSURE           # what the image shows; only pressure can be read as a level
    needs_ula: bool = False
    shaded: bool = False               # built on the delay-and-sum beam, so imaging.array_shading applies
    needs_samples: bool = True         # works on delayed samples; False for methods on the spectrum alone


_CONV, _COH, _NONLIN, _DECONV, _ADAPT, _SPARSE = (
    "Conventional", "Coherence-weighted", "Nonlinear", "Deconvolution", "Adaptive and subspace", "Sparse reconstruction")

_LIST = (
    Algorithm("das", "Focused DAS", _CONV,
              "Delays every element by the exact spherical path and sums. Accurate at any range and for any array; "
              "resolution is limited by the aperture.", shaded=True),
    Algorithm("shaded", "Shaded CBF", _CONV,
              "Delay-and-sum with Chebyshev, Taylor or other element weights. Lower sidelobes for a wider main lobe.",
              ("shaded_window", "shaded_sll_db")),
    Algorithm("fft", "Far-field FFT", _CONV,
              "Forms all beams with one spatial FFT per frequency, assuming plane waves. Very fast, but defocused at "
              "short range and only for evenly spaced elements.", ("fft_wideband", "fft_padding"), needs_ula=True, shaded=True,
              needs_samples=False),
    Algorithm("subband", "Subband CBF", _CONV,
              "Steers every subband with its own phase and adds them coherently, with one focus per range zone. "
              "Avoids beam squint in frequency-domain systems.", ("subband_count", "subband_zones"), shaded=True,
              needs_samples=False),
    Algorithm("cf", "CF-DAS", _COH,
              "Multiplies the beam by the ratio of coherent to total energy across the elements. Strong sidelobe "
              "suppression, but weak targets and speckle also lose level.", ("cf_exponent",), shaded=True),
    Algorithm("gcf", "GCF-DAS", _COH,
              "Coherence factor that also accepts low spatial frequencies across the focused elements. Keeps more "
              "speckle than CF.", ("gcf_cutoff",), shaded=True),
    Algorithm("pcf", "PCF-DAS", _COH,
              "Weights the beam by the scatter of the phases across the focused elements. Suppresses sidelobes and "
              "grating lobes; noisy data can be suppressed too much.", ("pcf_sensitivity",), shaded=True),
    Algorithm("scf", "SCF-DAS", _COH,
              "Weights the beam by how many focused elements share its sign. Cheap in hardware, but a coarse measure "
              "of coherence.", ("scf_exponent",), shaded=True),
    Algorithm("wiener", "Wiener postfilter", _COH,
              "Weights the beam by estimated signal power over signal and scaled noise power. Moves between the Wiener "
              "filter and the coherence factor.", ("wiener_exponent",), shaded=True),
    Algorithm("dmas", "DMAS", _NONLIN,
              "Sums the signed square roots of all products of two elements. Narrower main lobe and less clutter; "
              "levels of speckle are not preserved."),
    Algorithm("dsdmas", "DS-DMAS", _NONLIN,
              "Applies DMAS a second time to the partial sums of the first. Stronger clutter suppression than DMAS and "
              "darker speckle."),
    Algorithm("pdas", "p-DAS", _NONLIN,
              "Compresses channel amplitudes with a p-th root, sums, and restores the dimension. One number sets the "
              "strength of the effect.", ("pdas_root",)),
    Algorithm("slsc", "SLSC", _NONLIN,
              "Averages the normalized correlation of elements a few positions apart. Clear outlines and shadows in "
              "clutter; shows coherence, not echo level.", ("slsc_max_lag", "slsc_kernel"), COHERENCE),
    Algorithm("nsi", "Null subtraction", _NONLIN,
              "Subtracts a beam with a null in the look direction from two beams with a small offset. Very narrow main "
              "lobe at almost no cost; speckle turns grainy.", ("nsi_offset",)),
    Algorithm("rl", "RL deconvolution", _DECONV,
              "Richardson-Lucy deconvolution of the beam power with the response of the array. Sharp and robust for a "
              "single ping; needs an accurate response.", ("rl_iterations",), shaded=True),
    Algorithm("clean", "CLEAN", _DECONV,
              "Repeatedly removes the strongest echo and its sidelobes from every range row, then restores it with a "
              "clean beam.", ("clean_iterations", "clean_gain", "clean_beam"), shaded=True),
    Algorithm("lca", "Low-complexity adaptive", _ADAPT,
              "Tries a fixed set of windows at every image point and keeps the one with the least output. Adaptive "
              "without matrix inversion.", ("lca_steering",)),
    Algorithm("mvdr", "MVDR (Capon)", _ADAPT,
              "Minimizes output power with unit gain in the look direction. High bearing resolution; needs subarray "
              "smoothing and diagonal loading for one ping.", (*_COVARIANCE, "diagonal_loading")),
    Algorithm("apes", "APES", _ADAPT,
              "Like MVDR, but removes the estimated echo from the covariance first. More accurate levels, slightly "
              "wider main lobe.", (*_COVARIANCE, "diagonal_loading")),
    Algorithm("rcb", "Robust Capon", _ADAPT,
              "Capon beamformer that finds its own loading from an allowed steering error. Tolerates calibration "
              "errors.", (*_COVARIANCE, "rcb_uncertainty")),
    Algorithm("esbmv", "ESB-MVDR", _ADAPT,
              "Projects the MVDR weights onto the strongest eigenvectors. Less noise and lower sidelobes than MVDR; "
              "dark spots can appear beside strong targets.", (*_COVARIANCE, "diagonal_loading", "esb_threshold")),
    Algorithm("music", "MUSIC", _ADAPT,
              "Measures how far the look direction lies from the noise subspace. Very high resolution; shows a "
              "pseudospectrum, not a level, and needs the number of echoes.", (*_COVARIANCE, "subspace_sources"), PSEUDOSPECTRUM),
    Algorithm("esprit", "ESPRIT", _ADAPT,
              "Computes echo directions from the shift between two subarrays and lights only the image points they "
              "fall in. No search grid; needs the number of echoes.", (*_COVARIANCE, "subspace_sources")),
    Algorithm("imap", "iMAP", _SPARSE,
              "Repeated maximum a posteriori estimate of the echo with signal and noise variance taken from the "
              "elements themselves. Strong noise suppression; weak speckle disappears.", ("imap_iterations",)),
    Algorithm("iaa", "IAA", _SPARSE,
              "Iterative weighted least squares over all bearings of a range row. High resolution from one snapshot, "
              "also for coherent echoes; heavy computation.", ("iaa_iterations",)),
    Algorithm("sbl", "SBL", _SPARSE,
              "Sparse Bayesian learning of the echo power at every bearing. Very low sidelobes and sparse images; "
              "heavy computation.", ("sbl_iterations", "sbl_noise_db")),
    Algorithm("l1", "Compressed sensing (L1)", _SPARSE,
              "Least squares with a penalty on the sum of amplitudes, solved with FISTA. Few, sharp echoes; levels come "
              "out slightly low.", ("l1_weight", "l1_iterations")),
    Algorithm("omp", "OMP", _SPARSE,
              "Picks the strongest remaining echo of a range row and refits all of them, one at a time. Fast; needs "
              "the number of echoes.", ("omp_sources",)),
)
ALGORITHMS: dict[str, Algorithm] = {a.key: a for a in _LIST}
FAMILIES: tuple[str, ...] = tuple(dict.fromkeys(a.family for a in _LIST))


def algorithms_using(param: str) -> frozenset[str]:
    return frozenset(a.key for a in _LIST if param in a.params)
