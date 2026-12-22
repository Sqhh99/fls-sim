function y = bf_apes(x, ~, p)
%BF_APES  Amplitude and phase estimation: MVDR without the echo in the covariance.
%   Li and Stoica, IEEE Trans. Signal Process. 44, 1996.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   p.diagonal_loading   relative to the mean channel power
%   p.adaptive_channels, p.subarray_fraction, p.range_average, p.forward_backward: see fls_covariance
x = fls_group(x, p.adaptive_channels);
L = fls_subarray_length(size(x, 2), p.subarray_fraction);
y = complex(zeros(size(x, 1), 1));
for i = 1:size(x, 1)
    [R, g, E] = fls_covariance(x, i, L, p);
    v = (fls_load_diagonal(R, p.diagonal_loading) - E) \ ones(L, 1);
    w = v / real(sum(v));
    y(i) = w' * g;
end
end
