function [R, g, E] = fls_covariance(x, i, L, p)
%FLS_COVARIANCE  Smoothed covariance of the focused channels at image point i.
%   R  L x L covariance, averaged over all subarrays of L channels, over p.range_average
%      points on each side and, if p.forward_backward is set, over both array directions
%   g  mean subarray at point i
%   E  covariance of the echo itself, the average of g*g'
rows = max(1, i - p.range_average):min(size(x, 1), i + p.range_average);
K = size(x, 2) - L + 1;                                % number of subarrays
pick = (1:L).' + (0:K - 1);
R = zeros(L);  E = zeros(L);
for n = rows
    v = x(n, :);
    S = reshape(v(pick), L, K);                        % one subarray per column
    m = mean(S, 2);
    R = R + S * S' / K;
    E = E + m * m';
    if n == i, g = m; end
end
R = R / numel(rows);  E = E / numel(rows);
if p.forward_backward
    R = (R + conj(R(end:-1:1, end:-1:1))) / 2;
    E = (E + conj(E(end:-1:1, end:-1:1))) / 2;
end
R = (R + R') / 2;                                      % exactly Hermitian despite rounding
end
