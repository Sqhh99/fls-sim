function y = bf_rcb(x, ~, p)
%BF_RCB  Robust Capon beamformer.
%   Li, Stoica and Wang, IEEE Trans. Signal Process. 51, 2003.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   p.rcb_uncertainty    allowed squared steering error per channel
%   p.adaptive_channels, p.subarray_fraction, p.range_average, p.forward_backward: see fls_covariance
x = fls_group(x, p.adaptive_channels);
L = fls_subarray_length(size(x, 2), p.subarray_fraction);
y = complex(zeros(size(x, 1), 1));
for i = 1:size(x, 1)
    [R, g] = fls_covariance(x, i, L, p);
    [V, d] = fls_eig(R);
    d = max(d, 0);
    if d(end) == 0, continue, end
    d = d / d(end);
    z = V' * ones(L, 1);
    limit = p.rcb_uncertainty * L;
    mu = (sqrt(L) - sqrt(limit)) / sqrt(limit);        % Newton steps from below never overshoot
    for k = 1:30
        q = 1 + mu * d;
        mu = mu + (sum(abs(z).^2 ./ q.^2) - limit) / max(2 * sum(abs(z).^2 .* d ./ q.^3), 1e-300);
    end
    a = z .* (mu * d ./ (1 + mu * d));                 % corrected steering vector
    v = z ./ (1 + mu * d);                             % proportional to R^-1 * a
    w = V * v * (norm(a) / sqrt(L)) / real(a' * v);    % keep the norm of the assumed vector
    y(i) = w' * g;
end
end
