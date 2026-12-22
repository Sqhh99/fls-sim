function y = bf_scf(x, w, p)
%BF_SCF  Delay and sum times the sign coherence factor.
%   Camacho, Parrilla and Fritsch, IEEE Trans. UFFC 56, 2009.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   w  (elements x 1) element weights that sum to 1
%   p.scf_exponent       0 leaves the plain sum
b = ones(size(x));
b(real(x .* conj(sum(x, 2))) < 0) = -1;                % sign of each element at the crest of the sum
scf = 1 - sqrt(max(0, 1 - mean(b, 2).^2));
y = (x * w) .* scf.^p.scf_exponent;
end
