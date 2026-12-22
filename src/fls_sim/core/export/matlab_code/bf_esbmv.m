function y = bf_esbmv(x, ~, p)
%BF_ESBMV  Eigenspace-based minimum variance beamformer.
%   Asl and Mahloojifar, IEEE Trans. UFFC 57, 2010.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   p.diagonal_loading   relative to the mean channel power
%   p.esb_threshold      share of the largest eigenvalue
%   p.adaptive_channels, p.subarray_fraction, p.range_average, p.forward_backward: see fls_covariance
x = fls_group(x, p.adaptive_channels);
L = fls_subarray_length(size(x, 2), p.subarray_fraction);
y = complex(zeros(size(x, 1), 1));
for i = 1:size(x, 1)
    [R, g] = fls_covariance(x, i, L, p);
    [V, d] = fls_eig(fls_load_diagonal(R, p.diagonal_loading));
    a = V' * ones(L, 1);
    w = V * (a ./ d) / sum(abs(a).^2 ./ d);            % MVDR weights
    Vs = V(:, d >= p.esb_threshold * d(end));          % signal subspace
    w = Vs * (Vs' * w);
    y(i) = w' * g;
end
end
