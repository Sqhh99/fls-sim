function y = bf_mvdr(x, ~, p)
%BF_MVDR  Minimum variance (Capon) beamformer with subarray smoothing.
%   Synnevaag, Austeng and Holm, IEEE Trans. UFFC 54, 2007.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   p.diagonal_loading   relative to the mean channel power
%   p.adaptive_channels, p.subarray_fraction, p.range_average, p.forward_backward: see fls_covariance
x = fls_group(x, p.adaptive_channels);
L = fls_subarray_length(size(x, 2), p.subarray_fraction);
y = complex(zeros(size(x, 1), 1));
for i = 1:size(x, 1)
    [R, g] = fls_covariance(x, i, L, p);
    v = fls_load_diagonal(R, p.diagonal_loading) \ ones(L, 1);  % the steering vector is all ones
    w = v / real(sum(v));
    y(i) = w' * g;
end
end
