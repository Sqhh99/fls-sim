function y = bf_esprit(x, ~, p)
%BF_ESPRIT  ESPRIT: echo directions from the shift between two subarrays.
%   Roy and Kailath, IEEE Trans. ASSP 37, 1989.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   p.subspace_sources   echoes assumed at each point
%   p.cell_phase         phase per element between two beams, set by fls_image
%   p.adaptive_channels, p.subarray_fraction, p.range_average, p.forward_backward: see fls_covariance
grouped = ceil(size(x, 2) / p.adaptive_channels);
x = fls_group(x, p.adaptive_channels);
L = fls_subarray_length(size(x, 2), p.subarray_fraction);
y = complex(zeros(size(x, 1), 1));
for i = 1:size(x, 1)
    [R, g] = fls_covariance(x, i, L, p);
    [V, ~] = fls_eig(R);
    d = min(p.subspace_sources, L - 1);
    A = V(1:L - 1, L - d + 1:L);  B = V(2:L, L - d + 1:L);
    phase = angle(eig((A' * A + 1e-12 * eye(d)) \ (A' * B)));   % phase step per channel of every echo
    S = exp(1i * ((0:L - 1).' - (L - 1) / 2) * phase.');
    amplitude = (S' * S + 1e-6 * L * eye(d)) \ (S' * g);
    inside = abs(phase) <= 0.55 * p.cell_phase * grouped;       % echoes that fall on this image point
    y(i) = sum(amplitude(inside));
end
end
