function y = bf_cf(x, w, p)
%BF_CF  Delay and sum times the coherence factor.
%   Mallart and Fink, J. Acoust. Soc. Am. 96, 1994.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   w  (elements x 1) element weights that sum to 1
%   p.cf_exponent        0 leaves the plain sum
M = size(x, 2);
cf = fls_ratio(abs(sum(x, 2)).^2, M * sum(abs(x).^2, 2));       % coherent over total energy
y = (x * w) .* cf.^p.cf_exponent;
end
