function y = bf_music(x, ~, p)
%BF_MUSIC  MUSIC pseudospectrum, as a square root. 1 means no echo; not a level.
%   Schmidt, IEEE Trans. Antennas Propag. 34, 1986.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   p.subspace_sources   echoes assumed at each point
%   p.adaptive_channels, p.subarray_fraction, p.range_average, p.forward_backward: see fls_covariance
x = fls_group(x, p.adaptive_channels);
L = fls_subarray_length(size(x, 2), p.subarray_fraction);
y = complex(zeros(size(x, 1), 1));
for i = 1:size(x, 1)
    R = fls_covariance(x, i, L, p);
    y(i) = 1;
    if real(trace(R)) == 0, continue, end
    V = fls_eig(R);
    Vn = V(:, 1:L - min(p.subspace_sources, L - 1));   % noise subspace
    y(i) = sqrt(1 / max(sum(abs(Vn' * ones(L, 1)).^2) / L, 1e-6));
end
end
