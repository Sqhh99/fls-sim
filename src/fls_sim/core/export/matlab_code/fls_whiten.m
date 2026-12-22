function [T, A] = fls_whiten(G)
%FLS_WHITEN  T and A = T*G such that T*b = A*s + white noise for a row of beams b.
%   Beams overlap, so their noise has the covariance G. Directions of G with little signal belong to
%   echoes outside the sector and are dropped.
[V, d] = fls_eig(G);
keep = d > 0.1 * d(end);
V = V(:, keep);  d = sqrt(d(keep));
T = V' ./ d;
A = V' .* d;
end
