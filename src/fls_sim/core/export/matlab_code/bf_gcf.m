function y = bf_gcf(x, w, p)
%BF_GCF  Delay and sum times the generalized coherence factor.
%   Li and Li, IEEE Trans. UFFC 50, 2003.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   w  (elements x 1) element weights that sum to 1
%   p.gcf_cutoff         highest spatial frequency M0 that counts as coherent
M = size(x, 2);
E = abs(fft(x, [], 2)).^2;                             % energy per spatial frequency
k = p.gcf_cutoff;
if 2 * k + 1 >= M
    low = sum(E, 2);
else
    low = sum(E(:, 1:k + 1), 2) + sum(E(:, M - k + 1:M), 2);
end
y = (x * w) .* fls_ratio(low, sum(E, 2));
end
