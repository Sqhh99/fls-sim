function y = bf_slsc(x, ~, p)
%BF_SLSC  Short-lag spatial coherence, 0..1. Not a level.
%   Lediju et al., IEEE Trans. UFFC 58, 2011.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   p.slsc_max_lag       largest element lag
%   p.slsc_kernel        ranges on each side that are correlated together
M = size(x, 2);
lags = min(p.slsc_max_lag, M - 1);
span = 2 * p.slsc_kernel + 1;
e = movmean(abs(x).^2, span, 1);
y = zeros(size(x, 1), 1);
for lag = 1:lags
    a = 1:M - lag;  b = 1 + lag:M;
    c = movmean(real(x(:, a) .* conj(x(:, b))), span, 1);
    y = y + mean(fls_ratio(c, sqrt(e(:, a) .* e(:, b))), 2);
end
y = max(y / lags, 0);
end
